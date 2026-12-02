"""
QThread worker classes for GRID.

All long-running operations (network scanning, hostname resolution,
manufacturer lookup, periodic monitoring) run inside QThread subclasses so the
GUI stays responsive. Workers communicate via Qt signals.

Every worker honours a `cancel()` method so the GUI can request a graceful
shutdown, and every worker cleans itself up on `finished`.
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QThread, Signal

from grid.core.logging import get_logger
from grid.database.manager import DatabaseManager
from grid.database.models import Device, NetworkEvent
from grid.discovery.interfaces import InterfaceDetector, NetworkInterface
from grid.discovery.scanner import DiscoveredHost, NetworkScanner, ScanResult
from grid.intelligence.engine import IntelligenceEngine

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
    """Enriches discovered hosts and persists them to the database."""

    device_persisted = Signal(Device)
    event_detected = Signal(NetworkEvent)
    enrichment_done = Signal(int)  # number of devices persisted

    def __init__(
        self,
        hosts: List[DiscoveredHost],
        db: DatabaseManager,
        gateway_ip: str,
        intelligence: IntelligenceEngine,
        parent=None,
    ):
        super().__init__(parent)
        self.hosts = hosts
        self.db = db
        self.gateway_ip = gateway_ip
        self.intelligence = intelligence

    def run(self) -> None:
        persisted = 0
        try:
            # Mark all currently-known devices offline so only responding ones
            # come back online.
            self.db.mark_all_offline()

            for host in self.hosts:
                if self._cancel:
                    break
                try:
                    device = self.intelligence.enrich(host, gateway_ip=self.gateway_ip)
                    # Detect state transitions before upsert
                    previous = self.db.get_device_by_mac(device.mac) if host.mac else None

                    # New device detection
                    is_new = previous is None
                    # IP change detection
                    ip_changed = previous is not None and previous.ip != device.ip

                    persisted_device = self.db.upsert_device(device)
                    self.device_persisted.emit(persisted_device)
                    persisted += 1

                    if is_new and self.gateway_ip and device.ip != self.gateway_ip:
                        evt = NetworkEvent(
                            event_type="new_device",
                            severity="warning",
                            message=f"New device detected: {device.hostname or device.ip} ({device.mac})",
                            mac=device.mac,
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
                                f"IP change for {device.mac}: "
                                f"{previous.ip} -> {device.ip}"
                            ),
                            mac=device.mac,
                            ip=device.ip,
                        )
                        self.db.add_event(evt)
                        self.event_detected.emit(evt)
                except Exception:  # pragma: no cover
                    logger.exception("Failed to enrich host %s", getattr(host, "ip", "?"))

            # Devices that were known but not seen this scan -> offline
            self._emit_offline_events()
            self.enrichment_done.emit(persisted)
        except Exception as exc:  # pragma: no cover
            logger.exception("EnrichmentWorker error")
            self.error.emit(str(exc))
            self.enrichment_done.emit(persisted)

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
                    message=f"Device offline: {device.hostname or device.ip} ({device.mac})",
                    mac=device.mac,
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
        parent=None,
    ):
        super().__init__(parent)
        self.db = db
        self.intelligence = intelligence
        self.interval_seconds = interval_seconds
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
                                        host, gateway_ip=iface.gateway
                                    )
                                    self.db.upsert_device(device)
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
