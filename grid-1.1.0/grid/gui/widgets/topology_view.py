"""
Custom interactive network topology visualization.

Renders the gateway at the center-top, with discovered devices arranged in a
circular layout. Each node is color-coded by trust/online state. Hovering
shows a tooltip; clicking emits a signal so the GUI can open the device
detail panel.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen, QRadialGradient,
)
from PySide6.QtWidgets import QWidget

from grid.gui.theme import (
    COLOR_ACCENT, COLOR_BG, COLOR_BORDER, COLOR_CRIT, COLOR_INFO,
    COLOR_PANEL, COLOR_TEXT, COLOR_TEXT_DIM, COLOR_WARN,
)


@dataclass
class TopologyNode:
    """A single node in the topology graph."""

    ip: str
    label: str
    mac: str = ""
    is_gateway: bool = False
    is_online: bool = True
    is_trusted: bool = False
    device_type: str = "Unknown"
    x: float = 0.0
    y: float = 0.0
    radius: float = 22.0


class TopologyView(QWidget):
    """Custom-painted network topology view."""

    device_clicked = Signal(str)  # MAC

    NODE_RADIUS = 22.0
    GATEWAY_RADIUS = 30.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(QSize(500, 360))
        self.setMouseTracking(True)
        self.setSizePolicy(self.sizePolicy().Policy.Expanding, self.sizePolicy().Policy.Expanding)

        self._nodes: List[TopologyNode] = []
        self._hovered: Optional[TopologyNode] = None
        self._animation_step = 0.0

        # Subtle pulse animation: each node's glow oscillates
        from PySide6.QtCore import QTimer
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(60)

    # ------------------------------------------------------------------ public
    def set_nodes(self, nodes: List[TopologyNode]) -> None:
        self._nodes = nodes
        self._layout_nodes()
        self.update()

    def clear(self) -> None:
        self._nodes = []
        self.update()

    # ------------------------------------------------------------------ layout
    def _layout_nodes(self) -> None:
        if not self._nodes:
            return
        w = max(self.width(), 500)
        h = max(self.height(), 360)
        cx = w / 2
        gateway_y = 70

        # Gateway at top center
        gateway_nodes = [n for n in self._nodes if n.is_gateway]
        regular_nodes = [n for n in self._nodes if not n.is_gateway]

        for g in gateway_nodes:
            g.x = cx
            g.y = gateway_y
            g.radius = self.GATEWAY_RADIUS

        # Arrange regular nodes in a circle below the gateway
        n = len(regular_nodes)
        if n == 0:
            return
        radius = min(w, h) * 0.34
        center_x = cx
        center_y = h * 0.58

        for i, node in enumerate(regular_nodes):
            angle = (2 * math.pi * i / n) - math.pi / 2  # start at top
            node.x = center_x + radius * math.cos(angle)
            node.y = center_y + radius * math.sin(angle)
            node.radius = self.NODE_RADIUS

    # ------------------------------------------------------------------ paint
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # Background
        painter.fillRect(self.rect(), QColor(COLOR_BG))

        # Grid pattern
        pen = QPen(QColor(COLOR_BORDER), 1, Qt.PenStyle.DotLine)
        painter.setPen(pen)
        for x in range(0, self.width(), 40):
            painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 40):
            painter.drawLine(0, y, self.width(), y)

        # Re-layout if needed
        self._layout_nodes()

        # Draw connections first (gateway to each node)
        gateway = next((n for n in self._nodes if n.is_gateway), None)
        if gateway:
            for node in self._nodes:
                if node is gateway:
                    continue
                self._draw_link(painter, gateway, node)

        # Draw nodes
        for node in self._nodes:
            self._draw_node(painter, node)

        # First-run hint when empty
        if not self._nodes:
            painter.setPen(QColor(COLOR_TEXT_DIM))
            font = QFont("DejaVu Sans", 10)
            font.setItalic(True)
            painter.setFont(font)
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Run SCAN NETWORK to discover devices",
            )

    def _draw_link(self, painter: QPainter, a: TopologyNode, b: TopologyNode) -> None:
        # Animated dashed line
        pen = QPen(QColor(COLOR_ACCENT), 1, Qt.PenStyle.DashLine)
        pen.setDashOffset(-self._animation_step * 4)
        pen.setColor(QColor(0, 255, 127, 80))
        painter.setPen(pen)
        painter.drawLine(QPointF(a.x, a.y), QPointF(b.x, b.y))

        # Data packet "pulses" along the link
        t = (self._animation_step * 0.5) % 1.0
        px = a.x + (b.x - a.x) * t
        py = a.y + (b.y - a.y) * t
        painter.setBrush(QColor(0, 255, 127, 200))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(px, py), 2.5, 2.5)

    def _draw_node(self, painter: QPainter, node: TopologyNode) -> None:
        # Determine color
        if node.is_gateway:
            base_color = QColor(COLOR_INFO)
        elif not node.is_online:
            base_color = QColor(COLOR_TEXT_DIM)
        elif node.is_trusted:
            base_color = QColor(COLOR_ACCENT)
        else:
            base_color = QColor(COLOR_WARN)

        # Pulse for online nodes
        pulse = 0.0
        if node.is_online:
            pulse = (math.sin(self._animation_step * 0.1 + hash(node.ip) % 100) + 1) * 0.5

        # Glow
        glow_radius = node.radius + 6 + pulse * 4
        gradient = QRadialGradient(QPointF(node.x, node.y), glow_radius)
        glow_color = QColor(base_color)
        glow_color.setAlpha(int(60 + pulse * 60))
        gradient.setColorAt(0, glow_color)
        transparent = QColor(base_color)
        transparent.setAlpha(0)
        gradient.setColorAt(1, transparent)
        painter.setBrush(QBrush(gradient))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(node.x, node.y), glow_radius, glow_radius)

        # Node circle
        painter.setBrush(QColor(COLOR_PANEL))
        pen = QPen(base_color, 2)
        painter.setPen(pen)
        painter.drawEllipse(QPointF(node.x, node.y), node.radius, node.radius)

        # Inner dot
        painter.setBrush(base_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(node.x, node.y), node.radius * 0.35, node.radius * 0.35)

        # Hover ring
        if self._hovered is node:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            pen = QPen(QColor(COLOR_ACCENT), 1, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawEllipse(QPointF(node.x, node.y), node.radius + 5, node.radius + 5)

        # Label below node
        painter.setPen(QColor(COLOR_TEXT))
        font = QFont("DejaVu Sans", 7)
        if node.is_gateway:
            font.setBold(True)
        painter.setFont(font)
        label_text = node.label or node.ip
        if len(label_text) > 16:
            label_text = label_text[:14] + "..."
        painter.drawText(
            QRectF(node.x - 70, node.y + node.radius + 4, 140, 12),
            Qt.AlignmentFlag.AlignCenter, label_text,
        )
        # IP below label
        painter.setPen(QColor(COLOR_TEXT_DIM))
        ip_font = QFont("DejaVu Sans Mono", 6)
        painter.setFont(ip_font)
        painter.drawText(
            QRectF(node.x - 70, node.y + node.radius + 16, 140, 10),
            Qt.AlignmentFlag.AlignCenter, node.ip,
        )

    # ------------------------------------------------------------------ events
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pos = event.position()
        hovered = self._hit_test(pos.x(), pos.y())
        if hovered is not self._hovered:
            self._hovered = hovered
            if hovered:
                tip = (
                    f"<b>{hovered.label or hovered.ip}</b><br>"
                    f"IP: {hovered.ip}<br>"
                    f"MAC: {hovered.mac or '—'}<br>"
                    f"Type: {hovered.device_type}<br>"
                    f"Status: {'Online' if hovered.is_online else 'Offline'}<br>"
                    f"Trust: {'Trusted' if hovered.is_trusted else 'Unknown'}"
                )
                self.setToolTip(tip)
            else:
                self.setToolTip("")
            self.update()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        node = self._hit_test(pos.x(), pos.y())
        if node and node.mac:
            self.device_clicked.emit(node.mac)
        super().mousePressEvent(event)

    def resizeEvent(self, event) -> None:
        self._layout_nodes()
        super().resizeEvent(event)

    def _hit_test(self, x: float, y: float) -> Optional[TopologyNode]:
        for node in self._nodes:
            dx = node.x - x
            dy = node.y - y
            if dx * dx + dy * dy <= (node.radius + 4) ** 2:
                return node
        return None

    def _tick(self) -> None:
        self._animation_step += 1.0
        self.update()
