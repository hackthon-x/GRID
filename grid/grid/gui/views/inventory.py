"""Device inventory view - full searchable device table with detail panel."""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSplitter,
    QVBoxLayout, QWidget, QFormLayout, QPlainTextEdit, QMessageBox,
)

from grid.database.models import Device, DeviceHistory, NetworkEvent
from grid.gui.theme import COLOR_ACCENT, COLOR_TEXT_DIM
from grid.gui.widgets import DeviceTable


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
        self.lbl_mac = QLabel("—")
        self.lbl_vendor = QLabel("—")
        self.lbl_type = QLabel("—")
        self.lbl_os = QLabel("—")
        self.lbl_status = QLabel("—")
        self.lbl_trust = QLabel("—")
        self.lbl_first_seen = QLabel("—")
        self.lbl_last_seen = QLabel("—")

        for label_text, widget in [
            ("Hostname", self.lbl_hostname),
            ("IP Address", self.lbl_ip),
            ("MAC Address", self.lbl_mac),
            ("Vendor", self.lbl_vendor),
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
        self.notes_input.setMaximumHeight(80)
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

        # History placeholder
        history_label = QLabel("CHANGE HISTORY")
        history_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        detail_layout.addWidget(history_label)
        self.history_text = QPlainTextEdit()
        self.history_text.setReadOnly(True)
        self.history_text.setMaximumHeight(140)
        detail_layout.addWidget(self.history_text)

        detail_layout.addStretch()
        splitter.addWidget(detail_frame)
        splitter.setSizes([700, 380])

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

    # ------------------------------------------------------------------ slots
    def _on_search(self, text: str) -> None:
        text = text.lower().strip()
        if not text:
            self.device_table.set_devices(self._all_devices)
            return
        filtered = [
            d for d in self._all_devices
            if text in (d.ip + d.mac + d.hostname + d.vendor + d.device_type + d.os_guess).lower()
        ]
        self.device_table.set_devices(filtered)

    def _on_device_selected(self, device_id: int) -> None:
        device = self.device_table.get_selected_device()
        if device is None:
            return
        self._current_device = device
        self.lbl_hostname.setText(device.hostname or "—")
        self.lbl_ip.setText(device.ip)
        self.lbl_mac.setText(device.mac)
        self.lbl_vendor.setText(device.vendor or "—")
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
