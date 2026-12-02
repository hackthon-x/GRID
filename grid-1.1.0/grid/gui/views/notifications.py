"""Notifications view - full event log with filtering and acknowledgment."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QMessageBox,
)

from grid.database.models import NetworkEvent
from grid.gui.theme import COLOR_ACCENT, COLOR_CRIT, COLOR_INFO, COLOR_TEXT_DIM, COLOR_WARN


class NotificationsView(QWidget):
    """Network event log with filtering."""

    acknowledge_requested = Signal(int)  # event_id
    acknowledge_all_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._all_events: List[NetworkEvent] = []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Header
        header = QHBoxLayout()
        title = QLabel("NETWORK NOTIFICATIONS")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch()

        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All Events", "Unacknowledged", "New Devices",
                                    "IP Changes", "Offline", "Config Changes"])
        self.filter_combo.currentIndexChanged.connect(self._on_filter_changed)
        header.addWidget(self.filter_combo)

        self.btn_ack_all = QPushButton("Acknowledge All")
        self.btn_ack_all.clicked.connect(self.acknowledge_all_requested.emit)
        header.addWidget(self.btn_ack_all)

        layout.addLayout(header)

        # Events table
        self.table = QTableWidget(0, 6)
        self.table.setSelectionBehavior(self.table.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(self.table.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        headers = ["TIMESTAMP", "TYPE", "SEVERITY", "MESSAGE", "MAC", "IP"]
        for col, h in enumerate(headers):
            self.table.setHorizontalHeaderItem(col, QTableWidgetItem(h))
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 2, 4, 5):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)

        layout.addWidget(self.table)

        # Acknowledge button
        actions = QHBoxLayout()
        self.btn_ack = QPushButton("Acknowledge Selected")
        self.btn_ack.clicked.connect(self._on_ack_selected)
        actions.addStretch()
        actions.addWidget(self.btn_ack)
        layout.addLayout(actions)

    def set_events(self, events: List[NetworkEvent]) -> None:
        self._all_events = list(events)
        self._apply_filter()

    def add_event(self, event: NetworkEvent) -> None:
        self._all_events.insert(0, event)
        self._apply_filter()

    def _on_filter_changed(self) -> None:
        self._apply_filter()

    def _apply_filter(self) -> None:
        filter_text = self.filter_combo.currentText()
        filtered: List[NetworkEvent] = []
        for e in self._all_events:
            if filter_text == "All Events":
                filtered.append(e)
            elif filter_text == "Unacknowledged" and not e.acknowledged:
                filtered.append(e)
            elif filter_text == "New Devices" and e.event_type == "new_device":
                filtered.append(e)
            elif filter_text == "IP Changes" and e.event_type == "ip_change":
                filtered.append(e)
            elif filter_text == "Offline" and e.event_type == "offline":
                filtered.append(e)
            elif filter_text == "Config Changes" and e.event_type == "config_change":
                filtered.append(e)

        self.table.setRowCount(0)
        for e in filtered:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(e.timestamp))
            self.table.setItem(row, 1, QTableWidgetItem(e.event_type))
            sev_item = QTableWidgetItem(e.severity)
            sev_color = {
                "info": COLOR_INFO, "warning": COLOR_WARN, "critical": COLOR_CRIT,
            }.get(e.severity, COLOR_TEXT_DIM)
            sev_item.setForeground(QColor(sev_color))
            self.table.setItem(row, 2, sev_item)
            msg_item = QTableWidgetItem(e.message)
            if e.acknowledged:
                msg_item.setForeground(QColor(COLOR_TEXT_DIM))
            self.table.setItem(row, 3, msg_item)
            self.table.setItem(row, 4, QTableWidgetItem(e.mac or "—"))
            self.table.setItem(row, 5, QTableWidgetItem(e.ip or "—"))

    def _on_ack_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        # Get event id from row index in original list
        row = rows[0].row()
        # Filter applied - find which event corresponds to this row
        # Easiest: re-apply and match by message + timestamp
        filtered = self._get_filtered()
        if 0 <= row < len(filtered):
            event = filtered[row]
            if event.id:
                self.acknowledge_requested.emit(event.id)

    def _get_filtered(self) -> List[NetworkEvent]:
        filter_text = self.filter_combo.currentText()
        filtered: List[NetworkEvent] = []
        for e in self._all_events:
            if filter_text == "All Events":
                filtered.append(e)
            elif filter_text == "Unacknowledged" and not e.acknowledged:
                filtered.append(e)
            elif filter_text == "New Devices" and e.event_type == "new_device":
                filtered.append(e)
            elif filter_text == "IP Changes" and e.event_type == "ip_change":
                filtered.append(e)
            elif filter_text == "Offline" and e.event_type == "offline":
                filtered.append(e)
            elif filter_text == "Config Changes" and e.event_type == "config_change":
                filtered.append(e)
        return filtered
