"""
QThread worker classes for GRID.

All long-running operations (network scanning, hostname resolution,
manufacturer lookup, periodic monitoring) run inside QThread subclasses so the
GUI stays responsive. Workers communicate via Qt signals.

Every worker honours a `cancel()` method so the GUI can request a graceful
shutdown, and every worker cleans itself up on `finished`.
"""
from __future__ import annotations

import socket
from typing import List, Optional

from PySide6.QtCore import QThread, Signal

from grid.core.logging import get_logger
from grid.database.manager import DatabaseManager
from grid.database.models import Device, NetworkEvent
from grid.discovery.dhcp_leases import LeaseRecord, lookup_lease, read_leases
from grid.discovery.interfaces import InterfaceDetector, NetworkInterface
from grid.discovery.local_mac import LocalAdapterInfo, LocalMacDetector
from grid.discovery.mac_analysis import is_identity_key, normalize_mac
from grid.discovery.remote_sources import RouterAPIClient
from grid.discovery.scanner import DiscoveredHost, NetworkScanner, ScanResult
from grid.intelligence.engine import IntelligenceEngine
from grid.intelligence.mac_comparison import MACComparisonEngine

logger = get_logger("monitoring.workers")


class BaseWorker(QThread):
    """Common base for all GRID background workers."""

    error = Signal(str)
    log = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cancel = False

    def cancel(self) -> None:
        """Request cancellation. The worker will exit at the next safe point."""
        self._cancel = True
        self.log.emit(f"Cancellation requested for {self.__class__.__name__}")

    def _emit_log(self, msg: str) -> None:
        logger.info(msg)
        self.log.emit(msg)


class ScanWorker(BaseWorker):
    """Runs a single network discovery scan and emits incremental results."""

    progress = Signal(int, int, str)  # current, total, message
    host_found = Signal(DiscoveredHost)
    finished_scan = Signal(ScanResult)

    def __init__(
        self,
        interface: NetworkInterface,
        timeout: float = 2.0,
        parent=None,
    ):
        super().__init__(parent)
        self.interface = interface
        self.scanner = NetworkScanner(timeout=timeout)

    def run(self) -> None:
        self._emit_log(f"Scan started on {self.interface.name} ({self.interface.cidr})")
        try:
            result = self.scanner.scan(self.interface, progress_cb=self._on_progress)
            for host in result.hosts:
                if self._cancel:
                    break
                self.host_found.emit(host)
            self.finished_scan.emit(result)
        except Exception as exc:  # pragma: no cover
            logger.exception("ScanWorker error")
            self.error.emit(str(exc))
            self.finished_scan.emit(ScanResult(
                interface=self.interface.name,
                cidr=self.interface.cidr,
                error=str(exc),
                success=False,
            ))

    def _on_progress(self, current: int, total: int, msg: str) -> None:
        if self._cancel:
            return
        self.progress.emit(current, total, msg)


class EnrichmentWorker(BaseWorker):
    """Enriches discovered hosts and persists them to the database.

    Dual MAC duties performed here:
    * detect local adapters (authorized local access) and attach VERIFIED
      permanent MACs to the GRID host's own device record,
    * corroborate hostnames/current MACs with DHCP lease tables,
    * merge authorized router-API client data when enabled,
    * emit duplicate-current-MAC warnings (devices are never merged),
    * emit MAC change events and record mac_change_history rows,
    * flag suspected randomization rotations (separate records, labeled
      as suspicions).
    """

    device_persisted = Signal(Device)
    event_detected = Signal(NetworkEvent)
    enrichment_done = Signal(int)  # number of devices persisted

    def __init__(
        self,
        hosts: List[DiscoveredHost],
        db: DatabaseManager,
        gateway_ip: str,
        intelligence: IntelligenceEngine,
        enable_local_mac: bool = True,
        enable_dhcp_leases: bool = True,
        router_client: Optional[RouterAPIClient] = None,
        scan_interface: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self.hosts = hosts
        self.db = db
        self.gateway_ip = gateway_ip
        self.intelligence = intelligence
        self.enable_local_mac = enable_local_mac
        self.enable_dhcp_leases = enable_dhcp_leases
        self.router_client = router_client
        self.scan_interface = scan_interface
        self.comparison = MACComparisonEngine(
            classifier=getattr(intelligence, "mac_classifier", None),
        )

    def run(self) -> None:
        persisted = 0
        try:
            # Mark all currently-known devices offline so only responding ones
            # come back online.
            self.db.mark_all_offline()

            # --- authorized local permanent-MAC detection -------------------
            local_adapters: List[LocalAdapterInfo] = []
            if self.enable_local_mac:
                try:
                    local_adapters = LocalMacDetector().detect()
                    verified = sum(1 for a in local_adapters if a.permanent_verified)
                    self._emit_log(
                        f"Local adapters: {len(local_adapters)} detected, "
                        f"{verified} permanent MAC(s) verified"
                    )
                except Exception:  # pragma: no cover
                    logger.exception("Local MAC detection failed")

            # --- DHCP lease corroboration (never invents permanent MACs) ----
            leases: List[LeaseRecord] = []
            if self.enable_dhcp_leases:
                try:
                    leases = read_leases()
                except Exception:  # pragma: no cover
                    logger.exception("DHCP lease corroboration failed")

            # --- authorized router API clients ------------------------------
            api_clients: dict = {}
            if self.router_client is not None:
                try:
                    for client_info in self.router_client.fetch_clients():
                        api_clients[client_info.mac] = client_info
                except Exception:  # pragma: no cover
                    logger.exception("Router API fetch failed")

            # --- duplicate current MAC detection (report, never merge) ------
            self._emit_duplicate_events(self.hosts)

            for host in self.hosts:
                if self._cancel:
                    break
                try:
                    self._corroborate_host(host, leases, api_clients)
                    device = self.intelligence.enrich(
                        host,
                        gateway_ip=self.gateway_ip,
                        local_adapters=local_adapters,
                    )
                    # Detect state transitions before upsert
                    previous = self.db.get_device_by_mac(device.mac) if is_identity_key(device.mac) else None

                    # New device detection
                    is_new = previous is None
                    # IP change detection
                    ip_changed = previous is not None and previous.ip != device.ip
                    # Suspected randomization rotation (heuristic, never merged)
                    if previous is not None and previous.mac != device.mac:
                        previous = None  # defensive; keys always match here

                    persisted_device = self.db.upsert_device(device)
                    self.device_persisted.emit(persisted_device)
                    persisted += 1

                    if is_new and self.gateway_ip and device.ip != self.gateway_ip:
                        evt = NetworkEvent(
                            event_type="new_device",
                            severity="warning",
                            message=f"New device detected: {device.hostname or device.ip} ({device.identity_display})",
                            mac=device.identity_display,
                            ip=device.ip,
                        )
                        self.db.add_event(evt)
                        self.event_detected.emit(evt)
                    elif is_new and device.ip == self.gateway_ip:
                        # Gateway first-seen is normal, mark as trusted
                        self.db.set_device_trusted(persisted_device.id, True, "Gateway")
                        persisted_device.is_trusted = True

                    if ip_changed:
                        evt = NetworkEvent(
                            event_type="ip_change",
                            severity="info",
                            message=(
                                f"IP change for {device.identity_display}: "
                                f"{previous.ip} -> {device.ip}"
                            ),
                            mac=device.identity_display,
                            ip=device.ip,
                        )
                        self.db.add_event(evt)
                        self.event_detected.emit(evt)

                    # MAC change on a stable device record (e.g. the GRID
                    # host, or a permanent-MAC-keyed device)
                    change = getattr(persisted_device, "last_mac_change", None)
                    if change is not None:
                        evt = NetworkEvent(
                            event_type="mac_change",
                            severity="warning",
                            message=(
                                f"MAC address change for "
                                f"{persisted_device.hostname or persisted_device.ip}: "
                                f"{change.old_current_mac or 'Not Available'} -> "
                                f"{change.new_current_mac}"
                            ),
                            mac=change.new_current_mac,
                            ip=persisted_device.ip,
                        )
                        self.db.add_event(evt)
                        self.event_detected.emit(evt)
                except Exception:  # pragma: no cover
                    logger.exception("Failed to enrich host %s", getattr(host, "ip", "?"))

            # Ensure the GRID host itself is inventoried with its dual MACs
            if not self._cancel and self.enable_local_mac:
                self._persist_local_self_device(local_adapters)

            # Suspected randomization rotations among devices that went dark
            if not self._cancel:
                self._detect_rotations()

            # Devices that were known but not seen this scan -> offline
            self._emit_offline_events()
            self.enrichment_done.emit(persisted)
        except Exception as exc:  # pragma: no cover
            logger.exception("EnrichmentWorker error")
            self.error.emit(str(exc))
            self.enrichment_done.emit(persisted)

    # ------------------------------------------------------------ helpers
    def _corroborate_host(
        self,
        host: DiscoveredHost,
        leases: List[LeaseRecord],
        api_clients: dict,
    ) -> None:
        """Enrich a host with DHCP lease and authorized API data.

        Honesty rules:
        * a lease supplies a hostname freely; its MAC is adopted ONLY when
          the host has NO observed MAC (unprivileged ICMP path) - and it is
          then labelled as lease-corroborated, never as permanent,
        * router-API permanent MACs are attached only when the API
          explicitly exposed them for this exact MAC.
        """
        if not host.hostname:
            lease = lookup_lease(leases, host.ip)
            if lease and lease.hostname:
                host.hostname = lease.hostname
                host.lease_hostname = lease.hostname
        if not host.mac:
            lease = lookup_lease(leases, host.ip)
            if lease is not None:
                host.mac = lease.mac
                host.source = "icmp+dhcp_lease"
        client = api_clients.get(normalize_mac(host.mac or ""))
        if client is not None:
            if not host.hostname and client.hostname:
                host.hostname = client.hostname
            if client.permanent_mac and client.permanent_mac == normalize_mac(host.mac):
                host.permanent_from_api = {
                    "mac": client.permanent_mac,
                    "source": client.permanent_source,
                    "verified": client.permanent_verified,
                }

    def _emit_duplicate_events(self, hosts: List[DiscoveredHost]) -> None:
        """Warn about current MACs that answered for multiple IPs."""
        groups = self.comparison.find_scan_duplicates(hosts)
        for mac, ips in groups.items():
            evt = NetworkEvent(
                event_type="duplicate_mac",
                severity="warning",
                message=self.comparison.duplicate_event_message(mac, ips),
                mac=mac,
                ip=ips[0] if ips else "",
            )
            try:
                self.db.add_event(evt)
                self.event_detected.emit(evt)
            except Exception:  # pragma: no cover
                logger.exception("Failed to record duplicate MAC event")

    def _persist_local_self_device(self, adapters: List[LocalAdapterInfo]) -> None:
        """Inventory the GRID host itself with its dual MAC addresses."""
        try:
            seen_ips = {h.ip for h in self.hosts}
            hostname = socket.gethostname()
            for adapter in adapters:
                if not adapter.ipv4 or adapter.ipv4 in seen_ips:
                    continue
                if adapter.is_loopback():
                    continue
                host = DiscoveredHost(
                    ip=adapter.ipv4,
                    mac=adapter.current_mac,
                    hostname=hostname,
                    source="local",
                    interface=adapter.name,
                )
                device = self.intelligence.enrich(
                    host, local_adapters=adapters,
                )
                previous = self.db.get_device_by_mac(device.mac) \
                    if is_identity_key(device.mac) else None
                persisted_device = self.db.upsert_device(device)
                self.device_persisted.emit(persisted_device)
                if previous is None:
                    self.db.set_device_trusted(persisted_device.id, True, "GRID host")
                    persisted_device.is_trusted = True
                change = getattr(persisted_device, "last_mac_change", None)
                if change is not None:
                    evt = NetworkEvent(
                        event_type="mac_change",
                        severity="warning",
                        message=(
                            f"MAC address change on this machine "
                            f"({adapter.name}): {change.old_current_mac or 'Not Available'} "
                            f"-> {change.new_current_mac}"
                        ),
                        mac=change.new_current_mac,
                        ip=adapter.ipv4,
                    )
                    self.db.add_event(evt)
                    self.event_detected.emit(evt)
        except Exception:  # pragma: no cover
            logger.exception("Failed to inventory the local GRID host")

    def _detect_rotations(self) -> None:
        """Flag suspected randomization rotations (never merges devices)."""
        try:
            for device in self.db.list_devices():
                if device.is_online or not is_identity_key(device.mac):
                    continue
                # A newer device row now holds this IP with a different MAC
                for fresh in self.db.list_devices():
                    if not fresh.is_online or fresh.mac == device.mac:
                        continue
                    if fresh.ip != device.ip or not is_identity_key(fresh.mac):
                        continue
                    record = self.comparison.suspected_rotation(
                        device, fresh.current_mac or fresh.mac, fresh.ip,
                    )
                    if record is not None:
                        record.device_id = device.id
                        self.db.record_mac_change(record)
                        evt = NetworkEvent(
                            event_type="mac_rotation_suspected",
                            severity="info",
                            message=(
                                f"Suspected MAC randomization rotation: "
                                f"{record.old_current_mac} -> {record.new_current_mac} "
                                f"reused IP {record.new_ip}. Devices remain separate."
                            ),
                            mac=record.new_current_mac,
                            ip=record.new_ip,
                        )
                        self.db.add_event(evt)
                        self.event_detected.emit(evt)
                        break
        except Exception:  # pragma: no cover
            logger.exception("Rotation detection failed")

    def _emit_offline_events(self) -> None:
        """Mark previously-online devices that didn't respond as offline and emit events."""
        try:
            for device in self.db.list_devices():
                if device.is_online:
                    continue  # already offline
                # If device.last_seen is recent (this scan) we already updated it
                # Skip the gateway - it's always considered online
                if device.ip == self.gateway_ip:
                    continue
                evt = NetworkEvent(
                    event_type="offline",
                    severity="info",
                    message=f"Device offline: {device.hostname or device.ip} ({device.identity_display})",
                    mac=device.identity_display,
                    ip=device.ip,
                )
                self.db.add_event(evt)
                self.event_detected.emit(evt)
        except Exception:  # pragma: no cover
            logger.exception("Failed to emit offline events")


class HostnameWorker(BaseWorker):
    """Resolves hostnames for a batch of IPs in the background."""

    hostname_resolved = Signal(str, str)  # ip, hostname
    batch_done = Signal(int)

    def __init__(self, ips: List[str], parent=None):
        super().__init__(parent)
        self.ips = ips
        from grid.intelligence.hostname import HostnameResolver
        self.resolver = HostnameResolver(timeout=0.4)

    def run(self) -> None:
        count = 0
        for ip in self.ips:
            if self._cancel:
                break
            hostname = self.resolver.resolve(ip) or ""
            if hostname:
                self.hostname_resolved.emit(ip, hostname)
                count += 1
        self.batch_done.emit(count)


class MonitorWorker(BaseWorker):
    """Periodic monitoring: re-scans the network and detects changes."""

    cycle_complete = Signal(int)  # number of devices in latest scan
    config_changed = Signal(str)  # description of the change

    def __init__(
        self,
        db: DatabaseManager,
        intelligence: IntelligenceEngine,
        interval_seconds: int = 60,
        enable_local_mac: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.db = db
        self.intelligence = intelligence
        self.interval_seconds = interval_seconds
        self.enable_local_mac = enable_local_mac
        self._detector = InterfaceDetector()
        self._last_interfaces: dict = {}

    def run(self) -> None:
        from time import sleep
        self._emit_log(f"Monitor started (interval {self.interval_seconds}s)")
        try:
            while not self._cancel:
                # Check for network configuration changes
                self._check_config_changes()

                # Run a scan
                iface = self._detector.get_default_interface()
                if iface is None:
                    self._emit_log("No usable interface; skipping cycle")
                else:
                    try:
                        local_adapters = (
                            LocalMacDetector().detect() if self.enable_local_mac else []
                        )
                        scanner = NetworkScanner(timeout=1.5)
                        result = scanner.scan(iface)
                        if result.success:
                            self._emit_log(
                                f"Monitor cycle: {len(result.hosts)} hosts"
                            )
                            for host in result.hosts:
                                if self._cancel:
                                    break
                                try:
                                    device = self.intelligence.enrich(
                                        host, gateway_ip=iface.gateway,
                                        local_adapters=local_adapters,
                                    )
                                    persisted = self.db.upsert_device(device)
                                    change = getattr(persisted, "last_mac_change", None)
                                    if change is not None:
                                        self.db.add_event(NetworkEvent(
                                            event_type="mac_change",
                                            severity="warning",
                                            message=(
                                                f"MAC address change for "
                                                f"{persisted.hostname or persisted.ip}: "
                                                f"{change.old_current_mac or 'Not Available'} "
                                                f"-> {change.new_current_mac}"
                                            ),
                                            mac=change.new_current_mac,
                                            ip=persisted.ip,
                                        ))
                                except Exception:  # pragma: no cover
                                    logger.exception("Monitor enrich failed")
                            self.cycle_complete.emit(len(result.hosts))
                    except Exception:  # pragma: no cover
                        logger.exception("Monitor scan failed")

                # Sleep in small increments so cancellation is responsive
                slept = 0
                while slept < self.interval_seconds and not self._cancel:
                    sleep(1)
                    slept += 1
        except Exception as exc:  # pragma: no cover
            logger.exception("MonitorWorker error")
            self.error.emit(str(exc))

    def _check_config_changes(self) -> None:
        """Detect when interfaces appear, disappear, or change IP."""
        try:
            current = {i.name: i.to_dict() for i in self._detector.list_interfaces()}
            if not self._last_interfaces:
                self._last_interfaces = current
                return

            for name, info in current.items():
                prev = self._last_interfaces.get(name)
                if prev is None:
                    evt = NetworkEvent(
                        event_type="config_change",
                        severity="info",
                        message=f"Network interface appeared: {name} ({info.get('ipv4')})",
                    )
                    self.db.add_event(evt)
                    self.config_changed.emit(evt.message)
                elif prev.get("ipv4") != info.get("ipv4") and info.get("ipv4"):
                    evt = NetworkEvent(
                        event_type="config_change",
                        severity="warning",
                        message=(
                            f"IP changed on {name}: "
                            f"{prev.get('ipv4')} -> {info.get('ipv4')}"
                        ),
                    )
                    self.db.add_event(evt)
                    self.config_changed.emit(evt.message)

            for name in self._last_interfaces:
                if name not in current:
                    evt = NetworkEvent(
                        event_type="config_change",
                        severity="warning",
                        message=f"Network interface disappeared: {name}",
                    )
                    self.db.add_event(evt)
                    self.config_changed.emit(evt.message)

            self._last_interfaces = current
        except Exception:  # pragma: no cover
            logger.exception("Config change detection failed")
