"""
Monitoring Engine facade.

Provides a single, GUI-friendly interface to start/stop scanning and
continuous monitoring, hiding the QThread bookkeeping from the views.
"""
from __future__ import annotations

from typing import Callable, List, Optional

from PySide6.QtCore import QObject, Signal

from grid.core.logging import get_logger
from grid.database.manager import DatabaseManager
from grid.database.models import Device, NetworkEvent
from grid.discovery.interfaces import InterfaceDetector, NetworkInterface
from grid.discovery.remote_sources import RouterAPIClient
from grid.discovery.scanner import DiscoveredHost, ScanResult
from grid.intelligence.engine import IntelligenceEngine
from grid.monitoring.workers import (
    EnrichmentWorker,
    MonitorWorker,
    ScanWorker,
)

logger = get_logger("monitoring.engine")


class MonitoringEngine(QObject):
    """
    Orchestrates scan + enrichment + continuous monitoring workers.

    Emits high-level Qt signals the GUI can connect to:
        scan_started(str)
        scan_progress(int, int, str)
        scan_finished(ScanResult)
        device_added(Device)
        event_added(NetworkEvent)
        monitor_cycle(int)
    """

    scan_started = Signal(str)
    scan_progress = Signal(int, int, str)
    scan_finished = Signal(object)  # ScanResult
    device_added = Signal(object)   # Device
    event_added = Signal(object)    # NetworkEvent
    monitor_cycle = Signal(int)
    error = Signal(str)
    log = Signal(str)

    def __init__(
        self,
        db: DatabaseManager,
        intelligence: Optional[IntelligenceEngine] = None,
        enable_local_mac: bool = True,
        enable_dhcp_leases: bool = True,
        router_client: Optional[RouterAPIClient] = None,
        parent: Optional[QObject] = None,
    ):
        super().__init__(parent)
        self.db = db
        self.intelligence = intelligence or IntelligenceEngine()
        self.detector = InterfaceDetector()
        self.enable_local_mac = enable_local_mac
        self.enable_dhcp_leases = enable_dhcp_leases
        self.router_client = router_client

        self._scan_worker: Optional[ScanWorker] = None
        self._enrich_worker: Optional[EnrichmentWorker] = None
        self._monitor_worker: Optional[MonitorWorker] = None
        self._last_hosts: List[DiscoveredHost] = []
        self._last_interface: Optional[NetworkInterface] = None
        self._monitoring = False

    # ------------------------------------------------------------------ state
    def is_scanning(self) -> bool:
        return self._scan_worker is not None and self._scan_worker.isRunning()

    def is_monitoring(self) -> bool:
        return self._monitoring

    def last_interface(self) -> Optional[NetworkInterface]:
        return self._last_interface

    # ------------------------------------------------------------------ scan
    def start_scan(self, interface: Optional[NetworkInterface] = None, timeout: float = 2.0) -> bool:
        """Start a single scan. Returns False if a scan is already running."""
        if self.is_scanning():
            self.log.emit("A scan is already running")
            return False

        if interface is None:
            interface = self.detector.get_default_interface()
        if interface is None:
            self.error.emit("No usable network interface found")
            return False

        self._last_interface = interface
        self.scan_started.emit(f"{interface.name} ({interface.cidr})")
        self.log.emit(f"Starting scan on {interface.name} ({interface.cidr})")

        self._scan_worker = ScanWorker(interface, timeout=timeout, parent=self)
        self._scan_worker.progress.connect(self.scan_progress)
        self._scan_worker.log.connect(self.log)
        self._scan_worker.error.connect(self.error)
        self._scan_worker.host_found.connect(self._on_host_found)
        self._scan_worker.finished_scan.connect(self._on_scan_finished)
        # Auto-cleanup
        self._scan_worker.finished.connect(self._scan_worker.deleteLater)
        self._scan_worker.start()
        return True

    def cancel_scan(self) -> None:
        if self._scan_worker and self._scan_worker.isRunning():
            self._scan_worker.cancel()

    def _on_host_found(self, host: DiscoveredHost) -> None:
        self._last_hosts.append(host)

    def _on_scan_finished(self, result: ScanResult) -> None:
        self.scan_finished.emit(result)
        if not result.success:
            self.error.emit(result.error or "Scan failed")
            return
        # Kick off enrichment
        self._start_enrichment(result.hosts)

    # ------------------------------------------------------------------ enrichment
    def _start_enrichment(self, hosts: List[DiscoveredHost]) -> None:
        if not hosts:
            self.log.emit("No hosts discovered")
            return
        gateway_ip = self._last_interface.gateway if self._last_interface else ""
        self._enrich_worker = EnrichmentWorker(
            hosts, self.db, gateway_ip, self.intelligence,
            enable_local_mac=self.enable_local_mac,
            enable_dhcp_leases=self.enable_dhcp_leases,
            router_client=self.router_client,
            scan_interface=self._last_interface.name if self._last_interface else "",
            parent=self,
        )
        self._enrich_worker.device_persisted.connect(self.device_added)
        self._enrich_worker.event_detected.connect(self.event_added)
        self._enrich_worker.log.connect(self.log)
        self._enrich_worker.error.connect(self.error)
        self._enrich_worker.finished.connect(self._enrich_worker.deleteLater)
        self._enrich_worker.start()

    # ------------------------------------------------------------------ monitor
    def start_monitoring(self, interval_seconds: int = 60) -> bool:
        if self._monitoring:
            return False
        self._monitor_worker = MonitorWorker(
            self.db, self.intelligence, interval_seconds=interval_seconds,
            enable_local_mac=self.enable_local_mac, parent=self,
        )
        self._monitor_worker.cycle_complete.connect(self.monitor_cycle)
        self._monitor_worker.log.connect(self.log)
        self._monitor_worker.error.connect(self.error)
        self._monitor_worker.finished.connect(self._monitor_worker.deleteLater)
        self._monitor_worker.finished.connect(lambda: setattr(self, "_monitoring", False))
        self._monitoring = True
        self._monitor_worker.start()
        self.log.emit("Continuous monitoring enabled")
        return True

    def stop_monitoring(self) -> None:
        if self._monitor_worker and self._monitor_worker.isRunning():
            self._monitor_worker.cancel()
            self._monitoring = False
            self.log.emit("Continuous monitoring stopped")

    # ------------------------------------------------------------------ cleanup
    def shutdown(self) -> None:
        """Cancel all running workers and wait briefly for them to exit."""
        self.stop_monitoring()
        self.cancel_scan()
        workers = [w for w in (self._scan_worker, self._enrich_worker, self._monitor_worker) if w]
        for worker in workers:
            if worker.isRunning():
                worker.wait(3000)
        logger.info("MonitoringEngine shutdown complete")
