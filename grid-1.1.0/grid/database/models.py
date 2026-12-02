"""
Lightweight data models for GRID database rows.

These are plain dataclasses used to pass rows between the database layer and
the rest of the application. They are intentionally framework-free so the
database engine can be unit-tested without Qt.

Dual MAC address fields (v3 schema):
* ``mac``              - stable identity key: the observed current MAC when
  one exists, otherwise the honest ``unavailable:<ip>`` placeholder.
* ``current_mac``      - the MAC currently visible on the network ('' when
  none was observed; NEVER fabricated).
* ``permanent_mac``    - verified/unverified factory MAC ('' = Not Available;
  never generated or guessed).
* ``mac_type``         - Permanent / Randomized (suspected) / Locally
  Administered / Unverified / Unknown.
* ``permanent_mac_verified`` - 1 only for driver-level authoritative sources.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from grid.discovery.mac_analysis import (
    MAC_NOT_AVAILABLE,
    MAC_NOT_OBSERVED,
    MAC_TYPE_UNKNOWN,
    VERIFICATION_UNAVAILABLE,
    is_identity_placeholder,
    permanent_display_text,
)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Device:
    """A discovered network device."""

    id: Optional[int] = None
    mac: str = ""                    # identity key (stable)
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

    # --- dual MAC address fields (schema v3) ---
    current_mac: str = ""            # network-visible MAC ('' if not observed)
    permanent_mac: str = ""          # factory MAC ('' = Not Available)
    mac_type: str = MAC_TYPE_UNKNOWN
    permanent_mac_source: str = ""   # where the permanent MAC came from
    permanent_mac_verified: bool = False
    mac_observed: bool = False       # True when a real MAC was seen on-air
    detection_method: str = ""       # arp | icmp | dhcp_lease | router_api | local
    network_interface: str = ""      # interface the device was seen on

    #: Set by DatabaseManager.upsert_device() when this call changed the
    #: current MAC; consumed by the monitoring workers to emit events.
    last_mac_change: Optional["MacChangeRecord"] = None

    # ------------------------------------------------------------- display
    @property
    def display_name(self) -> str:
        return self.label or self.hostname or self.ip or self.identity_display

    @property
    def identity_display(self) -> str:
        """The identity key; placeholders are never shown as MACs."""
        return self.mac if not is_identity_placeholder(self.mac) else self.ip

    @property
    def current_mac_display(self) -> str:
        return self.current_mac if self.mac_observed and self.current_mac else MAC_NOT_OBSERVED

    @property
    def permanent_mac_display(self) -> str:
        """Context-aware placeholder: local adapters report 'Not Available',
        remote devices report 'Not available remotely' (GRID never guesses)."""
        return permanent_display_text(self.permanent_mac, self.detection_method)

    @property
    def verification_display(self) -> str:
        if self.permanent_mac and self.permanent_mac_verified:
            return "Verified"
        if self.permanent_mac:
            return "Unverified"
        return "Unavailable"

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
            # dual MAC fields
            "current_mac": self.current_mac,
            "current_mac_display": self.current_mac_display,
            "permanent_mac": self.permanent_mac,
            "permanent_mac_display": self.permanent_mac_display,
            "mac_type": self.mac_type,
            "permanent_mac_source": self.permanent_mac_source,
            "permanent_mac_verified": self.permanent_mac_verified,
            "verification": self.verification_display,
            "mac_observed": self.mac_observed,
            "detection_method": self.detection_method,
            "network_interface": self.network_interface,
        }


@dataclass
class MacChangeRecord:
    """A row of the mac_change_history table (schema v3)."""

    id: Optional[int] = None
    device_id: Optional[int] = None
    device_key_mac: str = ""
    old_current_mac: str = ""
    new_current_mac: str = ""
    old_permanent_mac: str = ""
    new_permanent_mac: str = ""
    old_ip: str = ""
    new_ip: str = ""
    mac_type: str = ""
    detected_via: str = ""
    verified_change: bool = False
    timestamp: str = field(default_factory=_now)
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "device_id": self.device_id,
            "device_key_mac": self.device_key_mac,
            "old_current_mac": self.old_current_mac,
            "new_current_mac": self.new_current_mac,
            "old_permanent_mac": self.old_permanent_mac,
            "new_permanent_mac": self.new_permanent_mac,
            "old_ip": self.old_ip,
            "new_ip": self.new_ip,
            "mac_type": self.mac_type,
            "detected_via": self.detected_via,
            "verified_change": self.verified_change,
            "timestamp": self.timestamp,
            "note": self.note,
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
    event_type: str = ""  # new_device | ip_change | online | offline | config_change | mac_change | duplicate_mac | mac_rotation_suspected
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
