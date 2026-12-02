"""
PDF report generation using ReportLab.

Produces a styled, dark-themed PDF report matching GRID's visual identity.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List

from grid.core.errors import ExportError
from grid.core.logging import get_logger
from grid.database.models import Device, NetworkEvent
from grid import __version__, __app_full_name__

logger = get_logger("export.pdf")


class PDFReporter:
    """Generate a styled PDF report."""

    # Brand colors
    BG = (10, 14, 10)
    PANEL = (15, 26, 20)
    ACCENT = (0, 255, 127)
    TEXT = (200, 212, 204)
    MUTED = (107, 122, 114)
    WARN = (255, 176, 0)
    CRIT = (255, 77, 77)

    @classmethod
    def generate(cls, devices: List[Device], events: List[NetworkEvent], path: str | Path) -> str:
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import mm
            from reportlab.platypus import (
                SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
            )
            from reportlab.platypus.flowables import HRFlowable
        except ImportError as exc:
            raise ExportError(
                "reportlab is required for PDF export. Install via: pip install reportlab",
                cause=exc,
            ) from exc

        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)

            doc = SimpleDocTemplate(
                str(path), pagesize=A4,
                leftMargin=15 * mm, rightMargin=15 * mm,
                topMargin=18 * mm, bottomMargin=18 * mm,
                title="GRID Network Intelligence Report",
            )

            styles = getSampleStyleSheet()
            title_style = ParagraphStyle(
                "GridTitle", parent=styles["Title"],
                textColor=colors.Color(*[c / 255 for c in cls.ACCENT]),
                fontSize=20, spaceAfter=6, fontName="Helvetica-Bold",
            )
            meta_style = ParagraphStyle(
                "GridMeta", parent=styles["Normal"],
                textColor=colors.Color(*[c / 255 for c in cls.MUTED]),
                fontSize=9, spaceAfter=14,
            )
            section_style = ParagraphStyle(
                "GridSection", parent=styles["Heading2"],
                textColor=colors.Color(*[c / 255 for c in cls.ACCENT]),
                fontSize=13, spaceBefore=14, spaceAfter=8,
                fontName="Helvetica-Bold",
            )
            body_style = ParagraphStyle(
                "GridBody", parent=styles["Normal"],
                textColor=colors.Color(*[c / 255 for c in cls.TEXT]),
                fontSize=9, leading=12,
            )

            story: list = []

            # Title block
            story.append(Paragraph("GRID NETWORK INTELLIGENCE REPORT", title_style))
            story.append(Paragraph(
                f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} "
                f"&middot; {__app_full_name__} v{__version__}",
                meta_style,
            ))
            story.append(HRFlowable(
                width="100%", thickness=1,
                color=colors.Color(*[c / 255 for c in cls.ACCENT]),
            ))
            story.append(Spacer(1, 10))

            # Summary cards as a table
            online = sum(1 for d in devices if d.is_online)
            trusted = sum(1 for d in devices if d.is_trusted)
            unknown = sum(1 for d in devices if not d.is_trusted)

            summary_data = [
                ["TOTAL", "ONLINE", "OFFLINE", "TRUSTED", "UNKNOWN"],
                [str(len(devices)), str(online), str(len(devices) - online),
                 str(trusted), str(unknown)],
            ]
            summary_tbl = Table(summary_data, colWidths=[35 * mm] * 5)
            summary_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.PANEL])),
                ("BACKGROUND", (0, 1), (-1, 1), colors.Color(*[c / 255 for c in cls.PANEL])),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.MUTED])),
                ("TEXTCOLOR", (0, 1), (-1, 1), colors.Color(*[c / 255 for c in cls.ACCENT])),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("FONTSIZE", (0, 1), (-1, 1), 18),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.Color(*[c / 255 for c in cls.ACCENT])),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.Color(*[c / 255 for c in cls.MUTED])),
            ]))
            story.append(summary_tbl)
            story.append(Spacer(1, 16))

            # Dual MAC address analysis summary
            total = len(devices)
            mac_stats = [
                ("Current MAC observed", sum(1 for d in devices if d.mac_observed)),
                ("Current MAC not observed", sum(1 for d in devices if not d.mac_observed)),
                ("Permanent MAC verified", sum(1 for d in devices if d.permanent_mac_verified)),
                ("Permanent MAC unverified", sum(
                    1 for d in devices if d.permanent_mac and not d.permanent_mac_verified)),
                ("Permanent MAC not available", sum(1 for d in devices if not d.permanent_mac)),
                ("Randomized (suspected)", sum(
                    1 for d in devices if d.mac_type == "Randomized (suspected)")),
                ("Locally Administered", sum(
                    1 for d in devices if d.mac_type == "Locally Administered")),
            ]
            story.append(Paragraph("DUAL MAC ADDRESS ANALYSIS", section_style))
            mac_rows = [["Metric", "Count"]]
            for label, count in mac_stats:
                mac_rows.append([label, str(count)])
            mac_tbl = Table(mac_rows, colWidths=[90 * mm, 30 * mm], repeatRows=1)
            mac_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.PANEL])),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.ACCENT])),
                ("TEXTCOLOR", (0, 1), (-1, -1), colors.Color(*[c / 255 for c in cls.TEXT])),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                    colors.Color(*[c / 255 for c in cls.BG]),
                    colors.Color(*[c / 255 for c in cls.PANEL]),
                ]),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.Color(*[c / 255 for c in cls.MUTED])),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.Color(*[c / 255 for c in cls.MUTED])),
            ]))
            story.append(mac_tbl)
            story.append(Spacer(1, 6))
            story.append(Paragraph(
                "GRID never generates or guesses permanent MAC addresses. "
                "'Not Available' means the factory MAC could not be retrieved "
                "through an authorized source. Locally administered addresses "
                "are not automatically labeled randomized.",
                body_style,
            ))
            story.append(Spacer(1, 12))

            # Device table
            story.append(Paragraph("DEVICE INVENTORY", section_style))
            device_header = [
                "Device Name", "IP", "Current MAC", "Original MAC",
                "MAC Type", "Verification", "Vendor", "Type", "Status", "Trust",
            ]
            device_rows = [device_header]
            for d in devices:
                device_rows.append([
                    (d.display_name or "\u2014")[:22],
                    d.ip,
                    d.current_mac if d.mac_observed and d.current_mac else "Not Available",
                    d.permanent_mac_display,
                    d.mac_type,
                    d.verification_display,
                    (d.vendor or "\u2014")[:20],
                    d.device_type,
                    "ONLINE" if d.is_online else "OFFLINE",
                    "TRUSTED" if d.is_trusted else "UNKNOWN",
                ])
            device_tbl = Table(device_rows, colWidths=[
                24 * mm, 18 * mm, 26 * mm, 26 * mm, 22 * mm, 14 * mm,
                24 * mm, 12 * mm, 13 * mm, 13 * mm,
            ], repeatRows=1)
            device_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.PANEL])),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.ACCENT])),
                ("TEXTCOLOR", (0, 1), (-1, -1), colors.Color(*[c / 255 for c in cls.TEXT])),
                ("FONTSIZE", (0, 0), (-1, -1), 6.5),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 1), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                    colors.Color(*[c / 255 for c in cls.BG]),
                    colors.Color(*[c / 255 for c in cls.PANEL]),
                ]),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.Color(*[c / 255 for c in cls.MUTED])),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.Color(*[c / 255 for c in cls.MUTED])),
            ]))
            story.append(device_tbl)

            story.append(PageBreak())

            # Events table
            story.append(Paragraph("RECENT NETWORK EVENTS", section_style))
            event_header = ["Timestamp", "Type", "Severity", "Message", "MAC", "IP"]
            event_rows = [event_header]
            for e in events[:150]:
                event_rows.append([
                    e.timestamp,
                    e.event_type,
                    e.severity,
                    e.message[:60],
                    e.mac or "—",
                    e.ip or "—",
                ])
            if len(event_rows) == 1:
                event_rows.append(["—", "—", "—", "No events recorded", "—", "—"])
            event_tbl = Table(event_rows, colWidths=[
                28 * mm, 22 * mm, 18 * mm, 50 * mm, 28 * mm, 22 * mm,
            ], repeatRows=1)
            event_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.PANEL])),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.Color(*[c / 255 for c in cls.ACCENT])),
                ("TEXTCOLOR", (0, 1), (-1, -1), colors.Color(*[c / 255 for c in cls.TEXT])),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 1), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 4),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [
                    colors.Color(*[c / 255 for c in cls.BG]),
                    colors.Color(*[c / 255 for c in cls.PANEL]),
                ]),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.Color(*[c / 255 for c in cls.MUTED])),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.Color(*[c / 255 for c in cls.MUTED])),
            ]))
            story.append(event_tbl)

            # Footer
            story.append(Spacer(1, 18))
            story.append(HRFlowable(
                width="100%", thickness=0.5,
                color=colors.Color(*[c / 255 for c in cls.MUTED]),
            ))
            story.append(Spacer(1, 6))
            story.append(Paragraph(
                f"{__app_full_name__} &middot; "
                '"SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK."',
                meta_style,
            ))

            doc.build(story)
            logger.info("PDF report written to %s", path)
            return str(path)
        except Exception as exc:
            raise ExportError(f"PDF report failed: {exc}", cause=exc) from exc
