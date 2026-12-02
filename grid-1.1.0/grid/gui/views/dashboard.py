"""
Dashboard view - the main SOC-style landing page.

Layout (top to bottom):
  - Stat cards row (Total / Online / New / Trusted / Unknown)
  - Topology view (left) + analytics (right)
  - Device table (left) + activity feed (right)
"""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QSplitter, QVBoxLayout, QWidget,
)

from grid.database.models import Device, NetworkEvent
from grid.gui.theme import COLOR_ACCENT, COLOR_INFO, COLOR_WARN
from grid.gui.widgets import (
    ActivityFeed, DeviceTable, DonutChart, StatCard, TopologyView, TopologyNode, TrendChart,
)


class DashboardView(QWidget):
    """The main GRID dashboard."""

    device_selected = Signal(int)
    refresh_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        # ---- Stat cards row ----
        cards_row = QHBoxLayout()
        cards_row.setSpacing(10)
        self.card_total = StatCard("Total Devices", "0", "default")
        self.card_online = StatCard("Online", "0", "info")
        self.card_new = StatCard("New Today", "0", "warn")
        self.card_verified = StatCard("MAC Verified", "0", "default")
        self.card_trusted = StatCard("Trusted", "0", "default")
        self.card_unknown = StatCard("Unknown", "0", "crit")
        for card in (self.card_total, self.card_online, self.card_new,
                     self.card_verified, self.card_trusted, self.card_unknown):
            cards_row.addWidget(card)
        layout.addLayout(cards_row)

        # ---- Topology + analytics row ----
        top_split = QSplitter(Qt.Orientation.Horizontal)
        top_split.setHandleWidth(2)

        # Topology
        topo_frame = QFrame()
        topo_layout = QVBoxLayout(topo_frame)
        topo_layout.setContentsMargins(0, 0, 0, 0)
        topo_layout.setSpacing(6)
        topo_title = QLabel("NETWORK TOPOLOGY")
        topo_title.setObjectName("SectionTitle")
        topo_layout.addWidget(topo_title)
        self.topology = TopologyView()
        topo_layout.addWidget(self.topology)
        top_split.addWidget(topo_frame)

        # Analytics
        analytics_frame = QFrame()
        analytics_layout = QVBoxLayout(analytics_frame)
        analytics_layout.setContentsMargins(0, 0, 0, 0)
        analytics_layout.setSpacing(6)
        analytics_title = QLabel("NETWORK ANALYTICS")
        analytics_title.setObjectName("SectionTitle")
        analytics_layout.addWidget(analytics_title)

        self.donut = DonutChart("Device Status")
        self.donut.setMinimumHeight(180)
        analytics_layout.addWidget(self.donut)

        self.trend = TrendChart("24-Hour Trend")
        self.trend.setMinimumHeight(120)
        analytics_layout.addWidget(self.trend)

        analytics_layout.addStretch()
        top_split.addWidget(analytics_frame)
        top_split.setSizes([int(self.width() * 0.62), int(self.width() * 0.38)])
        top_split.setStretchFactor(0, 3)
        top_split.setStretchFactor(1, 2)
        layout.addWidget(top_split, stretch=2)

        # ---- Device table + activity feed row ----
        bottom_split = QSplitter(Qt.Orientation.Horizontal)
        bottom_split.setHandleWidth(2)

        table_frame = QFrame()
        table_layout = QVBoxLayout(table_frame)
        table_layout.setContentsMargins(0, 0, 0, 0)
        table_layout.setSpacing(6)
        table_title = QLabel("DEVICE INVENTORY")
        table_title.setObjectName("SectionTitle")
        table_layout.addWidget(table_title)
        self.device_table = DeviceTable()
        table_layout.addWidget(self.device_table)
        bottom_split.addWidget(table_frame)

        feed_frame = QFrame()
        feed_layout = QVBoxLayout(feed_frame)
        feed_layout.setContentsMargins(0, 0, 0, 0)
        feed_layout.setSpacing(6)
        feed_title = QLabel("RECENT ACTIVITY")
        feed_title.setObjectName("SectionTitle")
        feed_layout.addWidget(feed_title)
        self.activity_feed = ActivityFeed()
        feed_layout.addWidget(self.activity_feed)
        bottom_split.addWidget(feed_frame)

        bottom_split.setSizes([int(self.width() * 0.6), int(self.width() * 0.4)])
        bottom_split.setStretchFactor(0, 3)
        bottom_split.setStretchFactor(1, 2)
        layout.addWidget(bottom_split, stretch=1)

        # Forward signals
        self.device_table.device_selected.connect(self.device_selected)
        self.topology.device_clicked.connect(self._on_topology_click)

    # ------------------------------------------------------------------ public
    def update_stats(self, counts: dict) -> None:
        self.card_total.set_value(counts.get("total", 0))
        self.card_online.set_value(counts.get("online", 0))
        self.card_trusted.set_value(counts.get("trusted", 0))
        self.card_unknown.set_value(counts.get("unknown", 0))
        # "New today" is computed by the controller and passed in
        self.card_new.set_value(counts.get("new_today", 0))
        # Devices with a verified permanent MAC address
        self.card_verified.set_value(counts.get("mac_verified", 0))

    def update_topology(self, devices: List[Device], gateway_ip: str = "") -> None:
        nodes: List[TopologyNode] = []
        for d in devices:
            nodes.append(TopologyNode(
                ip=d.ip,
                label=d.hostname or d.label or d.device_type,
                mac=d.current_mac_display,
                is_gateway=(d.ip == gateway_ip),
                is_online=d.is_online,
                is_trusted=d.is_trusted,
                device_type=d.device_type,
            ))
        self.topology.set_nodes(nodes)

    def update_charts(self, counts: dict, trend_points: List[float]) -> None:
        from PySide6.QtGui import QColor
        slices = [
            ("Online", counts.get("online", 0), QColor("#00ff7f")),
            ("Offline", counts.get("offline", 0), QColor("#6b7a72")),
        ]
        self.donut.set_slices(slices)
        self.trend.set_points(trend_points)

    def update_devices(self, devices: List[Device]) -> None:
        self.device_table.set_devices(devices)

    def add_device(self, device: Device) -> None:
        self.device_table.add_device(device)

    def update_events(self, events: List[NetworkEvent]) -> None:
        self.activity_feed.set_events(events)

    def add_event(self, event: NetworkEvent) -> None:
        self.activity_feed.add_event(event)

    def _on_topology_click(self, mac: str) -> None:
        # Resolve mac to device id via the table
        for row in range(self.device_table.rowCount()):
            item = self.device_table.item(row, 2)  # MAC column
            if item and item.text() == mac:
                self.device_table.selectRow(row)
                return
