"""Settings view - configure scan, monitor, GUI, and database options."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget, QMessageBox,
    QDoubleSpinBox,
)

from grid.core.config import Config
from grid.gui.theme import COLOR_ACCENT, COLOR_TEXT_DIM


class SettingsView(QWidget):
    """Application settings editor."""

    settings_saved = Signal()
    scan_now_requested = Signal()

    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self._config = config
        self._build_ui()
        self._load_from_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        title = QLabel("SETTINGS")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        # --- Discovery group ---
        discovery_group = QGroupBox("DISCOVERY")
        discovery_form = QFormLayout(discovery_group)
        discovery_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.spin_timeout = QDoubleSpinBox()
        self.spin_timeout.setRange(0.5, 10.0)
        self.spin_timeout.setSingleStep(0.5)
        self.spin_timeout.setSuffix(" s")
        discovery_form.addRow("Scan timeout:", self.spin_timeout)

        self.spin_scan_interval = QSpinBox()
        self.spin_scan_interval.setRange(30, 3600)
        self.spin_scan_interval.setSuffix(" s")
        discovery_form.addRow("Auto-scan interval:", self.spin_scan_interval)

        self.cb_auto_start = QCheckBox("Start scanning automatically on launch")
        discovery_form.addRow(self.cb_auto_start)

        self.cb_resolve_hostnames = QCheckBox("Resolve hostnames (slower)")
        discovery_form.addRow(self.cb_resolve_hostnames)

        layout.addWidget(discovery_group)

        # --- Monitoring group ---
        monitor_group = QGroupBox("MONITORING")
        monitor_form = QFormLayout(monitor_group)
        monitor_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.spin_monitor_interval = QSpinBox()
        self.spin_monitor_interval.setRange(15, 3600)
        self.spin_monitor_interval.setSuffix(" s")
        monitor_form.addRow("Monitor interval:", self.spin_monitor_interval)

        self.cb_alert_new = QCheckBox("Alert on new devices")
        monitor_form.addRow(self.cb_alert_new)
        self.cb_alert_ip = QCheckBox("Alert on IP changes")
        monitor_form.addRow(self.cb_alert_ip)
        self.cb_alert_offline = QCheckBox("Alert when devices go offline")
        monitor_form.addRow(self.cb_alert_offline)

        layout.addWidget(monitor_group)

        # --- Dual MAC detection group ---
        mac_group = QGroupBox("DUAL MAC ADDRESS DETECTION")
        mac_form = QFormLayout(mac_group)
        mac_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.cb_local_mac = QCheckBox(
            "Read permanent MAC of this machine (Linux ethtool / Windows CIM / macOS)"
        )
        mac_form.addRow(self.cb_local_mac)

        self.cb_dhcp_leases = QCheckBox(
            "Corroborate scans with DHCP lease tables (current MACs only)"
        )
        mac_form.addRow(self.cb_dhcp_leases)

        self.cb_router_api = QCheckBox(
            "Query authorized router/AP management API (disabled by default)"
        )
        mac_form.addRow(self.cb_router_api)

        self.edit_router_url = QLineEdit()
        self.edit_router_url.setPlaceholderText(
            "https://router/api/clients (must return JSON; permanent MAC only "
            "when explicitly exposed)"
        )
        mac_form.addRow("API URL:", self.edit_router_url)

        self.cb_router_trust = QCheckBox(
            "Trust API-exposed permanent MACs (store as Verified)"
        )
        mac_form.addRow(self.cb_router_trust)

        note = QLabel(
            "API tokens are read from the GRID_ROUTER_API_TOKEN environment "
            "variable and never stored on disk. GRID never guesses a "
            "permanent MAC; when it cannot be retrieved it reports "
            "'Not Available' for local adapters and 'Not available remotely' "
            "for remote devices."
        )
        note.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        note.setWordWrap(True)
        mac_form.addRow(note)

        layout.addWidget(mac_group)

        # --- GUI group ---
        gui_group = QGroupBox("INTERFACE")
        gui_form = QFormLayout(gui_group)
        gui_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.cb_show_offline = QCheckBox("Show offline devices in topology")
        gui_form.addRow(self.cb_show_offline)
        self.cb_topology_anim = QCheckBox("Animate topology")
        gui_form.addRow(self.cb_topology_anim)

        layout.addWidget(gui_group)

        # --- Database group ---
        db_group = QGroupBox("DATABASE")
        db_form = QFormLayout(db_group)
        db_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.lbl_db_path = QLabel(self._config.app.db_path)
        self.lbl_db_path.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-family: monospace;")
        self.lbl_db_path.setWordWrap(True)
        db_form.addRow("Path:", self.lbl_db_path)
        layout.addWidget(db_group)

        layout.addStretch()

        # --- Save / Reset ---
        btn_row = QHBoxLayout()
        self.btn_save = QPushButton("Save Settings")
        self.btn_save.setObjectName("ScanButton")
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_save)
        self.btn_reset = QPushButton("Reset to Defaults")
        self.btn_reset.clicked.connect(self._on_reset)
        btn_row.addWidget(self.btn_reset)
        btn_row.addStretch()
        layout.addLayout(btn_row)

    def _load_from_config(self) -> None:
        app = self._config.app
        self.spin_timeout.setValue(app.scan_timeout)
        self.spin_scan_interval.setValue(app.scan_interval_seconds)
        self.cb_auto_start.setChecked(app.scan_auto_start)
        self.cb_resolve_hostnames.setChecked(app.scan_resolve_hostnames)
        self.spin_monitor_interval.setValue(app.monitor_interval_seconds)
        self.cb_alert_new.setChecked(app.monitor_alert_new_devices)
        self.cb_alert_ip.setChecked(app.monitor_alert_ip_changes)
        self.cb_alert_offline.setChecked(app.monitor_alert_offline)
        self.cb_show_offline.setChecked(app.gui_show_offline_devices)
        self.cb_topology_anim.setChecked(app.gui_topology_animation)
        self.cb_local_mac.setChecked(app.local_mac_detection)
        self.cb_dhcp_leases.setChecked(app.dhcp_lease_corroboration)
        self.cb_router_api.setChecked(app.router_api_enabled)
        self.edit_router_url.setText(app.router_api_url)
        self.cb_router_trust.setChecked(app.router_api_trust_permanent)

    def _on_save(self) -> None:
        app = self._config.app
        app.scan_timeout = self.spin_timeout.value()
        app.scan_interval_seconds = self.spin_scan_interval.value()
        app.scan_auto_start = self.cb_auto_start.isChecked()
        app.scan_resolve_hostnames = self.cb_resolve_hostnames.isChecked()
        app.monitor_interval_seconds = self.spin_monitor_interval.value()
        app.monitor_alert_new_devices = self.cb_alert_new.isChecked()
        app.monitor_alert_ip_changes = self.cb_alert_ip.isChecked()
        app.monitor_alert_offline = self.cb_alert_offline.isChecked()
        app.gui_show_offline_devices = self.cb_show_offline.isChecked()
        app.gui_topology_animation = self.cb_topology_anim.isChecked()
        app.local_mac_detection = self.cb_local_mac.isChecked()
        app.dhcp_lease_corroboration = self.cb_dhcp_leases.isChecked()
        app.router_api_enabled = self.cb_router_api.isChecked()
        app.router_api_url = self.edit_router_url.text().strip()
        app.router_api_trust_permanent = self.cb_router_trust.isChecked()
        if self._config.save():
            QMessageBox.information(self, "Settings Saved", "Settings have been saved.")
            self.settings_saved.emit()
        else:
            QMessageBox.warning(self, "Save Failed", "Could not write the config file.")

    def _on_reset(self) -> None:
        reply = QMessageBox.question(
            self, "Reset Settings",
            "Reset all settings to defaults? Your data is preserved.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._config.reset()
            self._load_from_config()
