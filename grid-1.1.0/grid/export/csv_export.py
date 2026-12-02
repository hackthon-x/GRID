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
    """Write devices and events to CSV files.

    Since GRID 1.1.0 the device export carries both MAC addresses: the
    network-visible CURRENT MAC and the VERIFIED permanent (factory) MAC,
    plus MAC type, verification status, detection source and interface.
    Placeholders are honest: 'Not Available' - never a generated value.
    """

    DEVICE_HEADERS = [
        "Device Name", "IP", "Current MAC", "Original (Permanent) MAC",
        "MAC Type", "Verification", "Manufacturer", "Network Interface",
        "Detection Method", "Permanent MAC Source",
        "Device Type", "OS Guess", "Trusted", "Online",
        "First Seen", "Last Seen", "Label", "Identity Key",
    ]

    @staticmethod
    def export_devices(devices: List[Device], path: str | Path) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(CSVExporter.DEVICE_HEADERS)
                for d in devices:
                    writer.writerow([
                        d.display_name, d.ip,
                        d.current_mac_display,
                        d.permanent_mac_display,
                        d.mac_type,
                        d.verification_display,
                        d.vendor,
                        d.network_interface,
                        d.detection_method,
                        d.permanent_mac_source,
                        d.device_type,
                        d.os_guess,
                        "yes" if d.is_trusted else "no",
                        "yes" if d.is_online else "no",
                        d.first_seen, d.last_seen, d.label,
                        d.mac,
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
