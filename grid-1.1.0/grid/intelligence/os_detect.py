"""
Operating system estimation.

Performs passive OS fingerprinting using cheap heuristics: hostname patterns,
vendor information, MAC OUI behavior, and TTL guesses. This is intentionally
best-effort and never performs active OS fingerprinting (nmap-style).
"""
from __future__ import annotations

from grid.core.logging import get_logger
from grid.database.models import Device

logger = get_logger("intelligence.os_detect")


# Hostname substrings -> likely OS
_HOSTNAME_OS = [
    (("android-",), "Android"),
    (("iphone", "ipad", "ipod"), "iOS / iPadOS"),
    (("macbook", "imac", "macmini", "macbookpro", "macbookair"), "macOS"),
    (("raspberrypi", "raspberry", "dietpi"), "Linux (Raspbian)"),
    (("ubuntu", "debian", "fedora", "arch", "centos", "kali"), "Linux"),
    (("windows-", "win-", "desktop-", "pc-"), "Windows"),
    (("synology",), "DSM (Synology Linux)"),
    (("qnap",), "QTS (QNAP Linux)"),
    (("airport",), "AirPort Firmware"),
    (("kindle-",), "Kindle Firmware"),
]

# Vendor substrings -> likely OS family (when hostname is empty)
_VENDOR_OS = [
    (("apple",), "Apple OS"),
    (("samsung electronics", "xiaomi", "huawei", "oppo", "oneplus", "motorola"), "Android"),
    (("microsoft",), "Windows"),
    (("raspberry pi",), "Linux (Raspbian)"),
    (("vmware", "oracle virtualbox", "qemu", "parallels"), "Linux/Windows (VM)"),
    (("cisco",), "Cisco IOS"),
    (("synology",), "DSM (Synology Linux)"),
    (("qnap",), "QTS (QNAP Linux)"),
    (("espressif", "tuya"), "Embedded (RTOS)"),
    (("canon", "epson", "brother", "xerox"), "Embedded (Printer)"),
    (("netgear", "tp-link", "linksys", "asus"), "Router Firmware"),
    (("super micro",), "Linux/BMC"),
]


class OSDetector:
    """Passive OS estimator."""

    def estimate(self, hostname: str = "", vendor: str = "", device_type: str = "", ttl: int = 0) -> str:
        hostname_l = (hostname or "").lower()
        vendor_l = (vendor or "").lower()

        for keywords, os_guess in _HOSTNAME_OS:
            for kw in keywords:
                if kw in hostname_l:
                    return os_guess

        for keywords, os_guess in _VENDOR_OS:
            for kw in keywords:
                if kw in vendor_l:
                    return os_guess

        # TTL is a weak but useful fallback when names and vendor data are absent.
        # Typical initial TTLs: 64 (Unix-like), 128 (Windows), 255 (network gear).
        if ttl:
            if ttl <= 64:
                return "Linux / Unix / Android (TTL estimate)"
            if ttl <= 128:
                return "Windows (TTL estimate)"
            return "Network device / embedded OS (TTL estimate)"
        # Last-resort heuristics
        if device_type == "Phone":
            return "Android / iOS"
        if device_type == "Router":
            return "Router Firmware"
        if device_type == "Printer":
            return "Embedded (Printer)"
        if device_type == "Smart TV":
            return "Smart TV OS"
        if device_type == "IoT Device":
            return "Embedded (RTOS)"
        if device_type == "Virtual Machine":
            return "Linux / Windows (Guest)"
        if device_type == "Single-board PC":
            return "Linux (ARM)"
        if device_type == "NAS":
            return "Linux (NAS)"
        if device_type == "Server":
            return "Linux / Windows Server"

        return "Unknown"

    def estimate_device(self, device: Device) -> str:
        guess = self.estimate(device.hostname, device.vendor, device.device_type)
        device.os_guess = guess
        return guess
