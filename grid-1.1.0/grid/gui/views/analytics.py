"""Analytics view - charts, distributions, and historical summaries."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from grid.database.models import Device
from grid.gui.theme import COLOR_ACCENT, COLOR_INFO, COLOR_TEXT_DIM, COLOR_WARN
from grid.gui.widgets import DonutChart, TrendChart


class AnalyticsView(QWidget):
    """Analytics dashboard with multiple charts."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(16)

        title = QLabel("NETWORK ANALYTICS")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        # Row 1: two donut charts
        row1 = QHBoxLayout()
        row1.setSpacing(12)

        self.status_chart = DonutChart("Online / Offline")
        self.trust_chart = DonutChart("Trusted / Unknown")
        row1.addWidget(self.status_chart)
        row1.addWidget(self.trust_chart)
        layout.addLayout(row1)

        # Row 2: type distribution + OS distribution
        row2 = QHBoxLayout()
        row2.setSpacing(12)
        self.type_chart = DonutChart("Device Types")
        self.os_chart = DonutChart("Operating Systems")
        row2.addWidget(self.type_chart)
        row2.addWidget(self.os_chart)
        layout.addLayout(row2)

        # Row 3: trends
        row3 = QHBoxLayout()
        row3.setSpacing(12)
        self.trend_online = TrendChart("Online Devices (24h)")
        self.trend_total = TrendChart("Total Devices (24h)")
        row3.addWidget(self.trend_online)
        row3.addWidget(self.trend_total)
        layout.addLayout(row3)

        # Row 4: vendor distribution
        self.vendor_chart = DonutChart("Top Vendors")
        layout.addWidget(self.vendor_chart)

        layout.addStretch()
        scroll.setWidget(container)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

    # ------------------------------------------------------------------ public
    def update_analytics(self, devices: List[Device], trend_online: List[float] = None,
                          trend_total: List[float] = None) -> None:
        # Online / offline
        online = sum(1 for d in devices if d.is_online)
        offline = len(devices) - online
        self.status_chart.set_slices([
            ("Online", online, QColor("#00ff7f")),
            ("Offline", offline, QColor("#6b7a72")),
        ])

        # Trusted / unknown
        trusted = sum(1 for d in devices if d.is_trusted)
        unknown = len(devices) - trusted
        self.trust_chart.set_slices([
            ("Trusted", trusted, QColor("#00ff7f")),
            ("Unknown", unknown, QColor("#ffb000")),
        ])

        # Device types
        types: dict = {}
        for d in devices:
            types[d.device_type] = types.get(d.device_type, 0) + 1
        palette = [
            QColor("#00ff7f"), QColor("#00d4ff"), QColor("#ffb000"),
            QColor("#ff4d4d"), QColor("#a06bff"), QColor("#6b7a72"),
            QColor("#1aff8c"), QColor("#ff8c1a"),
        ]
        type_slices = []
        for i, (k, v) in enumerate(sorted(types.items(), key=lambda x: -x[1])):
            type_slices.append((k, v, palette[i % len(palette)]))
        self.type_chart.set_slices(type_slices)

        # OSes
        oses: dict = {}
        for d in devices:
            oses[d.os_guess] = oses.get(d.os_guess, 0) + 1
        os_slices = []
        for i, (k, v) in enumerate(sorted(oses.items(), key=lambda x: -x[1])):
            os_slices.append((k, v, palette[i % len(palette)]))
        self.os_chart.set_slices(os_slices)

        # Vendors (top 6)
        vendors: dict = {}
        for d in devices:
            if not d.vendor or d.vendor == "Unknown":
                continue
            vendors[d.vendor] = vendors.get(d.vendor, 0) + 1
        vendor_slices = []
        for i, (k, v) in enumerate(sorted(vendors.items(), key=lambda x: -x[1])[:6]):
            vendor_slices.append((k[:20], v, palette[i % len(palette)]))
        self.vendor_chart.set_slices(vendor_slices)

        # Trends
        if trend_online:
            self.trend_online.set_points(trend_online)
        if trend_total:
            self.trend_total.set_points(trend_total)
