"""Glow button widget with neon effect."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QPushButton

from grid.gui.theme import COLOR_ACCENT


class GlowButton(QPushButton):
    """QPushButton that glows on hover."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._glow_color = QColor(COLOR_ACCENT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_glow_color(self, color: QColor) -> None:
        self._glow_color = color

    def event(self, event: QEvent) -> bool:
        # Trigger repaint on hover enter/leave for any custom paint
        if event.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            self.update()
        return super().event(event)
