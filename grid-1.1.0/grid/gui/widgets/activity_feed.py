"""Activity feed widget - shows recent network events in a styled list."""
from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from grid.database.models import NetworkEvent
from grid.gui.theme import (
    COLOR_ACCENT, COLOR_BG, COLOR_BORDER, COLOR_CRIT, COLOR_INFO,
    COLOR_PANEL, COLOR_TEXT, COLOR_TEXT_DIM, COLOR_WARN,
)


def _format_timestamp(ts: str) -> str:
    """Convert an ISO timestamp into a friendlier 'HH:MM:SS' string."""
    if not ts:
        return ""
    # Try several ISO formats
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f"):
        try:
            from datetime import datetime
            dt = datetime.strptime(ts, fmt)
            return dt.strftime("%H:%M:%S")
        except ValueError:
            continue
    return ts.split("T")[-1].split(".")[0] if "T" in ts else ts


# Map event_type to icon glyph and color
_EVENT_STYLE = {
    "new_device":    ("[+]", COLOR_WARN),
    "ip_change":     ("[~]", COLOR_INFO),
    "online":        ("[↑]", COLOR_ACCENT),
    "offline":       ("[↓]", COLOR_TEXT_DIM),
    "config_change": ("[!]", COLOR_WARN),
}


class _EventRow(QFrame):
    """A single event row inside the activity feed."""

    def __init__(self, event: NetworkEvent, parent=None):
        super().__init__(parent)
        self.setObjectName("ActivityRow")
        self.setStyleSheet(f"""
            QFrame#ActivityRow {{
                background-color: {COLOR_PANEL};
                border: 1px solid {COLOR_BORDER};
                border-radius: 6px;
            }}
            QFrame#ActivityRow:hover {{
                border: 1px solid {COLOR_ACCENT};
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)

        glyph, color = _EVENT_STYLE.get(event.event_type, ("[*]", COLOR_TEXT_DIM))
        formatted_ts = _format_timestamp(event.timestamp)

        header_line = QLabel(
            f'<span style="color:{color}; font-weight:bold;">{glyph} '
            f'{event.event_type.upper().replace("_", " ")}</span>'
            f'&nbsp;&nbsp;&nbsp;'
            f'<span style="color:{COLOR_TEXT_DIM};">{formatted_ts}</span>'
        )
        header_line.setTextFormat(Qt.TextFormat.RichText)
        header_line.setStyleSheet(f"color: {COLOR_TEXT}; font-size: 11px;")
        header_line.setWordWrap(True)

        msg_label = QLabel(event.message)
        msg_label.setStyleSheet(f"color: {COLOR_TEXT}; font-size: 11px;")
        msg_label.setWordWrap(True)

        meta_label = QLabel(
            f'<span style="color:{COLOR_TEXT_DIM};">MAC: {event.mac or "—"} '
            f'IP: {event.ip or "—"}</span>'
        )
        meta_label.setTextFormat(Qt.TextFormat.RichText)
        meta_label.setStyleSheet(f"font-size: 9px; color: {COLOR_TEXT_DIM};")

        layout.addWidget(header_line)
        layout.addWidget(msg_label)
        layout.addWidget(meta_label)


class ActivityFeed(QScrollArea):
    """Scrollable feed of recent network events."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(f"QScrollArea {{ border: none; background-color: {COLOR_BG}; }}")

        self._container = QWidget()
        self._layout = QVBoxLayout(self._container)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self._layout.addStretch()
        self.setWidget(self._container)

        self._max_items = 100

    def set_events(self, events: List[NetworkEvent]) -> None:
        # Clear existing rows (except the stretch)
        while self._layout.count() > 1:
            item = self._layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        for event in reversed(events):
            self._prepend_event(event)

    def add_event(self, event: NetworkEvent) -> None:
        self._prepend_event(event)
        # Trim
        while self._layout.count() - 1 > self._max_items:
            item = self._layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def clear_events(self) -> None:
        while self._layout.count() > 1:
            item = self._layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def _prepend_event(self, event: NetworkEvent) -> None:
        row = _EventRow(event)
        # Insert before the trailing stretch
        self._layout.insertWidget(self._layout.count() - 1, row)
