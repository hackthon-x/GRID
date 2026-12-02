"""
Network interface detection.

Uses psutil and the standard socket/ipaddress modules to enumerate the
host's network interfaces, their addresses, netmasks, and gateways. This
module never performs packet capture and works without elevated privileges.
"""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass, field
from typing import List, Optional

import psutil

from grid.core.logging import get_logger

logger = get_logger("discovery.interfaces")


@dataclass
class NetworkInterface:
    """A single host network interface."""

    name: str
    ipv4: str = ""
    ipv6: str = ""
    mac: str = ""
    netmask: str = ""
    cidr: str = ""
    broadcast: str = ""
    is_up: bool = False
    is_loopback: bool = False
    is_wireless: bool = False
    gateway: str = ""
    family: str = "ethernet"

    @property
    def display_ip(self) -> str:
        return self.ipv4 or self.ipv6 or "—"

    @property
    def is_virtual(self) -> bool:
        """True when the interface name marks it as virtual/loopback.

        GRID supports scanning on physical AND virtual adapters; this flag
        only informs the UI and default filtering.
        """
        return InterfaceDetector._is_virtual(self.name)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "ipv4": self.ipv4,
            "ipv6": self.ipv6,
            "mac": self.mac,
            "netmask": self.netmask,
            "cidr": self.cidr,
            "broadcast": self.broadcast,
            "is_up": self.is_up,
            "is_loopback": self.is_loopback,
            "is_wireless": self.is_wireless,
            "is_virtual": self.is_virtual,
            "gateway": self.gateway,
            "family": self.family,
        }


class InterfaceDetector:
    """Detect and enumerate local network interfaces."""

    # Names that should be treated as virtual/loopback and excluded by default
    _IGNORE_PREFIXES = ("lo", "docker", "br-", "veth", "virbr", "tun", "tap")

    def __init__(self, include_virtual: bool = False):
        self.include_virtual = include_virtual

    def list_interfaces(self) -> List[NetworkInterface]:
        """Return all (or all non-virtual) network interfaces."""
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        gateways = self._get_gateways()

        result: List[NetworkInterface] = []
        for name, addr_list in addrs.items():
            if not self.include_virtual and self._is_virtual(name):
                continue
            stats_info = stats.get(name)
            if stats_info is None:
                continue

            iface = NetworkInterface(
                name=name,
                is_up=stats_info.isup,
                is_loopback=name.lower() == "lo",
                is_wireless=self._looks_wireless(name),
                family=self._infer_family(name),
            )

            for addr in addr_list:
                family = addr.family
                if family == socket.AF_INET:
                    iface.ipv4 = addr.address
                    iface.netmask = addr.netmask
                    iface.broadcast = addr.broadcast or ""
                elif family == socket.AF_INET6:
                    iface.ipv6 = addr.address
                elif family == psutil.AF_LINK if hasattr(psutil, "AF_LINK") else -1:
                    iface.mac = addr.address

            # Compute CIDR
            if iface.ipv4 and iface.netmask:
                try:
                    net = ipaddress.ip_network(
                        f"{iface.ipv4}/{iface.netmask}", strict=False
                    )
                    iface.cidr = str(net)
                except ValueError:
                    pass

            iface.gateway = gateways.get(name, "")
            if iface.ipv4 or iface.ipv6:
                result.append(iface)

        return result

    def get_default_interface(self) -> Optional[NetworkInterface]:
        """Return the interface most likely to be the primary one."""
        ifaces = self.list_interfaces()
        # Prefer the first non-loopback up interface with an IPv4 and a gateway
        for iface in ifaces:
            if (
                iface.is_up
                and not iface.is_loopback
                and iface.ipv4
                and iface.gateway
            ):
                return iface
        # Fall back to first up non-loopback interface with an IPv4
        for iface in ifaces:
            if iface.is_up and not iface.is_loopback and iface.ipv4:
                return iface
        # Last resort: first available
        return ifaces[0] if ifaces else None

    def get_interface(self, name: str) -> Optional[NetworkInterface]:
        for iface in self.list_interfaces():
            if iface.name == name:
                return iface
        return None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _get_gateways() -> dict:
        try:
            gws = psutil.net_if_addrs()  # not the right call
        except Exception:  # pragma: no cover - defensive
            pass
        # Use a more reliable method: read /proc/net/route on Linux
        try:
            with open("/proc/net/route", "r", encoding="ascii") as fh:
                lines = fh.readlines()[1:]
            gateway_by_iface: dict = {}
            for line in lines:
                parts = line.strip().split()
                if len(parts) < 3:
                    continue
                iface_name = parts[0]
                gw_hex = parts[2]
                flags = parts[3] if len(parts) > 3 else "0"
                # Gateway is the entry with flag 0x0002 (RTF_GATEWAY)
                if gw_hex != "00000000" and int(flags, 16) & 0x0002:
                    # hex is in little-endian byte order
                    gw_bytes = bytes.fromhex(gw_hex)
                    ip = ".".join(str(b) for b in reversed(gw_bytes))
                    gateway_by_iface[iface_name] = ip
            return gateway_by_iface
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _is_virtual(name: str) -> bool:
        lower = name.lower()
        return any(lower.startswith(p) for p in InterfaceDetector._IGNORE_PREFIXES)

    @staticmethod
    def _looks_wireless(name: str) -> bool:
        lower = name.lower()
        if lower.startswith(("wl", "wlan", "wlp")):
            return True
        # Check /sys/class/net/<name>/wireless existence
        import os
        return os.path.exists(f"/sys/class/net/{name}/wireless")

    @staticmethod
    def _infer_family(name: str) -> str:
        lower = name.lower()
        if lower.startswith(("en", "eth", "enp", "eno")):
            return "ethernet"
        if lower.startswith(("wl", "wlan", "wlp")):
            return "wireless"
        if lower.startswith(("ppp",)):
            return "ppp"
        return "other"
