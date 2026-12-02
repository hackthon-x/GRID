"""Device inventory view - full searchable device table with detail panel.

GRID 1.1.0 adds dual MAC address information to the detail panel:
current MAC, permanent MAC, comparison verdict, MAC type, verification
status, detection source and a dedicated MAC change history feed.
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSplitter,
    QVBoxLayout, QWidget, QFormLayout, QPlainTextEdit, QMessageBox,
)

from grid.database.models import Device, DeviceHistory, MacChangeRecord, NetworkEvent
from grid.discovery.mac_analysis import DETECTION_METHOD_LOCAL
from grid.gui.theme import COLOR_ACCENT, COLOR_CRIT, COLOR_INFO, COLOR_TEXT_DIM, COLOR_WARN
from grid.gui.widgets import DeviceTable


def _status_color(device: Device) -> str:
    """Color the MAC comparison line by its verdict."""
    if device.permanent_mac and device.permanent_mac_verified:
        if device.current_mac == device.permanent_mac:
            return COLOR_ACCENT
        return COLOR_CRIT
    if device.permanent_mac:
        return COLOR_WARN
    return COLOR_TEXT_DIM


def _mac_type_color(mac_type: str) -> str:
    return {
        "Permanent": COLOR_ACCENT,
        "Randomized (suspected)": COLOR_CRIT,
        "Locally Administered": COLOR_WARN,
        "Unverified": COLOR_INFO,
        "Unknown": COLOR_TEXT_DIM,
    }.get(mac_type, COLOR_TEXT_DIM)


def _verification_color(verification: str) -> str:
    return {
        "Verified": COLOR_ACCENT,
        "Unverified": COLOR_WARN,
        "Unavailable": COLOR_TEXT_DIM,
    }.get(verification, COLOR_TEXT_DIM)


def _comparison_text(device: Device) -> str:
    """Human-readable current-vs-permanent comparison verdict."""
    if not device.mac_observed or not device.current_mac:
        return "CURRENT MAC NOT OBSERVED"
    if device.permanent_mac and device.permanent_mac_verified:
        if device.current_mac == device.permanent_mac:
            return "MATCH - current MAC equals the verified permanent MAC"
        return "MISMATCH - current MAC differs from the verified permanent MAC"
    if device.permanent_mac:
        return "UNVERIFIED PERMANENT MAC ON RECORD"
    if device.detection_method == DETECTION_METHOD_LOCAL:
        return "Permanent MAC Address: Not Available"
    return "Permanent MAC Address: Not available remotely"


class InventoryView(QWidget):
    """Full device inventory with search and a detail panel."""

    device_trust_toggled = Signal(int, bool)
    device_label_changed = Signal(int, str)
    device_deleted = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_device: Optional[Device] = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Header row: title + search
        header = QHBoxLayout()
        title = QLabel("DEVICE INVENTORY")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch()

        search_label = QLabel("SEARCH:")
        search_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        header.addWidget(search_label)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("IP, MAC, hostname, vendor...")
        self.search_input.setMinimumWidth(240)
        self.search_input.textChanged.connect(self._on_search)
        header.addWidget(self.search_input)

        layout.addLayout(header)

        # Splitter: table | detail panel
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: device table
        table_frame = QFrame()
        table_layout = QVBoxLayout(table_frame)
        table_layout.setContentsMargins(0, 0, 0, 0)
        self.device_table = DeviceTable()
        table_layout.addWidget(self.device_table)
        splitter.addWidget(table_frame)

        # Right: detail panel
        detail_frame = QFrame()
        detail_layout = QVBoxLayout(detail_frame)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.setSpacing(8)

        detail_title = QLabel("DEVICE DETAILS")
        detail_title.setObjectName("SectionTitle")
        detail_layout.addWidget(detail_title)

        self.detail_form = QFormLayout()
        self.detail_form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.detail_form.setContentsMargins(8, 8, 8, 8)
        self.detail_form.setHorizontalSpacing(12)
        self.detail_form.setVerticalSpacing(8)

        self.lbl_hostname = QLabel("—")
        self.lbl_ip = QLabel("—")
        self.lbl_mac = QLabel("—")            # current MAC
        self.lbl_permanent_mac = QLabel("—")  # permanent MAC
        self.lbl_mac_type = QLabel("—")
        self.lbl_verification = QLabel("—")
        self.lbl_comparison = QLabel("—")
        self.lbl_vendor = QLabel("—")
        self.lbl_source = QLabel("—")         # detection method + interface
        self.lbl_type = QLabel("—")
        self.lbl_os = QLabel("—")
        self.lbl_status = QLabel("—")
        self.lbl_trust = QLabel("—")
        self.lbl_first_seen = QLabel("—")
        self.lbl_last_seen = QLabel("—")

        for label_text, widget in [
            ("Hostname", self.lbl_hostname),
            ("IP Address", self.lbl_ip),
            ("Current MAC Address", self.lbl_mac),
            ("Permanent MAC Address", self.lbl_permanent_mac),
            ("MAC Comparison", self.lbl_comparison),
            ("MAC Type", self.lbl_mac_type),
            ("Verification", self.lbl_verification),
            ("Manufacturer", self.lbl_vendor),
            ("Detection Source", self.lbl_source),
            ("Type", self.lbl_type),
            ("OS Guess", self.lbl_os),
            ("Status", self.lbl_status),
            ("Trust", self.lbl_trust),
            ("First Seen", self.lbl_first_seen),
            ("Last Seen", self.lbl_last_seen),
        ]:
            label = QLabel(label_text.upper())
            label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
            self.detail_form.addRow(label, widget)

        detail_layout.addLayout(self.detail_form)

        # Label editor
        label_edit_label = QLabel("CUSTOM LABEL")
        label_edit_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        detail_layout.addWidget(label_edit_label)
        self.label_input = QLineEdit()
        self.label_input.setPlaceholderText("Add a friendly name...")
        self.label_input.returnPressed.connect(self._on_save_label)
        detail_layout.addWidget(self.label_input)

        # Notes
        notes_label = QLabel("NOTES")
        notes_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        detail_layout.addWidget(notes_label)
        self.notes_input = QPlainTextEdit()
        self.notes_input.setMaximumHeight(60)
        detail_layout.addWidget(self.notes_input)

        # Action buttons
        actions = QHBoxLayout()
        self.btn_trust = QPushButton("Mark Trusted")
        self.btn_trust.clicked.connect(self._on_toggle_trust)
        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setStyleSheet(
            f"QPushButton {{ color: #ff4d4d; border-color: #ff4d4d; }}"
            f"QPushButton:hover {{ background-color: rgba(255,77,77,0.15); }}"
        )
        self.btn_delete.clicked.connect(self._on_delete)
        actions.addWidget(self.btn_trust)
        actions.addWidget(self.btn_delete)
        actions.addStretch()
        detail_layout.addLayout(actions)

        # MAC change history (dedicated dual-MAC feed)
        mac_history_label = QLabel("MAC CHANGE HISTORY")
        mac_history_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        detail_layout.addWidget(mac_history_label)
        self.mac_history_text = QPlainTextEdit()
        self.mac_history_text.setReadOnly(True)
        self.mac_history_text.setMaximumHeight(110)
        self.mac_history_text.setPlaceholderText(
            "MAC address changes over time appear here."
        )
        detail_layout.addWidget(self.mac_history_text)

        # General change history
        history_label = QLabel("CHANGE HISTORY")
        history_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        detail_layout.addWidget(history_label)
        self.history_text = QPlainTextEdit()
        self.history_text.setReadOnly(True)
        self.history_text.setMaximumHeight(110)
        detail_layout.addWidget(self.history_text)

        detail_layout.addStretch()
        splitter.addWidget(detail_frame)
        splitter.setSizes([700, 460])

        layout.addWidget(splitter)

        self.device_table.device_selected.connect(self._on_device_selected)

    # ------------------------------------------------------------------ public
    def set_devices(self, devices: List[Device]) -> None:
        self._all_devices = list(devices)
        self.device_table.set_devices(devices)

    def add_device(self, device: Device) -> None:
        self._all_devices.append(device)
        self.device_table.add_device(device)

    def set_device_history(self, history: List[DeviceHistory]) -> None:
        if not history:
            self.history_text.setPlainText("No change history recorded.")
            return
        lines = []
        for h in history:
            lines.append(f"[{h.timestamp}] {h.field_name}: {h.old_value} -> {h.new_value}")
        self.history_text.setPlainText("\n".join(lines))

    def set_mac_history(self, history: List[MacChangeRecord]) -> None:
        if not history:
            self.mac_history_text.setPlainText(
                "No MAC address changes recorded for this device."
            )
            return
        lines = []
        for change in history:
            if change.new_current_mac:
                lines.append(
                    f"[{change.timestamp}] Current MAC: "
                    f"{change.old_current_mac or 'Not Available'} -> {change.new_current_mac} "
                    f"(via {change.detected_via})"
                )
            elif change.new_permanent_mac:
                lines.append(
                    f"[{change.timestamp}] Permanent MAC: "
                    f"{change.old_permanent_mac or 'Not Available'} -> {change.new_permanent_mac} "
                    f"({'verified' if change.verified_change else 'unverified source'})"
                )
            if change.note:
                lines.append(f"    {change.note}")
        self.mac_history_text.setPlainText("\n".join(lines))

    # ------------------------------------------------------------------ slots
    def _on_search(self, text: str) -> None:
        text = text.lower().strip()
        if not text:
            self.device_table.set_devices(self._all_devices)
            return
        filtered = [
            d for d in self._all_devices
            if text in (
                d.ip + d.mac + d.current_mac + d.permanent_mac +
                d.hostname + d.vendor + d.device_type + d.os_guess + d.label
            ).lower()
        ]
        self.device_table.set_devices(filtered)

    def _on_device_selected(self, device_id: int) -> None:
        device = self.device_table.get_selected_device()
        if device is None:
            return
        self._current_device = device
        self.lbl_hostname.setText(device.hostname or device.label or "—")
        self.lbl_ip.setText(device.ip)
        self.lbl_mac.setText(device.current_mac_display)
        self.lbl_mac.setStyleSheet(
            f"color: {COLOR_ACCENT if device.mac_observed else COLOR_TEXT_DIM};"
        )
        self.lbl_permanent_mac.setText(device.permanent_mac_display)
        self.lbl_permanent_mac.setStyleSheet(
            f"color: {_verification_color(device.verification_display)};"
        )
        self.lbl_comparison.setText(_comparison_text(device))
        self.lbl_comparison.setStyleSheet(f"color: {_status_color(device)};")
        self.lbl_mac_type.setText(device.mac_type)
        self.lbl_mac_type.setStyleSheet(f"color: {_mac_type_color(device.mac_type)};")
        self.lbl_verification.setText(device.verification_display.upper())
        self.lbl_verification.setStyleSheet(
            f"color: {_verification_color(device.verification_display)};"
        )
        self.lbl_vendor.setText(device.vendor or "—")
        source = device.detection_method or "—"
        if device.network_interface:
            source += f" · {device.network_interface}"
        if device.permanent_mac_source:
            source += f" · permanent via {device.permanent_mac_source}"
        self.lbl_source.setText(source)
        self.lbl_type.setText(device.device_type)
        self.lbl_os.setText(device.os_guess)
        self.lbl_status.setText("ONLINE" if device.is_online else "OFFLINE")
        self.lbl_trust.setText("TRUSTED" if device.is_trusted else "UNKNOWN")
        self.lbl_first_seen.setText(device.first_seen)
        self.lbl_last_seen.setText(device.last_seen)
        self.label_input.setText(device.label or "")
        self.notes_input.setPlainText(device.notes or "")
        self.btn_trust.setText("Untrust" if device.is_trusted else "Mark Trusted")

    def _on_toggle_trust(self) -> None:
        if self._current_device and self._current_device.id:
            new_state = not self._current_device.is_trusted
            self.device_trust_toggled.emit(self._current_device.id, new_state)
            self._current_device.is_trusted = new_state
            self.btn_trust.setText("Untrust" if new_state else "Mark Trusted")
            self.lbl_trust.setText("TRUSTED" if new_state else "UNKNOWN")

    def _on_save_label(self) -> None:
        if self._current_device and self._current_device.id:
            label = self.label_input.text().strip()
            self.device_label_changed.emit(self._current_device.id, label)
            self._current_device.label = label

    def _on_delete(self) -> None:
        if not self._current_device or not self._current_device.id:
            return
        reply = QMessageBox.question(
            self, "Confirm Delete",
            f"Delete device {self._current_device.hostname or self._current_device.ip}?\n"
            "This will remove the device and all its history from the database.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.device_deleted.emit(self._current_device.id)
