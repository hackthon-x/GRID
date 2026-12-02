"""Dedicated topology view - larger network map."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from grid.database.models import Device
from grid.gui.theme import COLOR_ACCENT, COLOR_TEXT_DIM
from grid.gui.widgets import TopologyView as TopologyWidget, TopologyNode


class TopologyView(QWidget):
    """Full-page topology view."""

    device_selected = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("NETWORK TOPOLOGY MAP")
        title.setObjectName("SectionTitle")
        header.addWidget(title)
        header.addStretch()
        legend = QLabel(
            '<span style="color:#00d4ff;">&#9679;</span> Gateway &nbsp;'
            '<span style="color:#00ff7f;">&#9679;</span> Trusted &nbsp;'
            '<span style="color:#ffb000;">&#9679;</span> Unknown &nbsp;'
            '<span style="color:#6b7a72;">&#9679;</span> Offline'
        )
        legend.setTextFormat(Qt.TextFormat.RichText)
        legend.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px;")
        header.addWidget(legend)
        layout.addLayout(header)

        self.topology = TopologyWidget()
        layout.addWidget(self.topology, stretch=1)

        self.topology.device_clicked.connect(self.device_selected)

    def update_topology(self, devices: List[Device], gateway_ip: str = "") -> None:
        nodes: List[TopologyNode] = []
        for d in devices:
            nodes.append(TopologyNode(
                ip=d.ip,
                label=d.hostname or d.label or d.device_type,
                mac=d.current_mac_display,  # honest display, never a placeholder key
                is_gateway=(d.ip == gateway_ip),
                is_online=d.is_online,
                is_trusted=d.is_trusted,
                device_type=d.device_type,
            ))
        self.topology.set_nodes(nodes)
