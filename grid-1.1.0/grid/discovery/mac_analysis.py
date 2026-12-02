"""
MAC address analysis and classification.

This module is the single source of truth for how GRID interprets a MAC
address. It provides:

* normalization and validation of MAC strings,
* IEEE 802 bit-level analysis (broadcast/multicast, locally administered),
* MAC address type classification, and
* current-vs-permanent comparison verdicts.

Design rules (project requirement):

1. A locally administered MAC address *may* indicate randomization, but it
   does not prove randomization. Only a verified permanent address that
   differs from the current address (or a locally administered address with
   no resolvable manufacturer) may be reported as "Randomized (suspected)".
2. A remotely observed MAC address is never upgraded to "Permanent" unless
   it equals a permanent address retrieved through an authorized, verified
   source (see local_mac.py / remote_sources.py).
3. GRID never generates, calculates, or guesses a permanent MAC address.
   When the permanent address is unknown, the display value is
   MAC_NOT_AVAILABLE and the verification state is UNAVAILABLE.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Display constants
# ---------------------------------------------------------------------------

#: Honest placeholder shown anywhere a permanent MAC is not known.
MAC_NOT_AVAILABLE = "Not Available"

#: Honest placeholder shown when no MAC was observed on the network at all.
MAC_NOT_OBSERVED = "Not Available (no MAC observed)"

#: Honest placeholder shown when a REMOTE device does not expose its
#: permanent MAC through an authorized management interface. ARP, DHCP,
#: DNS and OUI lookups can never reveal a factory MAC, so remote devices
#: without an explicit management-API field report exactly this.
MAC_NOT_AVAILABLE_REMOTE = "Not available remotely"

#: detection_method value that marks GRID's own host adapters (populated
#: by grid.discovery.local_mac, the only source of VERIFIED permanent MACs).
DETECTION_METHOD_LOCAL = "local"


def permanent_display_text(permanent_mac: str, detection_method: str = "") -> str:
    """Honest display text for the permanent-MAC field of any device.

    * a stored value is returned unchanged (it was validated upstream);
    * GRID's own adapters (``detection_method == 'local'``) report
      ``Not Available`` when the OS could not provide a factory MAC;
    * every other device is REMOTE: scanning cannot reveal a factory
      MAC, so GRID reports ``Not available remotely``.
    """
    if permanent_mac:
        return permanent_mac
    if detection_method == DETECTION_METHOD_LOCAL:
        return MAC_NOT_AVAILABLE
    return MAC_NOT_AVAILABLE_REMOTE

# ---------------------------------------------------------------------------
# MAC address types (stored in devices.mac_type)
# ---------------------------------------------------------------------------

MAC_TYPE_PERMANENT = "Permanent"
MAC_TYPE_RANDOMIZED_SUSPECTED = "Randomized (suspected)"
MAC_TYPE_LOCALLY_ADMINISTERED = "Locally Administered"
MAC_TYPE_UNVERIFIED = "Unverified"
MAC_TYPE_UNKNOWN = "Unknown"

ALL_MAC_TYPES = (
    MAC_TYPE_PERMANENT,
    MAC_TYPE_RANDOMIZED_SUSPECTED,
    MAC_TYPE_LOCALLY_ADMINISTERED,
    MAC_TYPE_UNVERIFIED,
    MAC_TYPE_UNKNOWN,
)

# ---------------------------------------------------------------------------
# Verification statuses (stored in devices.permanent_mac_verified as 0/1 plus
# a human-readable string; the tri-state text lives here)
# ---------------------------------------------------------------------------

VERIFICATION_VERIFIED = "Verified"
VERIFICATION_UNAVAILABLE = "Unavailable"
VERIFICATION_UNVERIFIED = "Unverified"

ALL_VERIFICATION_STATES = (
    VERIFICATION_VERIFIED,
    VERIFICATION_UNAVAILABLE,
    VERIFICATION_UNVERIFIED,
)

# ---------------------------------------------------------------------------
# Comparison verdicts
# ---------------------------------------------------------------------------

COMPARISON_MATCH = "match"
COMPARISON_MISMATCH = "mismatch"
COMPARISON_NO_PERMANENT = "permanent_unavailable"
COMPARISON_NO_CURRENT = "current_unavailable"

# ---------------------------------------------------------------------------
# Well-known locally administered OUI prefixes of virtualization platforms.
# These are *not* randomization evidence by themselves: they identify the
# vendor that issued a locally administered address (virtual NIC or a
# manually configured address). Kept short and factual.
# ---------------------------------------------------------------------------

_VM_OUI_PREFIXES: Tuple[str, ...] = (
    "00:50:56",  # VMware
    "00:0c:29",  # VMware
    "00:05:69",  # VMware
    "52:54:00",  # KVM / QEMU
    "08:00:27",  # VirtualBox (globally administered but virtual)
    "0a:00:27",  # VirtualBox (locally administered variant)
    "00:1c:42",  # Parallels
    "00:16:3e",  # Xen
    "bc:24:11",  # Proxmox VE
)

_SYNTH_KEY_PREFIX = "unavailable:"

_MAC_RE = re.compile(r"^([0-9a-fA-F]{2})[:\-]([0-9a-fA-F]{2})[:\-]([0-9a-fA-F]{2})"
                     r"[:\-]([0-9a-fA-F]{2})[:\-]([0-9a-fA-F]{2})[:\-]([0-9a-fA-F]{2})$")


def normalize_mac(mac: str) -> str:
    """Return the canonical lowercase colon-separated form, or '' if invalid.

    Accepts 00:11:22:33:44:55, 00-11-22-33-44-55, 001122334455 and mixed case.
    """
    if not mac:
        return ""
    mac = mac.strip().lower().replace("-", ":")
    compact = mac.replace(":", "")
    if len(compact) == 12 and re.fullmatch(r"[0-9a-f]{12}", compact):
        return ":".join(compact[i:i + 2] for i in range(0, 12, 2))
    match = _MAC_RE.match(mac)
    if match:
        return ":".join(match.groups()).lower()
    return ""


def is_identity_key(value: str) -> bool:
    """True when the string is a real unicast MAC (used as device identity)."""
    return bool(normalize_mac(value))


def is_identity_placeholder(value: str) -> bool:
    """True when the value is GRID's honest no-MAC identity key."""
    return isinstance(value, str) and value.startswith(_SYNTH_KEY_PREFIX)


def identity_key_for_ip(ip: str) -> str:
    """Stable database identity for hosts whose MAC was never observed.

    The key is clearly labelled and never displayed as a MAC address; the UI
    reports MAC_NOT_OBSERVED for such devices.
    """
    return f"{_SYNTH_KEY_PREFIX}{ip}"


def ip_for_identity_key(value: str) -> str:
    """Extract the IP portion of an identity placeholder key ('' if none)."""
    if is_identity_placeholder(value):
        return value[len(_SYNTH_KEY_PREFIX):]
    return ""


def is_broadcast(mac: str) -> bool:
    return normalize_mac(mac) == "ff:ff:ff:ff:ff:ff"


def is_multicast(mac: str) -> bool:
    """IEEE 802 I/G bit: least-significant bit of the first octet."""
    norm = normalize_mac(mac)
    if not norm:
        return False
    try:
        return int(norm[0:2], 16) & 0x01 == 0x01
    except ValueError:
        return False


def is_locally_administered(mac: str) -> bool:
    """IEEE 802 U/L bit: second-least-significant bit of the first octet.

    A locally administered address was not burned in by an IEEE-registered
    manufacturer. It *may* be an anti-tracking randomization, a virtual NIC,
    or a manually configured address.
    """
    norm = normalize_mac(mac)
    if not norm:
        return False
    try:
        return int(norm[0:2], 16) & 0x02 == 0x02
    except ValueError:
        return False


def is_virtual_platform_oui(mac: str) -> bool:
    norm = normalize_mac(mac)
    if not norm:
        return False
    prefix = norm[0:8]
    return prefix in _VM_OUI_PREFIXES


@dataclass
class MacVerdict:
    """The full analysis result for one observed MAC address."""

    #: normalized current MAC ('' when nothing was observed)
    current_mac: str = ""
    #: verified permanent MAC ('' when not available)
    permanent_mac: str = ""
    #: one of the MAC_TYPE_* constants
    mac_type: str = MAC_TYPE_UNKNOWN
    #: one of the VERIFICATION_* constants
    verification: str = VERIFICATION_UNAVAILABLE
    #: one of the COMPARISON_* constants ('' when not comparable)
    comparison: str = ""
    #: free-form explanation for the UI
    detail: str = ""

    @property
    def permanent_display(self) -> str:
        """MAC-level placeholder (no device context): generic wording."""
        return self.permanent_mac if self.permanent_mac else MAC_NOT_AVAILABLE

    @property
    def current_display(self) -> str:
        return self.current_mac if self.current_mac else MAC_NOT_OBSERVED

    def to_dict(self) -> dict:
        return {
            "current_mac": self.current_mac,
            "permanent_mac": self.permanent_mac,
            "permanent_mac_display": self.permanent_display,
            "current_mac_display": self.current_display,
            "mac_type": self.mac_type,
            "verification": self.verification,
            "comparison": self.comparison,
            "detail": self.detail,
        }


class MacClassifier:
    """Classify observed MAC addresses without fabricating information."""

    def __init__(self, manufacturer_lookup=None):
        """optionally inject a grid.intelligence.manufacturer.ManufacturerLookup."""
        self._manufacturer = manufacturer_lookup

    # ------------------------------------------------------------------ api
    def manufacturer_for(self, mac: str) -> str:
        """Manufacturer string for a MAC ('' when unknown). Never guessed."""
        if not is_identity_key(mac):
            return ""
        if self._manufacturer is not None:
            try:
                value = (self._manufacturer.lookup(mac) or "").strip()
            except Exception:  # pragma: no cover - defensive
                return ""
            # Lookup tables may answer the literal string "Unknown" for an
            # unresolvable OUI; that must count as NOT resolvable so the
            # randomization-suspicion heuristic stays accurate.
            if value.lower() in ("", "unknown", "unk", "n/a", "none"):
                return ""
            return value
        return ""

    def classify_current(
        self,
        current_mac: str,
        permanent_mac: str = "",
        permanent_verified: bool = False,
    ) -> Tuple[str, str]:
        """Classify the current MAC.

        Returns (mac_type, verification).

        Rules, in order:
        1. No current MAC observed                  -> (Unknown, Unavailable)
        2. Verified permanent exists and matches    -> (Permanent, Verified)
        3. Verified permanent exists and differs:
           - locally administered current           -> (Randomized (suspected), Verified)
           - otherwise                              -> (Unverified, Verified)
             (a globally administered address that differs from the burned-in
              address is a spoof; we report the facts, not the intent)
        4. No verified permanent, U/L bit set:
           - virtualization OUI                     -> (Locally Administered, Unavailable)
           - manufacturer resolvable                -> (Locally Administered, Unavailable)
           - manufacturer not resolvable            -> (Randomized (suspected), Unavailable)
        5. No verified permanent, globally administered -> (Unverified, Unavailable)
        """
        current = normalize_mac(current_mac)
        permanent = normalize_mac(permanent_mac)

        if not current:
            return MAC_TYPE_UNKNOWN, VERIFICATION_UNAVAILABLE

        if permanent_verified and permanent:
            if current == permanent:
                return MAC_TYPE_PERMANENT, VERIFICATION_VERIFIED
            if is_locally_administered(current):
                return (
                    MAC_TYPE_RANDOMIZED_SUSPECTED,
                    VERIFICATION_VERIFIED,
                )
            return MAC_TYPE_UNVERIFIED, VERIFICATION_VERIFIED

        if is_locally_administered(current):
            if is_virtual_platform_oui(current):
                return MAC_TYPE_LOCALLY_ADMINISTERED, VERIFICATION_UNAVAILABLE
            if self.manufacturer_for(current):
                return MAC_TYPE_LOCALLY_ADMINISTERED, VERIFICATION_UNAVAILABLE
            # Randomization almost always produces locally administered
            # addresses with an unresolvable OUI. This remains a suspicion,
            # never a certainty - the UI wording keeps "(suspected)".
            return MAC_TYPE_RANDOMIZED_SUSPECTED, VERIFICATION_UNAVAILABLE

        return MAC_TYPE_UNVERIFIED, VERIFICATION_UNAVAILABLE

    def verify_permanent(self, permanent_mac: str, source_verified: bool) -> Tuple[str, str]:
        """Validate a candidate permanent MAC value and source.

        Returns (normalized_mac_or_, verification). An empty or invalid value
        never becomes verified, and an untrusted source never yields
        VERIFICATION_VERIFIED.
        """
        permanent = normalize_mac(permanent_mac)
        if not permanent:
            return "", VERIFICATION_UNAVAILABLE
        if not source_verified:
            return permanent, VERIFICATION_UNVERIFIED
        return permanent, VERIFICATION_VERIFIED

    # ------------------------------------------------------------- compare
    def compare(self, current_mac: str, permanent_mac: str, verification: str) -> MacVerdict:
        """Build the full verdict for a device (analysis engine entry point)."""
        current = normalize_mac(current_mac)
        permanent = normalize_mac(permanent_mac)
        verified = verification == VERIFICATION_VERIFIED
        mac_type, ver = self.classify_current(
            current, permanent, verified and bool(permanent),
        )
        comparison = ""
        detail = ""
        if not current:
            comparison = COMPARISON_NO_CURRENT
            detail = "No MAC address observed on the network."
        elif verified and permanent:
            if current == permanent:
                comparison = COMPARISON_MATCH
                detail = "Current MAC equals the verified permanent MAC."
            else:
                comparison = COMPARISON_MISMATCH
                detail = (
                    "Current MAC differs from the verified permanent MAC: "
                    "randomization or address spoofing is likely."
                )
        elif verification == VERIFICATION_UNVERIFIED and permanent:
            comparison = COMPARISON_MISMATCH if current != permanent else COMPARISON_MATCH
            detail = "Permanent MAC came from an unverified source."
        else:
            comparison = COMPARISON_NO_PERMANENT
            detail = "Permanent MAC Address: Not Available."

        return MacVerdict(
            current_mac=current,
            permanent_mac=permanent if verification != VERIFICATION_UNAVAILABLE else "",
            mac_type=mac_type,
            verification=ver,
            comparison=comparison,
            detail=detail,
        )


def analyze_host_mac(
    host_mac: str,
    permanent_mac: str = "",
    permanent_verified: bool = False,
    classifier: Optional[MacClassifier] = None,
) -> MacVerdict:
    """Convenience wrapper used by the enrichment pipeline."""
    classifier = classifier or MacClassifier()
    return classifier.compare(host_mac, permanent_mac, (
        VERIFICATION_VERIFIED if permanent_verified and permanent_mac
        else (VERIFICATION_UNVERIFIED if permanent_mac else VERIFICATION_UNAVAILABLE)
    ))


def group_hosts_by_mac(hosts: List) -> Dict[str, List[str]]:
    """Map normalized current MAC -> list of IPs from a list of DiscoveredHost.

    Only real unicast MACs are grouped. Broadcast/multicast/empty values are
    ignored. This powers duplicate-MAC detection (possible spoofing or
    proxy-ARP) without ever merging devices.
    """
    groups: Dict[str, List[str]] = {}
    for host in hosts:
        norm = normalize_mac(getattr(host, "mac", ""))
        if not norm or is_multicast(norm):
            continue
        groups.setdefault(norm, []).append(getattr(host, "ip", ""))
    return {mac: ips for mac, ips in groups.items() if len(ips) > 1}
