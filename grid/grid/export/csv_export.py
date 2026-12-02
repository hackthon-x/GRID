"""CSV export of devices and events."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import List

from grid.core.errors import ExportError
from grid.core.logging import get_logger
from grid.database.models import Device, NetworkEvent

logger = get_logger("export.csv")


class CSVExporter:
    """Write devices and events to CSV files."""

    @staticmethod
    def export_devices(devices: List[Device], path: str | Path) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow([
                    "MAC", "IP", "Hostname", "Vendor", "Device Type",
                    "OS Guess", "Trusted", "Online", "First Seen", "Last Seen", "Label",
                ])
                for d in devices:
                    writer.writerow([
                        d.mac, d.ip, d.hostname, d.vendor, d.device_type,
                        d.os_guess, "yes" if d.is_trusted else "no",
                        "yes" if d.is_online else "no",
                        d.first_seen, d.last_seen, d.label,
                    ])
            logger.info("Exported %d devices to %s", len(devices), path)
            return str(path)
        except OSError as exc:
            raise ExportError(f"CSV export failed: {exc}", cause=exc) from exc

    @staticmethod
    def export_events(events: List[NetworkEvent], path: str | Path) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["Timestamp", "Type", "Severity", "MAC", "IP", "Message", "Acknowledged"])
                for e in events:
                    writer.writerow([
                        e.timestamp, e.event_type, e.severity, e.mac, e.ip,
                        e.message, "yes" if e.acknowledged else "no",
                    ])
            logger.info("Exported %d events to %s", len(events), path)
            return str(path)
        except OSError as exc:
            raise ExportError(f"CSV events export failed: {exc}", cause=exc) from exc
