"""Stat card widget used on the dashboard."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from grid.gui.theme import (
    COLOR_ACCENT, COLOR_INFO, COLOR_WARN, COLOR_CRIT, COLOR_TEXT_DIM,
)


class StatCard(QFrame):
    """A dashboard stat card: label + big number, with optional color variant."""

    VARIANTS = {
        "default": "StatValue",
        "info": "StatValueInfo",
        "warn": "StatValueWarn",
        "crit": "StatValueCrit",
    }

    def __init__(self, label: str, value: str = "0", variant: str = "default", parent=None):
        super().__init__(parent)
        self.setObjectName("StatCard")
        self._variant = variant

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        self._label = QLabel(label.upper())
        self._label.setObjectName("StatLabel")
        self._label.setAlignment(Qt.AlignmentFlag.AlignLeft)

        self._value = QLabel(str(value))
        value_obj = self.VARIANTS.get(variant, "StatValue")
        self._value.setObjectName(value_obj)
        self._value.setAlignment(Qt.AlignmentFlag.AlignLeft)

        layout.addWidget(self._label)
        layout.addWidget(self._value)
        layout.addStretch()

        self.setMinimumHeight(90)

    def set_value(self, value) -> None:
        self._value.setText(str(value))

    def set_label(self, label: str) -> None:
        self._label.setText(label.upper())

    def set_variant(self, variant: str) -> None:
        if variant == self._variant:
            return
        self._variant = variant
        self._value.setObjectName(self.VARIANTS.get(variant, "StatValue"))
        # Force style recalculation
        self._value.style().unpolish(self._value)
        self._value.style().polish(self._value)
