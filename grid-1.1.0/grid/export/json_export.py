"""JSON export of devices, events, and full reports."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List

from grid.core.errors import ExportError
from grid.core.logging import get_logger
from grid.database.models import Device, NetworkEvent

logger = get_logger("export.json")


def _mac_summary(devices: List[Device]) -> dict:
    """Dual-MAC statistics block shared by all JSON exports."""
    total = len(devices)
    return {
        "total_devices": total,
        "current_mac_observed": sum(1 for d in devices if d.mac_observed),
        "current_mac_not_observed": sum(1 for d in devices if not d.mac_observed),
        "permanent_mac_verified": sum(1 for d in devices if d.permanent_mac_verified),
        "permanent_mac_unverified": sum(
            1 for d in devices if d.permanent_mac and not d.permanent_mac_verified
        ),
        "permanent_mac_not_available": sum(1 for d in devices if not d.permanent_mac),
        "randomized_suspected": sum(
            1 for d in devices if d.mac_type == "Randomized (suspected)"
        ),
        "locally_administered": sum(
            1 for d in devices if d.mac_type == "Locally Administered"
        ),
        "policy": (
            "GRID never generates or guesses permanent MAC addresses; "
            "'Not Available' means the factory MAC could not be retrieved "
            "through an authorized source."
        ),
    }


class JSONExporter:
    """Write GRID data to JSON files."""

    @staticmethod
    def export_devices(devices: List[Device], path: str | Path) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "exported_at": datetime.now().isoformat(timespec="seconds"),
                "application": "GRID Network Intelligence Platform",
                "device_count": len(devices),
                "devices": [d.to_dict() for d in devices],
            }
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, default=str)
            logger.info("Exported %d devices to %s", len(devices), path)
            return str(path)
        except OSError as exc:
            raise ExportError(f"JSON export failed: {exc}", cause=exc) from exc

    @staticmethod
    def export_events(events: List[NetworkEvent], path: str | Path) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "exported_at": datetime.now().isoformat(timespec="seconds"),
                "application": "GRID Network Intelligence Platform",
                "event_count": len(events),
                "events": [
                    {
                        "id": e.id, "type": e.event_type, "severity": e.severity,
                        "message": e.message, "mac": e.mac, "ip": e.ip,
                        "timestamp": e.timestamp, "acknowledged": e.acknowledged,
                    }
                    for e in events
                ],
            }
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, default=str)
            logger.info("Exported %d events to %s", len(events), path)
            return str(path)
        except OSError as exc:
            raise ExportError(f"JSON events export failed: {exc}", cause=exc) from exc

    @staticmethod
    def export_full_report(devices: List[Device], events: List[NetworkEvent], path: str | Path) -> str:
        try:
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            online = sum(1 for d in devices if d.is_online)
            trusted = sum(1 for d in devices if d.is_trusted)
            unknown = sum(1 for d in devices if not d.is_trusted)
            data = {
                "exported_at": datetime.now().isoformat(timespec="seconds"),
                "application": "GRID Network Intelligence Platform",
                "summary": {
                    "total_devices": len(devices),
                    "online": online,
                    "offline": len(devices) - online,
                    "trusted": trusted,
                    "unknown": unknown,
                },
                "mac_summary": _mac_summary(devices),
                "devices": [d.to_dict() for d in devices],
                "events": [
                    {
                        "type": e.event_type, "severity": e.severity,
                        "message": e.message, "mac": e.mac, "ip": e.ip,
                        "timestamp": e.timestamp,
                    }
                    for e in events
                ],
            }
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, default=str)
            return str(path)
        except OSError as exc:
            raise ExportError(f"JSON full report failed: {exc}", cause=exc) from exc
