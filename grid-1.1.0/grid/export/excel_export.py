"""
Excel (XLSX) export using openpyxl.

Produces a styled workbook with:
  Sheet 1 "Devices"      - full inventory incl. current + permanent MACs,
                           MAC type, verification, sources and history flags
  Sheet 2 "MAC Summary"  - dual-MAC statistics and honesty policy note
  Sheet 3 "Events"       - recent network events

openpyxl is optional; a clear error is raised when missing (mirrors the
reportlab pattern used by the PDF exporter).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List

from grid.core.errors import ExportError
from grid.core.logging import get_logger
from grid.database.models import Device, NetworkEvent
from grid import __version__, __app_full_name__

logger = get_logger("export.excel")

#: Brand palette (GRID cyberpunk dark theme)
_HEADER_BG = "0F1A14"
_HEADER_FG = "00FF7F"
_ROW_FG = "C8D4CC"
_STATUS_FG = {
    "Verified": "00B26B",
    "Permanent": "00B26B",
    "Unavailable": "6B7A72",
    "Unverified": "C97A00",
    "Unverified ": "C97A00",
    "Locally Administered": "C97A00",
    "Randomized (suspected)": "D24D4D",
    "Unknown": "6B7A72",
}

DEVICE_HEADERS = [
    "Device Name", "IP Address", "Current MAC", "Original (Permanent) MAC",
    "MAC Type", "Verification", "Manufacturer", "Network Interface",
    "Detection Method", "Permanent MAC Source", "Type", "OS Guess",
    "Status", "Trust", "First Seen", "Last Seen", "Label",
]


def _display(value: str, fallback: str) -> str:
    return value if value else fallback


class ExcelExporter:
    """Write GRID data to styled .xlsx workbooks."""

    @staticmethod
    def _build_workbook(devices: List[Device], events: List[NetworkEvent]):
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Alignment, Font, PatternFill
            from openpyxl.utils import get_column_letter
        except ImportError as exc:
            raise ExportError(
                "openpyxl is required for Excel export. "
                "Install via: pip install openpyxl",
                cause=exc,
            ) from exc

        wb = Workbook()

        header_fill = PatternFill("solid", fgColor=_HEADER_BG)
        header_font = Font(color=_HEADER_FG, bold=True, size=10)
        body_font = Font(color=_ROW_FG, size=10)
        center = Alignment(horizontal="center", vertical="center")

        # ---------------------------------------------------------- Devices
        ws = wb.active
        ws.title = "Devices"
        ws.append([f"{__app_full_name__} v{__version__} - Device Inventory"])
        ws.append([f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
        ws.append([])
        ws.append(DEVICE_HEADERS)
        for cell in ws[4]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = center

        for d in devices:
            ws.append([
                d.display_name,
                d.ip,
                d.current_mac_display,
                d.permanent_mac_display,
                d.mac_type,
                d.verification_display,
                d.vendor or "-",
                d.network_interface or "-",
                d.detection_method or "-",
                d.permanent_mac_source or "-",
                d.device_type,
                d.os_guess,
                "ONLINE" if d.is_online else "OFFLINE",
                "TRUSTED" if d.is_trusted else "UNKNOWN",
                d.first_seen,
                d.last_seen,
                d.label or "",
            ])
            row_idx = ws.max_row
            for col in range(1, len(DEVICE_HEADERS) + 1):
                cell = ws.cell(row=row_idx, column=col)
                cell.font = body_font
            for label, col in (("MAC Type", 5), ("Verification", 6)):
                value = ws.cell(row=row_idx, column=col).value
                color = _STATUS_FG.get(str(value))
                if color:
                    ws.cell(row=row_idx, column=col).font = \
                        Font(color=color, size=10, bold=True)

        widths = [22, 14, 19, 21, 22, 12, 20, 14, 16, 26, 14, 20, 9, 9, 20, 20, 16]
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A5"

        # ------------------------------------------------------- MAC summary
        ws2 = wb.create_sheet("MAC Summary")
        ws2.append(["Dual MAC Address Analysis"])
        ws2.append([f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])
        ws2.append([])
        total = len(devices)
        verified = sum(1 for d in devices if d.permanent_mac_verified)
        unverified_perm = sum(
            1 for d in devices if d.permanent_mac and not d.permanent_mac_verified
        )
        no_perm = total - verified - unverified_perm
        randomized = sum(1 for d in devices if d.mac_type == "Randomized (suspected)")
        locally_admin = sum(
            1 for d in devices if d.mac_type == "Locally Administered"
        )
        no_current = sum(1 for d in devices if not d.mac_observed)
        stats_rows = [
            ("Metric", "Count"),
            ("Total devices", total),
            ("Current MAC observed", total - no_current),
            ("Current MAC not observed (Not Available)", no_current),
            ("Permanent MAC verified", verified),
            ("Permanent MAC unverified", unverified_perm),
            ("Permanent MAC not available", no_perm),
            ("Randomized (suspected)", randomized),
            ("Locally Administered", locally_admin),
        ]
        for row in stats_rows:
            ws2.append(row)
        for cell in ws2[4]:
            cell.fill = header_fill
            cell.font = header_font
        for i in range(5, ws2.max_row + 1):
            ws2.cell(row=i, column=1).font = body_font
            ws2.cell(row=i, column=2).font = body_font
        ws2.append([])
        ws2.append([
            "GRID never generates or guesses permanent MAC addresses. "
            "'Not Available' means the factory MAC could not be retrieved "
            "through an authorized source."
        ])
        ws2.column_dimensions["A"].width = 44
        ws2.column_dimensions["B"].width = 10

        # ----------------------------------------------------------- Events
        ws3 = wb.create_sheet("Events")
        ws3.append(["Timestamp", "Type", "Severity", "MAC", "IP", "Message", "Acknowledged"])
        for cell in ws3[1]:
            cell.fill = header_fill
            cell.font = header_font
        for e in events:
            ws3.append([
                e.timestamp, e.event_type, e.severity,
                e.mac or "-", e.ip or "-", e.message,
                "yes" if e.acknowledged else "no",
            ])
        for i, width in enumerate([20, 16, 10, 19, 14, 70, 12], 1):
            ws3.column_dimensions[get_column_letter(i)].width = width
        ws3.freeze_panes = "A2"

        return wb

    @classmethod
    def export_full_report(
        cls, devices: List[Device], events: List[NetworkEvent], path: str | Path
    ) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            wb = cls._build_workbook(devices, events)
            wb.save(str(path))
            logger.info("Excel report written to %s", path)
            return str(path)
        except ExportError:
            raise
        except OSError as exc:
            raise ExportError(f"Excel export failed: {exc}", cause=exc) from exc

    @classmethod
    def export_devices(cls, devices: List[Device], path: str | Path) -> str:
        return cls.export_full_report(devices, [], path)
