"""
DHCP lease file corroboration.

Reads locally available DHCP lease tables (when GRID's host has authorized
access to them) and returns lease records that CORROBORATE the network scan:
hostnames and the currently leased MAC for an IP.

Important honesty rules:
* A DHCP lease only ever supplies the CURRENT leased MAC address. It never
  reveals the factory/permanent MAC of the client hardware.
* Lease data can be stale; GRID only uses leases to enrich hosts that were
  independently seen alive on the network (never to invent devices).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

from grid.core.logging import get_logger
from grid.discovery.mac_analysis import normalize_mac

logger = get_logger("discovery.dhcp_leases")

# Common lease file locations (Linux/BSD). Files that do not exist are
# silently skipped.
LEASE_FILE_CANDIDATES = (
    "/var/lib/misc/dnsmasq.leases",
    "/var/lib/dnsmasq/dnsmasq.leases",
    "/var/lib/dhcp/dhcpd.leases",
    "/var/lib/NetworkManager/dnsmasq-*.leases",
    "/var/lib/dhclient/dhclient*.leases",
    "/var/lib/NetworkManager/dhclient-*.leases",
    "/var/db/dhcpd.leases",
)

#: Leases older than this are considered stale and are not returned.
DEFAULT_MAX_LEASE_AGE_HOURS = 24

_EPOCH_RE = re.compile(r"^(\d{10,})")
_ISC_LEASE_RE = re.compile(
    r"lease\s+(?P<ip>\d+\.\d+\.\d+\.\d+)\s*\{(?P<body>.*?)\n\}",
    re.S,
)
_ISC_HW_RE = re.compile(r"hardware\s+ethernet\s+([0-9a-fA-F:]{17});")
_ISC_HOST_RE = re.compile(r"client-hostname\s+\"(?P<host>[^\"]*)\"")
_ISC_START_RE = re.compile(r"starts\s+\d+\s+(?P<dt>\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2});")


@dataclass
class LeaseRecord:
    """A single DHCP lease entry."""

    ip: str
    mac: str           # normalized current leased MAC
    hostname: str = ""
    source: str = ""   # e.g. dnsmasq | dhcpd | dhclient
    expires_at: str = ""   # ISO timestamp when known ('' when unknown)

    def to_dict(self) -> dict:
        return {
            "ip": self.ip, "mac": self.mac, "hostname": self.hostname,
            "source": self.source, "expires_at": self.expires_at,
        }


def _dnsmasq_line(line: str) -> Optional[LeaseRecord]:
    """dnsmasq line: <expires_epoch> <mac> <ip> <hostname> <clientid>"""
    parts = line.split()
    if len(parts) < 3:
        return None
    expires_epoch, mac_raw, ip = parts[0], parts[1], parts[2]
    mac = normalize_mac(mac_raw)
    if not mac or not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ip):
        return None
    hostname = parts[3] if len(parts) > 3 and parts[3] != "*" else ""
    try:
        expires = datetime.fromtimestamp(int(_EPOCH_RE.match(expires_epoch).group(1)))
        expires_at = expires.isoformat(timespec="seconds")
    except (ValueError, OverflowError, OSError, AttributeError):
        expires_at = ""
    return LeaseRecord(ip=ip, mac=mac, hostname=hostname,
                       source="dnsmasq", expires_at=expires_at)


def _isc_leases(text: str) -> List[LeaseRecord]:
    """Parse ISC dhcpd / dhclient lease files."""
    records: List[LeaseRecord] = []
    for match in _ISC_LEASE_RE.finditer(text):
        ip = match.group("ip")
        body = match.group("body")
        hw = _ISC_HW_RE.search(body)
        if not hw:
            continue
        mac = normalize_mac(hw.group(1))
        if not mac:
            continue
        host_m = _ISC_HOST_RE.search(body)
        hostname = (host_m.group("host") if host_m else "") or ""
        expires_at = ""
        end_m = re.search(r"ends\s+\d+\s+(?P<dt>\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2});", body)
        if end_m:
            try:
                expires_at = datetime.strptime(
                    end_m.group("dt"), "%Y/%m/%d %H:%M:%S"
                ).isoformat(timespec="seconds")
            except ValueError:
                expires_at = ""
        records.append(LeaseRecord(ip=ip, mac=mac, hostname=hostname,
                                   source="dhcpd", expires_at=expires_at))
    return records


def _lease_is_fresh(record: LeaseRecord, max_age_hours: int) -> bool:
    if not record.expires_at:
        return True  # unknown expiry: keep but let corroboration logic decide
    try:
        expires = datetime.fromisoformat(record.expires_at)
        # 'ends' is in the past AND older than the grace window -> stale
        return expires + timedelta(hours=max_age_hours) >= datetime.now()
    except ValueError:
        return True


def read_leases(
    extra_paths: Optional[List[str]] = None,
    max_age_hours: int = DEFAULT_MAX_LEASE_AGE_HOURS,
) -> List[LeaseRecord]:
    """Read every readable lease file and return fresh, de-duplicated leases.

    Never raises. Unreadable or missing files are skipped silently (no
    privileges are bypassed; access errors are handled gracefully).
    """
    candidates: List[str] = []
    for pattern in LEASE_FILE_CANDIDATES:
        if "*" in pattern:
            candidates.extend(str(p) for p in Path("/").glob(pattern.lstrip("/")))
        else:
            candidates.append(pattern)
    if extra_paths:
        candidates.extend(extra_paths)

    seen: set = set()
    records: List[LeaseRecord] = []
    for path in candidates:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except (OSError, PermissionError):
            continue
        source = "dhcpd"
        name = Path(path).name
        if "dnsmasq" in name:
            source = "dnsmasq"
        elif "dhclient" in name:
            source = "dhclient"
        parsed: List[LeaseRecord] = []
        if source == "dnsmasq":
            for line in text.splitlines():
                rec = _dnsmasq_line(line.strip())
                if rec:
                    parsed.append(rec)
        else:
            parsed = _isc_leases(text)
        for rec in parsed:
            rec.source = source if rec.source == "dhcpd" and source != "dhcpd" else rec.source
            if not _lease_is_fresh(rec, max_age_hours):
                continue
            key = (rec.ip, rec.mac)
            if key in seen:
                continue
            seen.add(key)
            records.append(rec)

    logger.info("DHCP lease corroboration: %d fresh lease(s) read", len(records))
    return records


def lookup_lease(records: List[LeaseRecord], ip: str) -> Optional[LeaseRecord]:
    """Return the lease for an IP, if any."""
    for rec in records:
        if rec.ip == ip:
            return rec
    return None
