"""
Network scanner built on Scapy.

Performs authorized ARP-based discovery on a local subnet. Designed to run
inside a QThread worker: all heavy work is off the GUI thread, and the
results are emitted as plain Python dataclasses so the GUI never has to
import scapy.

Requires root/CAP_NET_RAW privileges to send ARP packets. If privileges are
missing, the scanner falls back to a passive ICMP ping sweep using the
standard socket library so the application remains usable (with reduced
accuracy) without root.
"""
from __future__ import annotations

import ipaddress
import socket
import struct
import subprocess
import re
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from grid.core.errors import DiscoveryError
from grid.core.logging import get_logger
from grid.discovery.interfaces import NetworkInterface
from grid.discovery.mac_analysis import group_hosts_by_mac

logger = get_logger("discovery.scanner")


@dataclass
class DiscoveredHost:
    """A single host discovered on the local network."""

    ip: str
    mac: str = ""
    hostname: str = ""
    vendor: str = ""
    response_time_ms: float = 0.0
    source: str = "arp"  # arp | icmp | passive | dhcp_lease | local | router_api
    ttl: int = 0
    #: network interface the host was seen on (wlan0, eth0, ...)
    interface: str = ""
    #: hostname corroborated from DHCP lease tables (fallback only)
    lease_hostname: str = ""

    def to_dict(self) -> dict:
        return {
            "ip": self.ip,
            "mac": self.mac,
            "hostname": self.hostname,
            "vendor": self.vendor,
            "response_time_ms": self.response_time_ms,
            "source": self.source,
            "ttl": self.ttl,
            "interface": self.interface,
            "lease_hostname": self.lease_hostname,
        }


@dataclass
class ScanResult:
    """The outcome of a single scan."""

    hosts: List[DiscoveredHost] = field(default_factory=list)
    interface: str = ""
    cidr: str = ""
    duration_seconds: float = 0.0
    started_at: str = ""
    finished_at: str = ""
    error: Optional[str] = None
    success: bool = True
    #: current MACs that answered for more than one IP: {mac: [ip, ...]}
    #: (possible MAC cloning/spoofing or proxy-ARP; reported, never merged)
    duplicate_mac_groups: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "hosts": [h.to_dict() for h in self.hosts],
            "interface": self.interface,
            "cidr": self.cidr,
            "duration_seconds": self.duration_seconds,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "success": self.success,
            "duplicate_mac_groups": self.duplicate_mac_groups,
        }


class NetworkScanner:
    """Authorized local network discovery using Scapy ARP sweep."""

    def __init__(self, timeout: float = 2.0, arp_count: int = 0):
        """
        :param timeout: seconds to wait for ARP responses.
        :param arp_count: number of retries per host (0 = Scapy default).
        """
        self.timeout = timeout
        self.arp_count = arp_count
        self._scapy_available = False
        self._has_root = self._check_root()
        try:
            from scapy.all import conf  # noqa: F401
            self._scapy_available = True
            logger.info("Scapy available; root privileges: %s", self._has_root)
        except ImportError:
            logger.warning("Scapy not available; falling back to ICMP sweep")
            self._scapy_available = False

    @staticmethod
    def _check_root() -> bool:
        try:
            import os
            return os.geteuid() == 0
        except AttributeError:
            return False

    # ------------------------------------------------------------------ public
    def scan(
        self,
        interface: NetworkInterface,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> ScanResult:
        """
        Perform an ARP sweep of the interface's subnet.

        :param interface: the NetworkInterface to scan.
        :param progress_cb: optional callback(current, total, message).
        """
        from datetime import datetime

        result = ScanResult(
            interface=interface.name,
            cidr=interface.cidr,
            started_at=datetime.now().isoformat(timespec="seconds"),
        )
        if not interface.cidr:
            result.error = "Interface has no CIDR; cannot scan"
            result.success = False
            return result

        start = time.monotonic()
        try:
            hosts: List[DiscoveredHost] = []
            if self._scapy_available and self._has_root:
                logger.info("Starting ARP scan on %s (%s)", interface.name, interface.cidr)
                hosts = self._arp_scan(interface, progress_cb)
            else:
                logger.info(
                    "Starting ICMP fallback scan on %s (%s)",
                    interface.name, interface.cidr,
                )
                hosts = self._icmp_scan(interface, progress_cb)

            result.hosts = hosts
            result.duplicate_mac_groups = self._detect_duplicates(hosts)
            result.finished_at = datetime.now().isoformat(timespec="seconds")
            result.duration_seconds = round(time.monotonic() - start, 2)
            logger.info(
                "Scan complete: %d hosts in %.2fs", len(hosts), result.duration_seconds
            )
            return result
        except Exception as exc:
            result.error = str(exc)
            result.success = False
            result.finished_at = datetime.now().isoformat(timespec="seconds")
            result.duration_seconds = round(time.monotonic() - start, 2)
            logger.exception("Scan failed")
            return result

    # ------------------------------------------------------------------ duplicates
    @staticmethod
    def _detect_duplicates(hosts: List[DiscoveredHost]) -> dict:
        """Map MAC -> [IPs] for current MACs that answered for several IPs.

        The duplicate list is informational: GRID reports it (events, UI)
        and deliberately does NOT merge the devices behind it, because a
        matching current MAC alone does not prove two IPs are one device.
        """
        return group_hosts_by_mac(hosts)

    # ------------------------------------------------------------------ arp
    def _arp_scan(
        self,
        interface: NetworkInterface,
        progress_cb: Optional[Callable[[int, int, str], None]],
    ) -> List[DiscoveredHost]:
        from scapy.all import ARP, Ether, srp

        net = ipaddress.ip_network(interface.cidr, strict=False)
        # Skip network and broadcast addresses
        hosts_iter = list(net.hosts())
        total = len(hosts_iter)
        if total == 0:
            return []

        # Build one ARP request per host but send as a single batch via srp
        arp = ARP(pdst=interface.cidr)
        ether = Ether(dst="ff:ff:ff:ff:ff:ff")
        packet = ether / arp

        if progress_cb:
            progress_cb(0, total, f"Sending ARP requests to {interface.cidr}")

        try:
            answered, _unanswered = srp(
                packet, iface=interface.name, timeout=self.timeout,
                verbose=0, retry=self.arp_count,
            )
        except PermissionError as exc:
            raise DiscoveryError(
                "Permission denied sending ARP packets. Run GRID with sudo or "
                "CAP_NET_RAW capabilities.",
                cause=exc,
            ) from exc

        hosts: List[DiscoveredHost] = []
        for idx, (sent, received) in enumerate(answered, 1):
            ip = received.psrc
            mac = received.hwsrc
            rtt_ms = round((received.time - sent.sent_time) * 1000, 2) if hasattr(sent, "sent_time") else 0.0
            hosts.append(DiscoveredHost(
                ip=ip, mac=mac, response_time_ms=rtt_ms, source="arp",
                interface=interface.name,
            ))
            if progress_cb and idx % 5 == 0:
                progress_cb(idx, total, f"Received {len(hosts)} responses")

        if progress_cb:
            progress_cb(total, total, f"ARP scan complete: {len(hosts)} hosts")

        return hosts

    # ------------------------------------------------------------------ icmp fallback
    def _icmp_scan(
        self,
        interface: NetworkInterface,
        progress_cb: Optional[Callable[[int, int, str], None]],
    ) -> List[DiscoveredHost]:
        """
        Fallback ICMP sweep used when Scapy is unavailable or root is missing.

        Less accurate: cannot reliably capture MAC addresses or vendor info,
        but lets the user see live hosts.
        """
        net = ipaddress.ip_network(interface.cidr, strict=False)
        hosts: List[DiscoveredHost] = []
        targets = list(net.hosts())
        total = len(targets)
        if total == 0:
            return []

        if progress_cb:
            progress_cb(0, total, f"ICMP ping sweep of {interface.cidr}")

        # Use raw ICMP via socket (no root needed for unprivileged ICMP on Linux 3.0+)
        for idx, ip in enumerate(targets, 1):
            ip_str = str(ip)
            if self._ping(ip_str):
                # Ping causes the local kernel to resolve the LAN neighbor via ARP.
                # Read that cache rather than inventing a placeholder MAC.
                mac = self._neighbor_mac(ip_str, interface.name)
                ttl = self._ping_ttl(ip_str)
                hosts.append(DiscoveredHost(
                    ip=ip_str, mac=mac, ttl=ttl, source="icmp",
                    interface=interface.name,
                ))
            if progress_cb and idx % 8 == 0:
                progress_cb(idx, total, f"Pinged {idx}/{total} ({len(hosts)} alive)")

        if progress_cb:
            progress_cb(total, total, f"ICMP sweep complete: {len(hosts)} hosts")
        return hosts

    @staticmethod
    def _neighbor_mac(ip: str, interface: str = "") -> str:
        """Return a valid MAC for an IP from the OS neighbor/ARP cache."""
        try:
            command = ["ip", "neigh", "show", ip]
            if interface:
                command.extend(["dev", interface])
            output = subprocess.run(command, capture_output=True, text=True,
                                    timeout=1, check=False).stdout
            match = re.search(r"\blladdr\s+([0-9a-fA-F:]{17})\b", output)
            if match:
                return match.group(1).lower()
        except (OSError, subprocess.TimeoutExpired):
            pass
        # Linux /proc fallback; also useful on minimal systems without `ip`.
        try:
            with open("/proc/net/arp", "r", encoding="ascii") as fh:
                for line in fh.readlines()[1:]:
                    fields = line.split()
                    if len(fields) >= 4 and fields[0] == ip and fields[2] != "0x0":
                        mac = fields[3]
                        if re.fullmatch(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", mac):
                            return mac.lower()
        except OSError:
            pass
        return ""

    @staticmethod
    def _ping_ttl(ip: str, timeout: float = 1.0) -> int:
        """Best-effort read of the ICMP reply TTL from the system ping utility."""
        try:
            completed = subprocess.run(
                ["ping", "-n", "-c", "1", "-W", str(max(1, int(timeout))), ip],
                capture_output=True, text=True, timeout=timeout + 1, check=False,
            )
            match = re.search(r"\bttl[=|:]([0-9]+)", completed.stdout + completed.stderr, re.I)
            return int(match.group(1)) if match else 0
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return 0

    @staticmethod
    def _ping(ip: str, timeout: float = 0.5) -> bool:
        """Return True if the host responds to an ICMP echo (unprivileged)."""
        try:
            # IPPROTO_ICMP socket is unprivileged on Linux >= 3.0
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP)
            s.settimeout(timeout)
            # Build a minimal ICMP echo request
            icmp_type = 8
            icmp_code = 0
            checksum = 0
            identifier = 0x1234
            sequence = 1
            header = struct.pack("!BBHHH", icmp_type, icmp_code, checksum, identifier, sequence)
            data = b"grid-ping"
            checksum = NetworkScanner._icmp_checksum(header + data)
            header = struct.pack("!BBHHH", icmp_type, icmp_code, checksum, identifier, sequence)
            packet = header + data
            s.sendto(packet, (ip, 0))
            try:
                s.recvfrom(1024)
                s.close()
                return True
            except socket.timeout:
                s.close()
                return False
        except (PermissionError, OSError):
            return False

    @staticmethod
    def _icmp_checksum(data: bytes) -> int:
        if len(data) % 2:
            data += b"\x00"
        s = 0
        for i in range(0, len(data), 2):
            word = data[i] + (data[i + 1] << 8)
            s += word
        s = (s >> 16) + (s & 0xFFFF)
        s += s >> 16
        return (~s) & 0xFFFF
