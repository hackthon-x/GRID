"""
MAC Address Comparison Engine.

Implements GRID's dual-MAC comparison requirements:

1. Compare a device's CURRENT network-visible MAC with its VERIFIED
   PERMANENT MAC and produce a verdict (match / mismatch / not available).
2. Detect MAC address changes over time and produce change records that the
   database layer stores in ``mac_change_history``.
3. Detect duplicate CURRENT MAC addresses seen on the network (possible
   spoofing, cloning or proxy-ARP) - reported as events, never merged.
4. Guard against false association: a suspected MAC rotation link between
   two device records is only produced when additional evidence (IP reuse
   within a time window) exists, and it is always flagged as a suspicion,
   never silently merged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from grid.core.logging import get_logger
from grid.discovery.mac_analysis import (
    COMPARISON_MATCH,
    COMPARISON_MISMATCH,
    COMPARISON_NO_PERMANENT,
    COMPARISON_NO_CURRENT,
    MAC_TYPE_PERMANENT,
    MAC_TYPE_RANDOMIZED_SUSPECTED,
    MacClassifier,
    MacVerdict,
    group_hosts_by_mac,
    is_identity_key,
    is_identity_placeholder,
    normalize_mac,
)

logger = get_logger("intelligence.mac_comparison")

#: Time window in which an IP reuse by a different MAC is treated as a
#: suspected randomization rotation rather than unrelated activity.
ROTATION_IP_REUSE_WINDOW_HOURS = 24


@dataclass
class MacChangeRecord:
    """A structured record for the mac_change_history table."""

    device_key_mac: str = ""       # stable identity key of the device row
    old_current_mac: str = ""
    new_current_mac: str = ""
    old_permanent_mac: str = ""
    new_permanent_mac: str = ""
    old_ip: str = ""
    new_ip: str = ""
    mac_type: str = ""
    detected_via: str = ""         # scan | dhcp_lease | local_adapter | ip_reuse_heuristic
    verified_change: bool = False  # True when permanent (verified) data changed
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    note: str = ""

    def to_dict(self) -> dict:
        return {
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


class MACComparisonEngine:
    """Stateless analysis helpers used by the enrichment pipeline and GUI."""

    def __init__(self, classifier: Optional[MacClassifier] = None):
        self.classifier = classifier or MacClassifier()

    # ------------------------------------------------------------- compare
    def compare_device(self, device) -> MacVerdict:
        """Compare a database Device's current and permanent MAC fields."""
        return self.classifier.compare(
            getattr(device, "current_mac", "") or getattr(device, "mac", ""),
            getattr(device, "permanent_mac", ""),
            getattr(device, "verification", "Unavailable"),
        )

    @staticmethod
    def current_mac_changed(
        previous, observed_mac: str
    ) -> Tuple[bool, Optional[MacChangeRecord]]:
        """Detect a current-MAC change for the SAME device record.

        Only meaningful when both values are real observed MACs and the
        device record is stable (e.g. the GRID host itself, or a device
        keyed by a verified permanent address).
        """
        old = normalize_mac(getattr(previous, "current_mac", "") or "")
        new = normalize_mac(observed_mac or "")
        if not old or not new or old == new:
            return False, None
        record = MacChangeRecord(
            device_key_mac=getattr(previous, "mac", ""),
            old_current_mac=old,
            new_current_mac=new,
            old_ip=getattr(previous, "ip", ""),
            new_ip=getattr(previous, "ip", ""),
            detected_via="scan",
            note="Current MAC address changed for this device record.",
        )
        return True, record

    # ----------------------------------------------------------- duplicates
    @staticmethod
    def find_scan_duplicates(hosts: List) -> Dict[str, List[str]]:
        """MAC -> [IPs] when one current MAC answered for multiple IPs.

        Duplicate current MACs happen with MAC cloning/spoofing, VM bridging
        quirks or router proxy-ARP. GRID reports them; it NEVER merges the
        devices behind them based on the matching MAC alone.
        """
        return group_hosts_by_mac(hosts)

    @staticmethod
    def duplicate_event_message(mac: str, ips: List[str]) -> str:
        return (
            f"Duplicate current MAC address detected: {mac} answered for "
            f"{len(ips)} IPs ({', '.join(sorted(set(ips)))}). This may be one "
            f"device holding multiple IPs (VM bridging, proxy-ARP) or MAC "
            f"cloning/spoofing. GRID stores one MAC-keyed record and flags "
            f"the fact rather than guessing."
        )

    # ------------------------------------------------------------ rotation
    def suspected_rotation(
        self,
        previous,
        new_mac: str,
        new_ip: str,
        last_seen_iso: str = "",
    ) -> Optional[MacChangeRecord]:
        """Heuristic link when a device seems to have rotated its random MAC.

        Evidence required (all of it):
          * previous record had a real observed MAC and is now offline,
          * the NEW MAC is different and real,
          * the SAME IP is reused within the configured window.

        The result is recorded as a SUSPICION (detected_via =
        ip_reuse_heuristic) and never merges the two device rows - the same
        IP alone does not prove it is the same physical device.
        """
        old_mac = normalize_mac(getattr(previous, "current_mac", "") or "")
        new = normalize_mac(new_mac or "")
        if not old_mac or not new or old_mac == new:
            return None
        if getattr(previous, "ip", "") != (new_ip or ""):
            return None
        if getattr(previous, "is_online", True):
            return None
        last_seen = getattr(previous, "last_seen", "") or ""
        if last_seen_iso:
            last_seen = last_seen_iso
        if last_seen:
            try:
                seen_at = datetime.fromisoformat(last_seen)
                if datetime.now() - seen_at > timedelta(
                    hours=ROTATION_IP_REUSE_WINDOW_HOURS
                ):
                    return None
            except ValueError:
                pass

        return MacChangeRecord(
            device_key_mac=getattr(previous, "mac", ""),
            old_current_mac=old_mac,
            new_current_mac=new,
            old_ip=getattr(previous, "ip", ""),
            new_ip=new_ip or "",
            mac_type=MAC_TYPE_RANDOMIZED_SUSPECTED,
            detected_via="ip_reuse_heuristic",
            note=(
                "Suspected MAC randomization rotation: a different MAC "
                "reused this device's IP shortly after it went offline. "
                "Devices remain separate records."
            ),
        )


def format_comparison_line(verdict: MacVerdict) -> str:
    """One-line comparison summary for the UI and reports."""
    if verdict.comparison == COMPARISON_MATCH:
        return "MATCH - current MAC equals the verified permanent MAC"
    if verdict.comparison == COMPARISON_MISMATCH:
        return "MISMATCH - current MAC differs from the verified permanent MAC"
    if verdict.comparison == COMPARISON_NO_PERMANENT:
        return "Permanent MAC Address: Not Available"
    if verdict.comparison == COMPARISON_NO_CURRENT:
        return "Current MAC not observed"
    return "Comparison not available"
