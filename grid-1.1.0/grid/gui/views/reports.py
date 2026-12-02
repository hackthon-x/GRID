"""Reports view - export devices and events in multiple formats."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton,
    QVBoxLayout, QWidget,
)

from grid.gui.theme import COLOR_ACCENT, COLOR_TEXT_DIM


class ReportsView(QWidget):
    """Report generation and export interface."""

    export_requested = Signal(str, str, bool)  # format, path, include_events

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        title = QLabel("REPORTS & EXPORTS")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)

        intro = QLabel(
            "Generate professional reports of your network inventory and "
            "monitoring history. Choose a format and destination below."
        )
        intro.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 11px;")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        # Format selection
        format_label = QLabel("EXPORT FORMAT")
        format_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        layout.addWidget(format_label)

        format_row = QHBoxLayout()
        self.format_group = QButtonGroup(self)
        self.rb_csv = QRadioButton("CSV")
        self.rb_excel = QRadioButton("Excel (XLSX)")
        self.rb_json = QRadioButton("JSON")
        self.rb_html = QRadioButton("HTML")
        self.rb_pdf = QRadioButton("PDF")
        self.rb_csv.setChecked(True)
        self.format_group.addButton(self.rb_csv, 1)
        self.format_group.addButton(self.rb_excel, 2)
        self.format_group.addButton(self.rb_json, 3)
        self.format_group.addButton(self.rb_html, 4)
        self.format_group.addButton(self.rb_pdf, 5)
        for rb in (self.rb_csv, self.rb_excel, self.rb_json, self.rb_html, self.rb_pdf):
            format_row.addWidget(rb)
        format_row.addStretch()
        layout.addLayout(format_row)

        # Content scope
        scope_label = QLabel("CONTENT SCOPE")
        scope_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        layout.addWidget(scope_label)

        self.cb_devices = QCheckBox("Include device inventory")
        self.cb_devices.setChecked(True)
        self.cb_events = QCheckBox("Include recent events")
        self.cb_events.setChecked(True)
        layout.addWidget(self.cb_devices)
        layout.addWidget(self.cb_events)

        # Output directory
        dir_label = QLabel("OUTPUT DIRECTORY")
        dir_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        layout.addWidget(dir_label)

        dir_row = QHBoxLayout()
        self.dir_input = QLineEdit(str(Path.home() / "Documents" / "grid-reports"))
        dir_row.addWidget(self.dir_input)
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._on_browse)
        dir_row.addWidget(btn_browse)
        layout.addLayout(dir_row)

        # File name prefix
        name_label = QLabel("FILENAME PREFIX")
        name_label.setStyleSheet(f"color: {COLOR_TEXT_DIM}; font-size: 10px;")
        layout.addWidget(name_label)
        self.name_input = QLineEdit(f"grid-report-{datetime.now().strftime('%Y%m%d')}")
        layout.addWidget(self.name_input)

        layout.addStretch()

        # Generate button
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_generate = QPushButton("Generate Report")
        self.btn_generate.setObjectName("ScanButton")
        self.btn_generate.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_generate.clicked.connect(self._on_generate)
        btn_row.addWidget(self.btn_generate)
        layout.addLayout(btn_row)

    def _on_browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Output Directory", self.dir_input.text())
        if d:
            self.dir_input.setText(d)

    def _on_generate(self) -> None:
        out_dir = Path(self.dir_input.text().strip())
        prefix = self.name_input.text().strip() or "grid-report"
        if not out_dir:
            QMessageBox.warning(self, "Missing Path", "Please choose an output directory.")
            return
        out_dir.mkdir(parents=True, exist_ok=True)

        if self.rb_csv.isChecked():
            ext = "csv"
        elif self.rb_excel.isChecked():
            ext = "xlsx"
        elif self.rb_json.isChecked():
            ext = "json"
        elif self.rb_html.isChecked():
            ext = "html"
        else:
            ext = "pdf"

        path = str(out_dir / f"{prefix}.{ext}")
        self.export_requested.emit(ext, path, self.cb_events.isChecked())
