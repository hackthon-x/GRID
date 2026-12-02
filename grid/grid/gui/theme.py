"""
GRID cyberpunk dark theme.

A sophisticated dark stylesheet with neon-green accents matching the SOC
dashboard aesthetic. Applied once at application startup via apply_theme().
"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# Brand palette
COLOR_BG = "#0a0e0a"
COLOR_BG_ALT = "#0f1a14"
COLOR_PANEL = "#0f1a14"
COLOR_PANEL_HOVER = "#14271c"
COLOR_BORDER = "#1c2a22"
COLOR_BORDER_STRONG = "#2a4a36"
COLOR_TEXT = "#c8d4cc"
COLOR_TEXT_DIM = "#6b7a72"
COLOR_ACCENT = "#00ff7f"
COLOR_ACCENT_DIM = "#1a6e3a"
COLOR_WARN = "#ffb000"
COLOR_CRIT = "#ff4d4d"
COLOR_INFO = "#00d4ff"

# Font families
FONT_FAMILY = "DejaVu Sans"
FONT_FAMILY_MONO = "DejaVu Sans Mono"


GRID_QSS = f"""
* {{
    font-family: '{FONT_FAMILY}', 'Segoe UI', sans-serif;
    color: {COLOR_TEXT};
    outline: none;
}}

QWidget {{
    background-color: {COLOR_BG};
    color: {COLOR_TEXT};
}}

QMainWindow, QDialog {{
    background-color: {COLOR_BG};
}}

/* ---- Sidebar ---- */
QFrame#Sidebar {{
    background-color: {COLOR_BG_ALT};
    border-right: 1px solid {COLOR_BORDER};
}}

QFrame#SidebarHeader {{
    background-color: {COLOR_BG_ALT};
    border-bottom: 1px solid {COLOR_BORDER};
}}

QLabel#BrandTitle {{
    color: {COLOR_ACCENT};
    font-size: 22px;
    font-weight: bold;
    letter-spacing: 6px;
    padding: 4px 0;
}}

QLabel#BrandSubtitle {{
    color: {COLOR_TEXT_DIM};
    font-size: 9px;
    letter-spacing: 2px;
}}

QPushButton#NavButton {{
    background-color: transparent;
    color: {COLOR_TEXT_DIM};
    border: none;
    border-left: 3px solid transparent;
    text-align: left;
    padding: 12px 18px;
    font-size: 12px;
    letter-spacing: 1px;
}}

QPushButton#NavButton:hover {{
    color: {COLOR_TEXT};
    background-color: {COLOR_PANEL_HOVER};
}}

QPushButton#NavButton:checked {{
    color: {COLOR_ACCENT};
    background-color: {COLOR_PANEL_HOVER};
    border-left: 3px solid {COLOR_ACCENT};
}}

QLabel#StatusText {{
    color: {COLOR_TEXT_DIM};
    font-size: 10px;
    padding: 8px 18px;
}}

QLabel#StatusLive {{
    color: {COLOR_ACCENT};
    font-size: 10px;
    padding: 8px 18px;
}}

/* ---- Top bar ---- */
QFrame#TopBar {{
    background-color: {COLOR_BG_ALT};
    border-bottom: 1px solid {COLOR_BORDER};
}}

QLabel#TopBarTitle {{
    color: {COLOR_TEXT};
    font-size: 14px;
    font-weight: bold;
    letter-spacing: 1px;
}}

QLabel#TopBarMeta {{
    color: {COLOR_TEXT_DIM};
    font-size: 11px;
}}

QLabel#NetworkStatus {{
    color: {COLOR_ACCENT};
    font-size: 11px;
    padding: 4px 12px;
    border: 1px solid {COLOR_ACCENT_DIM};
    border-radius: 4px;
}}

QPushButton#ScanButton {{
    background-color: {COLOR_ACCENT};
    color: {COLOR_BG};
    border: none;
    padding: 8px 18px;
    border-radius: 4px;
    font-weight: bold;
    font-size: 11px;
    letter-spacing: 1px;
}}

QPushButton#ScanButton:hover {{
    background-color: #1aff8c;
}}

QPushButton#ScanButton:disabled {{
    background-color: {COLOR_ACCENT_DIM};
    color: {COLOR_TEXT_DIM};
}}

QPushButton#ScanButton:pressed {{
    background-color: #00cc66;
}}

/* ---- Stat cards ---- */
QFrame#StatCard {{
    background-color: {COLOR_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
}}

QFrame#StatCard:hover {{
    border: 1px solid {COLOR_ACCENT_DIM};
}}

QLabel#StatLabel {{
    color: {COLOR_TEXT_DIM};
    font-size: 10px;
    letter-spacing: 1px;
    text-transform: uppercase;
}}

QLabel#StatValue {{
    color: {COLOR_ACCENT};
    font-size: 32px;
    font-weight: bold;
}}

QLabel#StatValueWarn {{ color: {COLOR_WARN}; font-size: 32px; font-weight: bold; }}
QLabel#StatValueCrit {{ color: {COLOR_CRIT}; font-size: 32px; font-weight: bold; }}
QLabel#StatValueInfo {{ color: {COLOR_INFO}; font-size: 32px; font-weight: bold; }}

/* ---- Section labels ---- */
QLabel#SectionTitle {{
    color: {COLOR_ACCENT};
    font-size: 13px;
    font-weight: bold;
    letter-spacing: 2px;
    padding: 4px 0;
}}

/* ---- Tables ---- */
QTableView, QTableWidget {{
    background-color: {COLOR_PANEL};
    alternate-background-color: {COLOR_BG_ALT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    gridline-color: {COLOR_BORDER};
    selection-background-color: {COLOR_ACCENT_DIM};
    selection-color: {COLOR_TEXT};
}}

QHeaderView::section {{
    background-color: {COLOR_BG_ALT};
    color: {COLOR_ACCENT};
    padding: 8px 10px;
    border: none;
    border-right: 1px solid {COLOR_BORDER};
    border-bottom: 1px solid {COLOR_BORDER};
    font-weight: bold;
    font-size: 11px;
    letter-spacing: 1px;
}}

QTableWidget::item {{
    padding: 6px 10px;
    border-bottom: 1px solid {COLOR_BORDER};
}}

QTableWidget::item:selected {{
    background-color: {COLOR_ACCENT_DIM};
}}

/* ---- Scroll bars ---- */
QScrollBar:vertical {{
    background-color: {COLOR_BG_ALT};
    width: 10px;
    margin: 0;
    border: none;
}}

QScrollBar::handle:vertical {{
    background-color: {COLOR_BORDER_STRONG};
    min-height: 30px;
    border-radius: 5px;
}}

QScrollBar::handle:vertical:hover {{
    background-color: {COLOR_ACCENT_DIM};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

QScrollBar:horizontal {{
    background-color: {COLOR_BG_ALT};
    height: 10px;
    margin: 0;
    border: none;
}}

QScrollBar::handle:horizontal {{
    background-color: {COLOR_BORDER_STRONG};
    min-width: 30px;
    border-radius: 5px;
}}

QScrollBar::handle:horizontal:hover {{
    background-color: {COLOR_ACCENT_DIM};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}

/* ---- Buttons (general) ---- */
QPushButton {{
    background-color: {COLOR_PANEL};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER_STRONG};
    padding: 6px 14px;
    border-radius: 4px;
    font-size: 11px;
}}

QPushButton:hover {{
    border: 1px solid {COLOR_ACCENT};
    color: {COLOR_ACCENT};
}}

QPushButton:pressed {{
    background-color: {COLOR_PANEL_HOVER};
}}

QPushButton:disabled {{
    color: {COLOR_TEXT_DIM};
    border: 1px solid {COLOR_BORDER};
}}

/* ---- ComboBox ---- */
QComboBox {{
    background-color: {COLOR_PANEL};
    border: 1px solid {COLOR_BORDER_STRONG};
    padding: 6px 10px;
    border-radius: 4px;
    min-width: 120px;
    font-size: 11px;
}}

QComboBox:hover {{
    border: 1px solid {COLOR_ACCENT};
}}

QComboBox::drop-down {{
    border: none;
    width: 22px;
}}

QComboBox::down-arrow {{
    image: none;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 6px solid {COLOR_ACCENT};
    margin-right: 6px;
}}

QComboBox QAbstractItemView {{
    background-color: {COLOR_PANEL};
    border: 1px solid {COLOR_BORDER_STRONG};
    selection-background-color: {COLOR_ACCENT_DIM};
    outline: none;
}}

/* ---- Inputs ---- */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {{
    background-color: {COLOR_BG};
    border: 1px solid {COLOR_BORDER_STRONG};
    padding: 6px 10px;
    border-radius: 4px;
    color: {COLOR_TEXT};
    font-size: 11px;
    selection-background-color: {COLOR_ACCENT_DIM};
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {COLOR_ACCENT};
}}

/* ---- ProgressBar ---- */
QProgressBar {{
    background-color: {COLOR_BG_ALT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    text-align: center;
    color: {COLOR_TEXT};
    height: 18px;
    font-size: 10px;
}}

QProgressBar::chunk {{
    background-color: {COLOR_ACCENT};
    border-radius: 3px;
}}

/* ---- CheckBox ---- */
QCheckBox {{
    color: {COLOR_TEXT};
    font-size: 11px;
    spacing: 8px;
}}

QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {COLOR_BORDER_STRONG};
    border-radius: 3px;
    background-color: {COLOR_BG};
}}

QCheckBox::indicator:checked {{
    background-color: {COLOR_ACCENT};
    border: 1px solid {COLOR_ACCENT};
}}

/* ---- Group boxes ---- */
QGroupBox {{
    border: 1px solid {COLOR_BORDER};
    border-radius: 6px;
    margin-top: 14px;
    padding: 14px 10px 10px 10px;
    font-size: 11px;
    color: {COLOR_ACCENT};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
}}

/* ---- Tooltips ---- */
QToolTip {{
    background-color: {COLOR_PANEL};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_ACCENT};
    padding: 6px 10px;
    font-size: 11px;
}}

/* ---- Status bar ---- */
QStatusBar {{
    background-color: {COLOR_BG_ALT};
    color: {COLOR_TEXT_DIM};
    border-top: 1px solid {COLOR_BORDER};
}}

QStatusBar::item {{ border: none; }}

/* ---- Splitter ---- */
QSplitter::handle {{
    background-color: {COLOR_BORDER};
}}

QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}

/* ---- Menu ---- */
QMenuBar {{
    background-color: {COLOR_BG_ALT};
    color: {COLOR_TEXT};
    border-bottom: 1px solid {COLOR_BORDER};
}}

QMenuBar::item {{
    background: transparent;
    padding: 6px 12px;
}}

QMenuBar::item:selected {{
    background: {COLOR_PANEL_HOVER};
    color: {COLOR_ACCENT};
}}

QMenu {{
    background-color: {COLOR_PANEL};
    border: 1px solid {COLOR_BORDER_STRONG};
}}

QMenu::item {{
    padding: 6px 24px;
}}

QMenu::item:selected {{
    background-color: {COLOR_ACCENT_DIM};
}}

/* ---- Tab widget ---- */
QTabWidget::pane {{
    border: 1px solid {COLOR_BORDER};
    background-color: {COLOR_BG};
}}

QTabBar::tab {{
    background-color: {COLOR_BG_ALT};
    color: {COLOR_TEXT_DIM};
    padding: 8px 16px;
    border: 1px solid {COLOR_BORDER};
    border-bottom: none;
    margin-right: 2px;
}}

QTabBar::tab:selected {{
    background-color: {COLOR_BG};
    color: {COLOR_ACCENT};
    border-bottom: 2px solid {COLOR_ACCENT};
}}
"""


def apply_theme(app: QApplication) -> None:
    """Apply the GRID dark cyberpunk theme to the application."""
    # Base palette
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(COLOR_BG))
    palette.setColor(QPalette.ColorRole.Base, QColor(COLOR_PANEL))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(COLOR_BG_ALT))
    palette.setColor(QPalette.ColorRole.Text, QColor(COLOR_TEXT))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(COLOR_TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(COLOR_PANEL))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(COLOR_TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(COLOR_ACCENT_DIM))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(COLOR_TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLOR_TEXT_DIM))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(COLOR_PANEL))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(COLOR_TEXT))
    app.setPalette(palette)

    # Default font
    font = QFont(FONT_FAMILY, 10)
    app.setFont(font)

    # Stylesheet
    app.setStyleSheet(GRID_QSS)
