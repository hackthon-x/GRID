"""
Local permanent MAC address detection.

When GRID runs on a machine where it has authorized local access, this
module retrieves, per network adapter:

* the CURRENT MAC address (as configured/active right now), and
* the PERMANENT (factory-assigned) MAC address, when the operating system
  exposes it through a driver-level API.

Platform strategy
-----------------
Linux   : ``ethtool -P <iface>`` (ETHTOOL_GPERMADDR, driver-reported).
          Missing ethtool or missing privileges are handled gracefully and
          reported honestly - nothing is guessed.
Windows : ``Get-NetAdapter`` for adapter metadata + current MAC, and the
          underlying ``MSFT_NetAdapter`` WMI/CIM class for the
          ``PermanentAddress`` property when the driver supports it.
macOS   : ``networksetup -listallhardwareports``. macOS does NOT expose the
          burned-in Wi-Fi address while Private Wi-Fi Address is active, so
          wireless adapters with a locally administered address are reported
          as "Not Available" and wired adapters as "Unverified" (macOS only
          exposes the active address).

Hard rules:
* never generate or guess a permanent address,
* never bypass OS security (no privilege escalation is attempted here),
* every adapter carries an honest note explaining what is known/unknown.
"""
from __future__ import annotations

import os
import platform as _platform
import re
import shutil
import socket
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional

import psutil

from grid.core.logging import get_logger
from grid.discovery.mac_analysis import (
    MAC_NOT_AVAILABLE,
    is_locally_administered,
    normalize_mac,
    VERIFICATION_UNAVAILABLE,
    VERIFICATION_UNVERIFIED,
    VERIFICATION_VERIFIED,
)

logger = get_logger("discovery.local_mac")

_PERM_ADDR_RE = re.compile(r"Permanent\s+address:\s*([0-9a-fA-F:]{17})", re.I)
_ETHTOOL_PERM_RE = re.compile(r"([0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5})")

_LINUX_VIRTUAL_PREFIXES = (
    "lo", "docker", "br-", "veth", "virbr", "tun", "tap", "veth", "wg", "nsl",
)
_MACOS_VIRTUAL_PREFIXES = (
    "lo", "bridge", "utun", "awdl", "llw", "anpi", "ap",
)


@dataclass
class LocalAdapterInfo:
    """Everything GRID knows about one local network adapter."""

    name: str = ""
    description: str = ""
    ipv4: str = ""
    ipv6: str = ""
    current_mac: str = ""            # normalized ('' when unknown)
    permanent_mac: str = ""          # normalized ('' = Not Available)
    permanent_source: str = ""       # ethtool | windows_cim | macos_networksetup
    permanent_verified: bool = False # driver-level authoritative answer
    permanent_note: str = ""         # honest explanation for the user
    is_virtual: bool = False
    is_wireless: bool = False
    is_up: bool = False
    supported: bool = True           # platform exposes reliable info at all
    error: str = ""

    @property
    def permanent_display(self) -> str:
        return self.permanent_mac if self.permanent_mac else MAC_NOT_AVAILABLE

    def is_loopback(self) -> bool:
        return self.name.lower() in ("lo", "loopback")

    @property
    def verification(self) -> str:
        if self.permanent_mac and self.permanent_verified:
            return VERIFICATION_VERIFIED
        if self.permanent_mac:
            return VERIFICATION_UNVERIFIED
        return VERIFICATION_UNAVAILABLE

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "ipv4": self.ipv4,
            "current_mac": self.current_mac,
            "permanent_mac": self.permanent_mac,
            "permanent_mac_display": self.permanent_display,
            "permanent_source": self.permanent_source,
            "permanent_verified": self.permanent_verified,
            "permanent_note": self.permanent_note,
            "verification": self.verification,
            "is_virtual": self.is_virtual,
            "is_wireless": self.is_wireless,
            "is_up": self.is_up,
            "supported": self.supported,
            "error": self.error,
        }


class LocalMacDetector:
    """Detect current + permanent MAC addresses of the local machine."""

    def __init__(self, platform_name: str = ""):
        self._platform = (platform_name or _platform.system() or "Linux").lower()

    # ------------------------------------------------------------------ api
    def detect(self, include_virtual: bool = True) -> List[LocalAdapterInfo]:
        """Detect all local adapters. Never raises for individual adapters."""
        try:
            if self._platform.startswith("linux"):
                adapters = self._detect_linux()
            elif self._platform.startswith("windows") or self._platform == "win32":
                adapters = self._detect_windows()
            elif self._platform.startswith("darwin"):
                adapters = self._detect_macos()
            else:
                adapters = self._detect_unsupported()
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Local MAC detection failed")
            adapters = [LocalAdapterInfo(
                name="unknown", supported=False,
                error=f"Local adapter detection failed: {exc}",
            )]

        if not include_virtual:
            adapters = [a for a in adapters if not a.is_virtual and not a.is_loopback()]
        return adapters

    # ------------------------------------------------------------ psutil base
    def _base_adapters(self) -> List[LocalAdapterInfo]:
        """Common psutil-based adapter enumeration for all platforms."""
        infos: List[LocalAdapterInfo] = []
        addrs_by_name = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        for name, addr_list in addrs_by_name.items():
            info = LocalAdapterInfo(name=name)
            stat = stats.get(name)
            if stat is not None:
                info.is_up = bool(stat.isup)
            for addr in addr_list:
                family = getattr(addr, "family", None)
                if family == socket.AF_INET:
                    info.ipv4 = addr.address
                elif family == socket.AF_INET6:
                    info.ipv6 = addr.address.split("%")[0]
                elif family in (psutil.AF_LINK,) or (
                    hasattr(psutil, "AF_LINK") and family == psutil.AF_LINK
                ):
                    info.current_mac = normalize_mac(addr.address)
            infos.append(info)
        return infos

    # ------------------------------------------------------------------ linux
    def _detect_linux(self) -> List[LocalAdapterInfo]:
        adapters = self._base_adapters()
        ethtool = shutil.which("ethtool")
        for info in adapters:
            info.is_wireless = os.path.isdir(f"/sys/class/net/{info.name}/wireless") or \
                info.name.lower().startswith(("wl",))
            phys = os.path.isdir(f"/sys/class/net/{info.name}/device")
            info.is_virtual = not phys and not info.is_loopback()

            if info.is_loopback():
                info.supported = False
                info.permanent_note = "Loopback interface has no MAC address."
                continue
            if not ethtool:
                info.supported = False
                info.permanent_note = (
                    "ethtool is not installed - permanent address cannot be "
                    "read. Install ethtool and rescan."
                )
                info.error = "ethtool not found"
                continue

            rc, out, err = self._run(["ethtool", "-P", info.name], timeout=3)
            if rc != 0:
                if "Permission denied" in (err or "") or rc == 1:
                    info.permanent_note = (
                        "ethtool could not read the permanent address for this "
                        "adapter (driver or permission restriction). Reported "
                        "as Not Available."
                    )
                else:
                    info.permanent_note = (
                        "This adapter does not expose a permanent address "
                        "(common for virtual interfaces). Reported as Not "
                        "Available."
                    )
                info.error = (err or out or f"ethtool exit {rc}").strip()[:120]
                continue

            match = _PERM_ADDR_RE.search(out or "")
            if match:
                permanent = normalize_mac(match.group(1))
                if permanent:
                    info.permanent_mac = permanent
                    info.permanent_source = "ethtool"
                    info.permanent_verified = True
                    info.permanent_note = (
                        "Read from the network driver via ethtool "
                        "(ETHTOOL_GPERMADDR)."
                    )
                    continue
            info.permanent_note = (
                "ethtool returned no permanent address for this adapter. "
                "Reported as Not Available."
            )
        return adapters

    # ---------------------------------------------------------------- windows
    def _detect_windows(self) -> List[LocalAdapterInfo]:
        adapters = self._base_adapters()
        ps_script = (
            "$ErrorActionPreference='SilentlyContinue';"
            "$a = Get-NetAdapter -IncludeHidden | Select-Object Name,"
            "InterfaceDescription,MacAddress,Status,Virtual |"
            " ConvertTo-Json -Compress -Depth 3;"
            "$p = Get-CimInstance -Namespace root/standardcimv2 "
            "-ClassName MSFT_NetAdapter | Select-Object Name,PermanentAddress |"
            " ConvertTo-Json -Compress -Depth 3;"
            "ConvertTo-Json -InputObject @{adapters=$a; permanent=$p} "
            "-Compress -Depth 4"
        )
        rc, out, err = self._run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=25,
        )
        adapter_meta: dict = {}
        permanent_by_name: dict = {}
        if rc == 0 and out.strip():
            import json
            try:
                payload = json.loads(out)
                raw_adapters = payload.get("adapters") or []
                if isinstance(raw_adapters, dict):
                    raw_adapters = [raw_adapters]
                for item in raw_adapters:
                    adapter_meta[str(item.get("Name", "")).lower()] = item
                raw_perm = payload.get("permanent") or []
                if isinstance(raw_perm, dict):
                    raw_perm = [raw_perm]
                for item in raw_perm:
                    permanent_by_name[str(item.get("Name", "")).lower()] = \
                        item.get("PermanentAddress")
            except (ValueError, AttributeError, TypeError) as exc:
                logger.warning("Windows adapter JSON parse failed: %s", exc)
        else:
            logger.warning(
                "PowerShell Get-NetAdapter query failed (rc=%s): %s",
                rc, (err or out or "")[:200],
            )

        for info in adapters:
            meta = adapter_meta.get(info.name.lower(), {})
            info.description = str(meta.get("InterfaceDescription", "")) or info.description
            if info.name.lower() == "lo":
                info.supported = False
                continue
            virtual_flag = meta.get("Virtual")
            info.is_virtual = bool(virtual_flag) if virtual_flag is not None else \
                info.name.lower().startswith(("veth", "docker", "hyper-v", "loopback"))
            info.is_wireless = "wi-fi" in info.description.lower() or \
                "wireless" in info.description.lower() or "802.11" in info.description.lower()

            # Current MAC from Get-NetAdapter (more reliable formatting source)
            current_raw = str(meta.get("MacAddress", "") or "")
            current = normalize_mac(current_raw)
            if current:
                info.current_mac = current

            perm_raw = permanent_by_name.get(info.name.lower())
            permanent = self._parse_windows_permanent(perm_raw)
            if permanent:
                info.permanent_mac = permanent
                info.permanent_source = "windows_cim (MSFT_NetAdapter.PermanentAddress)"
                info.permanent_verified = True
                info.permanent_note = (
                    "Reported by the adapter driver via the MSFT_NetAdapter "
                    "PermanentAddress property."
                )
            else:
                info.permanent_note = (
                    "The adapter driver does not expose a PermanentAddress "
                    "value. Reported as Not Available."
                )
        return adapters

    @staticmethod
    def _parse_windows_permanent(raw) -> str:
        """Normalize the many shapes PermanentAddress can take."""
        if raw in (None, "", "null"):
            return ""
        if isinstance(raw, (list, tuple)):
            try:
                if len(raw) == 6 and all(isinstance(b, int) for b in raw):
                    return normalize_mac(":".join(f"{b:02x}" for b in raw))
            except (TypeError, ValueError):
                return ""
            return ""
        return normalize_mac(str(raw))

    # ------------------------------------------------------------------ macos
    def _detect_macos(self) -> List[LocalAdapterInfo]:
        adapters = self._base_adapters()
        rc, out, err = self._run(
            ["networksetup", "-listallhardwareports"], timeout=10,
        )
        port_map: dict = {}
        if rc == 0 and out:
            current_device = None
            for line in out.splitlines():
                line = line.strip()
                if line.startswith("Hardware Port:"):
                    current_device = {"port": line.split(":", 1)[1].strip()}
                elif line.startswith("Device:") and current_device:
                    current_device["device"] = line.split(":", 1)[1].strip()
                elif line.startswith("Ethernet Address:") and current_device:
                    current_device["mac"] = line.split(":", 1)[1].strip()
                    port_map[current_device.get("device", "")] = current_device
                    current_device = None

        for info in adapters:
            meta = port_map.get(info.name, {})
            info.description = meta.get("port", "") or info.description
            if info.name.lower().startswith(_MACOS_VIRTUAL_PREFIXES) or \
                    info.name.startswith(("bridge", "utun", "awdl", "llw", "anpi")):
                info.is_virtual = True
            if info.name.lower() == "lo":
                info.supported = False
                continue
            info.is_wireless = "wi-fi" in info.description.lower()

            meta_mac = normalize_mac(meta.get("mac", ""))
            if meta_mac:
                info.current_mac = meta_mac

            if not info.current_mac:
                info.supported = False
                info.permanent_note = "No hardware address exposed for this interface."
                continue

            if is_locally_administered(info.current_mac):
                # Private Wi-Fi Address / randomized address active. macOS
                # does not expose the burned-in address through public APIs.
                info.permanent_note = (
                    "The active address is locally administered (Private/"
                    "randomized MAC active). macOS does not expose the "
                    "hardware address through supported APIs. Reported as "
                    "Not Available."
                )
            else:
                info.permanent_mac = info.current_mac
                info.permanent_source = "macos_networksetup"
                info.permanent_verified = False
                info.permanent_note = (
                    "macOS only exposes the active hardware address. It is "
                    "globally administered and reported as the permanent "
                    "address, but cannot be independently verified as "
                    "factory-assigned (Unverified)."
                )
        return adapters

    # ------------------------------------------------------------- unsupported
    def _detect_unsupported(self) -> List[LocalAdapterInfo]:
        adapters = self._base_adapters()
        for info in adapters:
            info.supported = False
            info.permanent_note = (
                f"Permanent MAC detection is not supported on platform "
                f"'{self._platform}'. Reported as Not Available."
            )
        return adapters

    # ------------------------------------------------------------------ util
    @staticmethod
    def _run(command: List[str], timeout: float) -> tuple:
        """Run a subprocess defensively; never raise on missing binaries."""
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True,
                timeout=timeout, check=False,
            )
            return completed.returncode, completed.stdout or "", completed.stderr or ""
        except FileNotFoundError:
            return 127, "", "executable not found"
        except PermissionError as exc:
            return 126, "", f"Permission denied: {exc}"
        except subprocess.TimeoutExpired:
            return 124, "", "timeout"

    # ------------------------------------------------------------- lookup api
    def info_for_ip(self, ip: str, adapters: Optional[List[LocalAdapterInfo]] = None) -> Optional[LocalAdapterInfo]:
        for info in (adapters if adapters is not None else self.detect()):
            if info.ipv4 == ip:
                return info
        return None

    def info_for_mac(self, mac: str, adapters: Optional[List[LocalAdapterInfo]] = None) -> Optional[LocalAdapterInfo]:
        norm = normalize_mac(mac)
        for info in (adapters if adapters is not None else self.detect()):
            if info.current_mac and info.current_mac == norm:
                return info
        return None
