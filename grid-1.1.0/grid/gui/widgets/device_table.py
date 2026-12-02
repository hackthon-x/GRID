"""Device inventory table widget."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem,
)

from grid.database.models import Device
from grid.gui.theme import COLOR_ACCENT, COLOR_CRIT, COLOR_INFO, COLOR_TEXT_DIM, COLOR_WARN

# Column indexes for the dual-MAC table layout
COL_HOSTNAME = 0
COL_IP = 1
COL_CURRENT_MAC = 2
COL_ORIGINAL_MAC = 3
COL_MAC_TYPE = 4
COL_VERIFICATION = 5
COL_VENDOR = 6
COL_TYPE = 7
COL_OS = 8
COL_STATUS = 9
COL_TRUST = 10
COL_LAST_SEEN = 11

#: Colors per MAC type value
_MAC_TYPE_COLORS = {
    "Permanent": COLOR_ACCENT,
    "Randomized (suspected)": COLOR_CRIT,
    "Locally Administered": COLOR_WARN,
    "Unverified": COLOR_INFO,
    "Unknown": COLOR_TEXT_DIM,
}

#: Colors per verification value
_VERIFICATION_COLORS = {
    "Verified": COLOR_ACCENT,
    "Unverified": COLOR_WARN,
    "Unavailable": COLOR_TEXT_DIM,
}


class DeviceTable(QTableWidget):
    """Sortable device inventory table with dual MAC address columns."""

    device_selected = Signal(int)  # device id
    device_double_clicked = Signal(int)

    COLUMNS = [
        ("Device Name", 130),
        ("IP", 90),
        ("Current MAC", 135),
        ("Original MAC", 135),
        ("MAC Type", 135),
        ("Verification", 85),
        ("Vendor", 110),
        ("Type", 90),
        ("OS", 130),
        ("Status", 60),
        ("Trust", 60),
        ("Last Seen", 120),
    ]

    def __init__(self, parent=None):
        super().__init__(0, len(self.COLUMNS), parent)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.setShowGrid(False)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        # Headers
        for col, (title, width) in enumerate(self.COLUMNS):
            item = QTableWidgetItem(title.upper())
            self.setHorizontalHeaderItem(col, item)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for col, (_, width) in enumerate(self.COLUMNS):
            header.resizeSection(col, width)
        # Last column stretches
        header.setStretchLastSection(True)

        self.itemSelectionChanged.connect(self._on_selection)
        self.doubleClicked.connect(self._on_double_click)

        self._devices_by_row: List[Device] = []

    # ------------------------------------------------------------------ public
    def set_devices(self, devices: List[Device]) -> None:
        self.setRowCount(0)
        self._devices_by_row = []
        for device in devices:
            self._add_device_row(device)

    def add_device(self, device: Device) -> None:
        """Insert or update a single device row."""
        # Find existing row by identity key
        for row, existing in enumerate(self._devices_by_row):
            if existing.mac == device.mac:
                self._update_row(row, device)
                return
        self._add_device_row(device)

    def clear_devices(self) -> None:
        self.setRowCount(0)
        self._devices_by_row = []

    def get_selected_device(self) -> Device | None:
        rows = self.selectionModel().selectedRows()
        if not rows:
            return None
        row = rows[0].row()
        if 0 <= row < len(self._devices_by_row):
            return self._devices_by_row[row]
        return None

    # ------------------------------------------------------------------ helpers
    def _add_device_row(self, device: Device) -> None:
        row = self.rowCount()
        self.insertRow(row)
        self._devices_by_row.append(device)
        self._update_row(row, device)

    def _update_row(self, row: int, device: Device) -> None:
        self._devices_by_row[row] = device

        verification = device.verification_display
        cells = [
            device.display_name,
            device.ip,
            device.current_mac_display,
            device.permanent_mac_display,
            device.mac_type,
            verification,
            device.vendor or "—",
            device.device_type,
            device.os_guess,
            "ONLINE" if device.is_online else "OFFLINE",
            "TRUSTED" if device.is_trusted else "UNKNOWN",
            device.last_seen,
        ]
        for col, text in enumerate(cells):
            item = QTableWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, device.id)
            if col == COL_CURRENT_MAC:
                if not device.mac_observed:
                    item.setForeground(QColor(COLOR_TEXT_DIM))
            elif col == COL_ORIGINAL_MAC:
                item.setForeground(QColor(
                    _VERIFICATION_COLORS.get(verification, COLOR_TEXT_DIM)
                ))
            elif col == COL_MAC_TYPE:
                item.setForeground(QColor(
                    _MAC_TYPE_COLORS.get(device.mac_type, COLOR_TEXT_DIM)
                ))
            elif col == COL_VERIFICATION:
                item.setForeground(QColor(
                    _VERIFICATION_COLORS.get(verification, COLOR_TEXT_DIM)
                ))
            elif col == COL_STATUS:
                color = COLOR_ACCENT if device.is_online else COLOR_TEXT_DIM
                item.setForeground(QColor(color))
            elif col == COL_TRUST:
                color = COLOR_ACCENT if device.is_trusted else COLOR_WARN
                item.setForeground(QColor(color))
            self.setItem(row, col, item)

    def _on_selection(self) -> None:
        rows = self.selectionModel().selectedRows()
        if rows:
            row = rows[0].row()
            if 0 <= row < len(self._devices_by_row):
                self.device_selected.emit(self._devices_by_row[row].id or -1)

    def _on_double_click(self, index) -> None:
        row = index.row()
        if 0 <= row < len(self._devices_by_row):
            self.device_double_clicked.emit(self._devices_by_row[row].id or -1)
