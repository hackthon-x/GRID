"""
Lightweight data models for GRID database rows.

These are plain dataclasses used to pass rows between the database layer and
the rest of the application. They are intentionally framework-free so the
database engine can be unit-tested without Qt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Device:
    """A discovered network device."""

    id: Optional[int] = None
    mac: str = ""
    ip: str = ""
    hostname: str = ""
    vendor: str = ""
    device_type: str = "Unknown"
    os_guess: str = "Unknown"
    is_trusted: bool = False
    first_seen: str = field(default_factory=_now)
    last_seen: str = field(default_factory=_now)
    is_online: bool = True
    notes: str = ""
    label: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "mac": self.mac,
            "ip": self.ip,
            "hostname": self.hostname,
            "vendor": self.vendor,
            "device_type": self.device_type,
            "os_guess": self.os_guess,
            "is_trusted": self.is_trusted,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "is_online": self.is_online,
            "notes": self.notes,
            "label": self.label,
        }


@dataclass
class DeviceHistory:
    """A historical change record for a device."""

    id: Optional[int] = None
    device_id: Optional[int] = None
    mac: str = ""
    field_name: str = ""
    old_value: str = ""
    new_value: str = ""
    timestamp: str = field(default_factory=_now)


@dataclass
class NetworkEvent:
    """A network monitoring event."""

    id: Optional[int] = None
    event_type: str = ""  # new_device | ip_change | online | offline | config_change
    severity: str = "info"  # info | warning | critical
    message: str = ""
    mac: str = ""
    ip: str = ""
    timestamp: str = field(default_factory=_now)
    acknowledged: bool = False


@dataclass
class TrustedDevice:
    """A device explicitly marked as trusted."""

    id: Optional[int] = None
    mac: str = ""
    label: str = ""
    added_at: str = field(default_factory=_now)
