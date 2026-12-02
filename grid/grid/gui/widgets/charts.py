"""
Custom chart widgets.

Two lightweight charts painted directly with QPainter (no external chart
dependency):
  - DonutChart: a ring chart for trust/online distribution.
  - TrendChart: a small line chart for 24h device-count trend.
"""
from __future__ import annotations

import math
from typing import List, Tuple

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QPainter, QPaintEvent, QPen, QPolygonF,
)
from PySide6.QtWidgets import QWidget

from grid.gui.theme import (
    COLOR_ACCENT, COLOR_BG, COLOR_BORDER, COLOR_CRIT, COLOR_INFO,
    COLOR_PANEL, COLOR_TEXT, COLOR_TEXT_DIM, COLOR_WARN,
)


class DonutChart(QWidget):
    """Ring chart showing distribution slices."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self._title = title
        self._slices: List[Tuple[str, float, QColor]] = []
        self.setMinimumSize(QSize(200, 200))

    def set_slices(self, slices: List[Tuple[str, float, QColor]]) -> None:
        """slices is a list of (label, value, color)."""
        self._slices = slices
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = self.width()
        h = self.height()
        cx = w / 2
        cy = h / 2 + 6
        outer = min(w, h) * 0.42
        inner = outer * 0.62

        # Title
        if self._title:
            painter.setPen(QColor(COLOR_TEXT_DIM))
            font = QFont("DejaVu Sans", 9)
            painter.setFont(font)
            painter.drawText(QRectF(0, 4, w, 14), Qt.AlignmentFlag.AlignCenter, self._title.upper())

        total = sum(v for _, v, _ in self._slices) or 1.0
        start_angle = 90.0  # start at top

        for label, value, color in self._slices:
            span = 360.0 * value / total
            # Qt angles are in 1/16 of a degree, clockwise from 3 o'clock
            rect = QRectF(cx - outer, cy - outer, outer * 2, outer * 2)
            painter.setBrush(QBrush(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPie(rect, int((start_angle) * 16), int(-span * 16))
            start_angle -= span

        # Donut hole
        painter.setBrush(QColor(COLOR_BG))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(cx - inner, cy - inner, inner * 2, inner * 2))

        # Center text
        painter.setPen(QColor(COLOR_ACCENT))
        font = QFont("DejaVu Sans", 16)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(
            QRectF(cx - inner, cy - inner - 4, inner * 2, inner * 2),
            Qt.AlignmentFlag.AlignCenter, str(int(total)),
        )
        painter.setPen(QColor(COLOR_TEXT_DIM))
        font = QFont("DejaVu Sans", 7)
        painter.setFont(font)
        painter.drawText(
            QRectF(cx - inner, cy + 6, inner * 2, 12),
            Qt.AlignmentFlag.AlignCenter, "TOTAL",
        )

        # Legend
        if self._slices:
            legend_x = 12
            legend_y = h - len(self._slices) * 14 - 10
            font = QFont("DejaVu Sans", 8)
            painter.setFont(font)
            for i, (label, value, color) in enumerate(self._slices):
                y = legend_y + i * 14
                painter.setBrush(color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRect(QRectF(legend_x, y, 8, 8))
                painter.setPen(QColor(COLOR_TEXT_DIM))
                painter.drawText(
                    QRectF(legend_x + 12, y - 2, w - legend_x - 12, 12),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    f"{label} ({int(value)})",
                )


class TrendChart(QWidget):
    """Line chart showing a series of values over time."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self._title = title
        self._points: List[float] = []
        self._labels: List[str] = []
        self._max_points = 24
        self.setMinimumSize(QSize(200, 120))

    def set_points(self, points: List[float], labels: List[str] = None) -> None:
        self._points = list(points)
        self._labels = labels or []
        self.update()

    def add_point(self, value: float, label: str = "") -> None:
        self._points.append(value)
        self._labels.append(label)
        if len(self._points) > self._max_points:
            self._points.pop(0)
            self._labels.pop(0)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = self.width()
        h = self.height()
        pad_left, pad_right, pad_top, pad_bottom = 8, 8, 22, 16
        chart_w = w - pad_left - pad_right
        chart_h = h - pad_top - pad_bottom

        # Title
        if self._title:
            painter.setPen(QColor(COLOR_TEXT_DIM))
            font = QFont("DejaVu Sans", 8)
            painter.setFont(font)
            painter.drawText(QRectF(0, 4, w, 14), Qt.AlignmentFlag.AlignCenter, self._title.upper())

        # Background grid
        pen = QPen(QColor(COLOR_BORDER), 1, Qt.PenStyle.DotLine)
        painter.setPen(pen)
        for i in range(0, 5):
            y = pad_top + chart_h * i / 4
            painter.drawLine(pad_left, y, w - pad_right, y)

        if not self._points:
            painter.setPen(QColor(COLOR_TEXT_DIM))
            font = QFont("DejaVu Sans", 9)
            font.setItalic(True)
            painter.setFont(font)
            painter.drawText(
                QRectF(0, pad_top, w, chart_h),
                Qt.AlignmentFlag.AlignCenter, "Awaiting scan data...",
            )
            return

        max_val = max(self._points) if self._points else 1
        max_val = max(max_val, 1)
        n = len(self._points)
        step = chart_w / max(n - 1, 1)

        # Area fill under line
        polygon = QPolygonF()
        polygon.append(QPointF(pad_left, pad_top + chart_h))
        for i, v in enumerate(self._points):
            x = pad_left + i * step
            y = pad_top + chart_h - (v / max_val) * chart_h
            polygon.append(QPointF(x, y))
        polygon.append(QPointF(pad_left + (n - 1) * step, pad_top + chart_h))

        from PySide6.QtGui import QLinearGradient
        gradient = QLinearGradient(0, pad_top, 0, pad_top + chart_h)
        gradient.setColorAt(0, QColor(0, 255, 127, 80))
        gradient.setColorAt(1, QColor(0, 255, 127, 0))
        painter.setBrush(QBrush(gradient))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(polygon)

        # Line
        pen = QPen(QColor(COLOR_ACCENT), 2)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        line_poly = QPolygonF()
        for i, v in enumerate(self._points):
            x = pad_left + i * step
            y = pad_top + chart_h - (v / max_val) * chart_h
            line_poly.append(QPointF(x, y))
        painter.drawPolyline(line_poly)

        # Points
        painter.setBrush(QColor(COLOR_ACCENT))
        painter.setPen(Qt.PenStyle.NoPen)
        for i, v in enumerate(self._points):
            x = pad_left + i * step
            y = pad_top + chart_h - (v / max_val) * chart_h
            painter.drawEllipse(QPointF(x, y), 2.5, 2.5)

        # Latest value label
        if self._points:
            latest = self._points[-1]
            painter.setPen(QColor(COLOR_ACCENT))
            font = QFont("DejaVu Sans", 10)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(
                QRectF(w - 60, pad_top - 2, 50, 14),
                Qt.AlignmentFlag.AlignRight, str(int(latest)),
            )
