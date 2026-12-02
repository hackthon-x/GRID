"""
Main GRID application window.

Hosts the sidebar navigation, top bar, and stacked view pages. Owns the
MonitoringEngine and wires every view's signals to the database and engine.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QSizePolicy, QStackedWidget, QVBoxLayout,
    QWidget, QStatusBar,
)

from grid import __app_full_name__, __app_name__, __version__
from grid.core.config import Config
from grid.core.logging import get_logger
from grid.database.manager import DatabaseManager
from grid.database.models import Device, NetworkEvent
from grid.discovery.interfaces import InterfaceDetector, NetworkInterface
from grid.discovery.remote_sources import RouterAPIClient
from grid.gui.theme import COLOR_ACCENT, COLOR_TEXT_DIM
from grid.gui.views import (
    AnalyticsView, DashboardView, InventoryView, NotificationsView,
    ReportsView, SettingsView, TopologyViewPage,
)
from grid.intelligence.engine import IntelligenceEngine
from grid.monitoring.monitor import MonitoringEngine

logger = get_logger("gui.main_window")


class MainWindow(QMainWindow):
    """GRID main window."""

    def __init__(
        self,
        config: Config,
        db: DatabaseManager,
        intelligence: IntelligenceEngine,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.config = config
        self.db = db
        self.intelligence = intelligence
        self.detector = InterfaceDetector()
        # Dual MAC address detection sources (authorized access only)
        router_client = None
        if config.app.router_api_enabled and config.app.router_api_url:
            router_client = RouterAPIClient(
                base_url=config.app.router_api_url,
                source_name="router_api",
                trust_permanent_fields=config.app.router_api_trust_permanent,
            )
        self.engine = MonitoringEngine(
            db=db,
            intelligence=intelligence,
            enable_local_mac=config.app.local_mac_detection,
            enable_dhcp_leases=config.app.dhcp_lease_corroboration,
            router_client=router_client,
            parent=self,
        )

        self._current_interface: Optional[NetworkInterface] = None
        self._trend_online: List[float] = []
        self._trend_total: List[float] = []
        self._device_cache: List[Device] = []

        self._build_ui()
        self._connect_signals()
        self._refresh_interface_combo()
        self._refresh_data()

        # Periodic UI refresh
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(config.app.gui_refresh_interval_ms)
        self.refresh_timer.timeout.connect(self._refresh_data)
        self.refresh_timer.start()

        # Auto-start monitoring if enabled
        if config.app.scan_auto_start:
            QTimer.singleShot(500, self._on_scan_clicked)

        # Initial size
        self.resize(config.app.gui_window_width, config.app.gui_window_height)
        self.setWindowTitle(f"{__app_name__} - {__app_full_name__}")

    # ------------------------------------------------------------------ build
    def _build_ui(self) -> None:
        central = QWidget()
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Build the stack first so the sidebar can reference it
        self.stack = QStackedWidget()
        self.dashboard_view = DashboardView()
        self.inventory_view = InventoryView()
        self.topology_view = TopologyViewPage()
        self.analytics_view = AnalyticsView()
        self.notifications_view = NotificationsView()
        self.reports_view = ReportsView()
        self.settings_view = SettingsView(self.config)

        self.stack.addWidget(self.dashboard_view)      # 0
        self.stack.addWidget(self.inventory_view)      # 1
        self.stack.addWidget(self.topology_view)       # 2
        self.stack.addWidget(self.analytics_view)      # 3
        self.stack.addWidget(self.notifications_view)  # 4
        self.stack.addWidget(self.reports_view)        # 5
        self.stack.addWidget(self.settings_view)       # 6

        # Now build the sidebar (references self.stack)
        outer.addWidget(self._build_sidebar())

        # Right area: top bar + stack
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(self._build_top_bar())
        right.addWidget(self.stack, stretch=1)

        right_widget = QWidget()
        right_widget.setLayout(right)
        outer.addWidget(right_widget, stretch=1)

        self.setCentralWidget(central)

        # Status bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; padding: 0 12px;")
        self.status.addWidget(self.status_label)

        # Menu bar (minimal)
        self._build_menu()

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Brand header
        header = QFrame()
        header.setObjectName("SidebarHeader")
        header.setFixedHeight(90)
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(20, 18, 20, 14)
        header_layout.setSpacing(2)
        brand = QLabel(__app_name__)
        brand.setObjectName("BrandTitle")
        brand.setAlignment(Qt.AlignmentFlag.AlignLeft)
        subtitle = QLabel("NETWORK INTELLIGENCE")
        subtitle.setObjectName("BrandSubtitle")
        header_layout.addWidget(brand)
        header_layout.addWidget(subtitle)
        layout.addWidget(header)

        # Nav buttons
        self.nav_buttons = []
        nav_items = [
            ("DASHBOARD", 0),
            ("DEVICE INVENTORY", 1),
            ("TOPOLOGY MAP", 2),
            ("ANALYTICS", 3),
            ("NOTIFICATIONS", 4),
            ("REPORTS", 5),
            ("SETTINGS", 6),
        ]
        for label, idx in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, i=idx: self._switch_view(i))
            layout.addWidget(btn)
            self.nav_buttons.append((btn, idx))

        # Default to dashboard
        self.nav_buttons[0][0].setChecked(True)
        self.stack.setCurrentIndex(0)

        layout.addStretch()

        # Footer: monitoring status
        self.monitor_status = QLabel("● MONITORING IDLE")
        self.monitor_status.setObjectName("StatusText")
        layout.addWidget(self.monitor_status)

        version_label = QLabel(f"v{__version__}")
        version_label.setObjectName("StatusText")
        layout.addWidget(version_label)

        return sidebar

    def _build_top_bar(self) -> QFrame:
        top = QFrame()
        top.setObjectName("TopBar")
        top.setFixedHeight(64)
        layout = QHBoxLayout(top)
        layout.setContentsMargins(20, 12, 20, 12)
        layout.setSpacing(14)

        self.view_title = QLabel("DASHBOARD")
        self.view_title.setObjectName("TopBarTitle")
        layout.addWidget(self.view_title)
        layout.addStretch()

        # Network status pill
        self.net_status = QLabel("NETWORK: —")
        self.net_status.setObjectName("NetworkStatus")
        layout.addWidget(self.net_status)

        # Interface selector
        layout.addWidget(QLabel("INTERFACE:"))
        self.iface_combo = QComboBox()
        self.iface_combo.setMinimumWidth(180)
        self.iface_combo.currentIndexChanged.connect(self._on_interface_changed)
        layout.addWidget(self.iface_combo)

        # Scan button
        self.scan_button = QPushButton("SCAN NETWORK")
        self.scan_button.setObjectName("ScanButton")
        self.scan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_button.clicked.connect(self._on_scan_clicked)
        layout.addWidget(self.scan_button)

        # Monitor toggle
        self.monitor_button = QPushButton("START MONITOR")
        self.monitor_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.monitor_button.clicked.connect(self._on_monitor_toggled)
        layout.addWidget(self.monitor_button)

        return top

    def _build_menu(self) -> None:
        menubar = self.menuBar()
        menubar.setNativeMenuBar(True)

        file_menu = menubar.addMenu("&File")
        act_export = QAction("&Export Report...", self)
        act_export.triggered.connect(lambda: self._switch_view(5))
        file_menu.addAction(act_export)
        file_menu.addSeparator()
        act_quit = QAction("&Quit", self)
        act_quit.setShortcut("Ctrl+Q")
        act_quit.triggered.connect(self.close)
        file_menu.addAction(act_quit)

        scan_menu = menubar.addMenu("&Scan")
        act_scan = QAction("&Scan Now", self)
        act_scan.setShortcut("Ctrl+R")
        act_scan.triggered.connect(self._on_scan_clicked)
        scan_menu.addAction(act_scan)
        act_monitor = QAction("Toggle &Monitoring", self)
        act_monitor.triggered.connect(self._on_monitor_toggled)
        scan_menu.addAction(act_monitor)

        help_menu = menubar.addMenu("&Help")
        act_about = QAction("&About GRID", self)
        act_about.triggered.connect(self._show_about)
        help_menu.addAction(act_about)

    # ------------------------------------------------------------------ wiring
    def _connect_signals(self) -> None:
        self.engine.scan_started.connect(self._on_scan_started)
        self.engine.scan_progress.connect(self._on_scan_progress)
        self.engine.scan_finished.connect(self._on_scan_finished)
        self.engine.device_added.connect(self._on_device_added)
        self.engine.event_added.connect(self._on_event_added)
        self.engine.monitor_cycle.connect(self._on_monitor_cycle)
        self.engine.log.connect(self._on_engine_log)
        self.engine.error.connect(self._on_engine_error)

        # Inventory actions
        self.inventory_view.device_trust_toggled.connect(self._on_trust_toggled)
        self.inventory_view.device_label_changed.connect(self._on_label_changed)
        self.inventory_view.device_deleted.connect(self._on_device_deleted)
        self.inventory_view.device_table.device_selected.connect(self._on_inventory_device_selected)

        # Reports
        self.reports_view.export_requested.connect(self._on_export_requested)

        # Notifications
        self.notifications_view.acknowledge_requested.connect(self._on_ack_event)
        self.notifications_view.acknowledge_all_requested.connect(self._on_ack_all_events)

        # Settings
        self.settings_view.settings_saved.connect(self._on_settings_saved)

    # ------------------------------------------------------------------ views
    def _switch_view(self, idx: int) -> None:
        self.stack.setCurrentIndex(idx)
        titles = [
            "DASHBOARD", "DEVICE INVENTORY", "NETWORK TOPOLOGY",
            "ANALYTICS", "NOTIFICATIONS", "REPORTS & EXPORTS", "SETTINGS",
        ]
        self.view_title.setText(titles[idx])
        for btn, i in self.nav_buttons:
            btn.setChecked(i == idx)
        # Refresh the view we just opened
        if idx == 0:
            self._refresh_dashboard()
        elif idx == 1:
            self._refresh_inventory()
        elif idx == 2:
            self._refresh_topology()
        elif idx == 3:
            self._refresh_analytics()
        elif idx == 4:
            self._refresh_notifications()

    # ------------------------------------------------------------------ data
    def _refresh_interface_combo(self) -> None:
        self.iface_combo.blockSignals(True)
        self.iface_combo.clear()
        for iface in self.detector.list_interfaces():
            label = f"{iface.name} ({iface.ipv4 or iface.ipv6 or '—'})"
            self.iface_combo.addItem(label, iface)
        # Select default interface
        default = self.detector.get_default_interface()
        if default:
            for i in range(self.iface_combo.count()):
                if self.iface_combo.itemData(i).name == default.name:
                    self.iface_combo.setCurrentIndex(i)
                    self._current_interface = default
                    break
        self.iface_combo.blockSignals(False)
        self._update_network_status()

    def _update_network_status(self) -> None:
        iface = self._current_interface
        if iface:
            self.net_status.setText(
                f"NETWORK: {iface.name} · {iface.ipv4 or '—'} · {iface.cidr}"
            )
        else:
            self.net_status.setText("NETWORK: NO INTERFACE")

    def _refresh_data(self) -> None:
        """Periodic refresh of dashboard and current view."""
        try:
            self._device_cache = self.db.list_devices()
            self._refresh_dashboard()
            current = self.stack.currentIndex()
            if current == 1:
                self._refresh_inventory()
            elif current == 2:
                self._refresh_topology()
            elif current == 3:
                self._refresh_analytics()
            elif current == 4:
                self._refresh_notifications()
        except Exception:  # pragma: no cover
            logger.exception("Periodic refresh failed")

    def _refresh_dashboard(self) -> None:
        counts = self.db.count_devices()
        try:
            counts["mac_verified"] = self.db.count_mac_stats().get("verified", 0)
        except Exception:
            counts["mac_verified"] = 0
        events = self.db.list_events(limit=20)
        # "New today" = events of type new_device in last 24h
        cutoff = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
        try:
            new_today = sum(1 for e in self.db.list_events(limit=500) if e.event_type == "new_device" and e.timestamp >= cutoff)
        except Exception:
            new_today = 0
        counts["new_today"] = new_today
        self.dashboard_view.update_stats(counts)
        self.dashboard_view.update_devices(self._device_cache)
        self.dashboard_view.update_events(events)
        gateway_ip = self._current_interface.gateway if self._current_interface else ""
        self.dashboard_view.update_topology(self._device_cache, gateway_ip=gateway_ip)
        self.dashboard_view.update_charts(counts, self._trend_online)

    def _refresh_inventory(self) -> None:
        self.inventory_view.set_devices(self._device_cache)

    def _refresh_topology(self) -> None:
        gateway_ip = self._current_interface.gateway if self._current_interface else ""
        self.topology_view.update_topology(self._device_cache, gateway_ip=gateway_ip)

    def _refresh_analytics(self) -> None:
        self.analytics_view.update_analytics(
            self._device_cache,
            trend_online=self._trend_online,
            trend_total=self._trend_total,
        )

    def _refresh_notifications(self) -> None:
        self.notifications_view.set_events(self.db.list_events(limit=500))

    # ------------------------------------------------------------------ scan
    def _on_scan_clicked(self) -> None:
        if not self._current_interface:
            QMessageBox.warning(self, "No Interface", "Please select a network interface.")
            return
        self.engine.start_scan(self._current_interface, timeout=self.config.app.scan_timeout)

    def _on_scan_started(self, msg: str) -> None:
        self.scan_button.setEnabled(False)
        self.scan_button.setText("SCANNING...")
        self.status_label.setText(f"Scan started: {msg}")
        self.status_label.setStyleSheet(f"color: {COLOR_ACCENT}; padding: 0 12px;")

    def _on_scan_progress(self, current: int, total: int, msg: str) -> None:
        self.status_label.setText(f"Scan progress: {current}/{total} - {msg}")

    def _on_scan_finished(self, result) -> None:
        self.scan_button.setEnabled(True)
        self.scan_button.setText("SCAN NETWORK")
        if result.success:
            self.status_label.setText(
                f"Scan complete: {len(result.hosts)} hosts found in "
                f"{result.duration_seconds:.1f}s"
            )
            # Update trend
            self._trend_online.append(len([h for h in result.hosts if h.mac]))
            self._trend_total.append(len(result.hosts))
            if len(self._trend_online) > 24:
                self._trend_online.pop(0)
            if len(self._trend_total) > 24:
                self._trend_total.pop(0)
        else:
            self.status_label.setText(f"Scan failed: {result.error}")
        self._refresh_data()

    def _on_device_added(self, device: Device) -> None:
        self.dashboard_view.add_device(device)
        self.inventory_view.add_device(device)

    def _on_event_added(self, event: NetworkEvent) -> None:
        self.dashboard_view.add_event(event)
        self.notifications_view.add_event(event)

    def _on_monitor_cycle(self, count: int) -> None:
        self.status_label.setText(f"Monitor cycle: {count} hosts")

    def _on_engine_log(self, msg: str) -> None:
        logger.info(msg)

    def _on_engine_error(self, msg: str) -> None:
        logger.error(msg)
        self.status_label.setText(f"Error: {msg}")

    # ------------------------------------------------------------------ monitor
    def _on_monitor_toggled(self) -> None:
        if self.engine.is_monitoring():
            self.engine.stop_monitoring()
            self.monitor_button.setText("START MONITOR")
            self.monitor_status.setText("● MONITORING IDLE")
            self.monitor_status.setStyleSheet(f"color: {COLOR_TEXT_DIM}; padding: 8px 18px;")
        else:
            interval = self.config.app.monitor_interval_seconds
            if self.engine.start_monitoring(interval_seconds=interval):
                self.monitor_button.setText("STOP MONITOR")
                self.monitor_status.setText("● MONITORING NETWORK")
                self.monitor_status.setStyleSheet(f"color: {COLOR_ACCENT}; padding: 8px 18px;")

    # ------------------------------------------------------------------ inventory actions
    def _on_interface_changed(self, idx: int) -> None:
        if idx >= 0:
            self._current_interface = self.iface_combo.itemData(idx)
            self._update_network_status()

    def _on_inventory_device_selected(self, device_id: int) -> None:
        if device_id and device_id > 0:
            history = self.db.get_device_history(device_id)
            self.inventory_view.set_device_history(history)
            try:
                mac_history = self.db.get_mac_change_history(device_id)
            except Exception:
                mac_history = []
            self.inventory_view.set_mac_history(mac_history)

    def _on_trust_toggled(self, device_id: int, trusted: bool) -> None:
        try:
            self.db.set_device_trusted(device_id, trusted)
            self._refresh_data()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))

    def _on_label_changed(self, device_id: int, label: str) -> None:
        try:
            self.db.update_device_label(device_id, label)
            self._refresh_data()
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))

    def _on_device_deleted(self, device_id: int) -> None:
        try:
            self.db.delete_device(device_id)
            self._refresh_data()
            QMessageBox.information(self, "Deleted", "Device has been removed.")
        except Exception as exc:
            QMessageBox.warning(self, "Error", str(exc))

    # ------------------------------------------------------------------ reports
    def _on_export_requested(self, fmt: str, path: str, include_events: bool) -> None:
        try:
            devices = self.db.list_devices()
            events = self.db.list_events(limit=500) if include_events else []
            if fmt == "csv":
                from grid.export import CSVExporter
                if include_events:
                    base, ext = path.rsplit(".", 1) if "." in path else (path, "")
                    CSVExporter.export_devices(devices, path)
                    CSVExporter.export_events(events, f"{base}_events.{ext}")
                else:
                    CSVExporter.export_devices(devices, path)
            elif fmt == "xlsx":
                from grid.export import ExcelExporter
                ExcelExporter.export_full_report(devices, events, path)
            elif fmt == "json":
                from grid.export import JSONExporter
                JSONExporter.export_full_report(devices, events, path)
            elif fmt == "html":
                from grid.export import HTMLReporter
                HTMLReporter.generate(devices, events, path)
            elif fmt == "pdf":
                from grid.export import PDFReporter
                PDFReporter.generate(devices, events, path)
            QMessageBox.information(self, "Export Complete", f"Report saved to:\n{path}")
        except Exception as exc:
            QMessageBox.warning(self, "Export Failed", str(exc))

    # ------------------------------------------------------------------ notifications
    def _on_ack_event(self, event_id: int) -> None:
        self.db.acknowledge_event(event_id)
        self._refresh_notifications()

    def _on_ack_all_events(self) -> None:
        self.db.acknowledge_all_events()
        self._refresh_notifications()

    # ------------------------------------------------------------------ settings
    def _on_settings_saved(self) -> None:
        self.refresh_timer.setInterval(self.config.app.gui_refresh_interval_ms)
        # Apply dual-MAC source toggles live (router client needs a restart)
        self.engine.enable_local_mac = self.config.app.local_mac_detection
        self.engine.enable_dhcp_leases = self.config.app.dhcp_lease_corroboration

    # ------------------------------------------------------------------ about
    def _show_about(self) -> None:
        QMessageBox.about(
            self, "About GRID",
            f"<h2>{__app_name__}</h2>"
            f"<p><b>{__app_full_name__}</b></p>"
            f"<p>Version {__version__}</p>"
            f"<p><i>\"SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK.\"</i></p>"
            f"<p>A Kali Linux desktop application for authorized local network "
            f"discovery, device intelligence, and continuous monitoring.</p>",
        )

    # ------------------------------------------------------------------ close
    def closeEvent(self, event: QCloseEvent) -> None:
        # Save window size
        self.config.app.gui_window_width = self.width()
        self.config.app.gui_window_height = self.height()
        self.config.save()

        # Shutdown workers
        self.refresh_timer.stop()
        self.engine.shutdown()
        # Wait for any lingering workers
        import time
        for _ in range(20):
            if not self.engine.is_scanning() and not self.engine.is_monitoring():
                break
            time.sleep(0.1)
            QApplication.processEvents()

        # Save intelligence state
        logger.info("GRID shutdown complete")
        super().closeEvent(event)
