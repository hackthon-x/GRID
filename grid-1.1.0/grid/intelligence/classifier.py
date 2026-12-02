"""
Device classification.

Combines MAC vendor, hostname, and OUI heuristics to assign a human-friendly
device type (Phone, Laptop, Router, IoT, Printer, etc.). Pure logic — no
network calls.
"""
from __future__ import annotations

from typing import Optional

from grid.core.logging import get_logger
from grid.database.models import Device

logger = get_logger("intelligence.classifier")


# Keyword -> device type, checked against hostname and vendor strings.
_KEYWORD_MAP = [
    # (keywords, device_type)
    (("iphone", "ipad", "android", "samsung-sm", "pixel", "oneplus", "redmi"), "Phone"),
    (("macbook", "imac", "macmini", "macbookpro", "macbookair"), "Laptop"),
    (("galaxy-tab", "ipad", "tablet"), "Tablet"),
    (("router", "gateway", "livebox", "fritzbox", "technicolor", "arris", "modem"), "Router"),
    (("switch", "cisco"), "Switch"),
    (("raspberry", "rpi", "banana-pi", "odroid"), "Single-board PC"),
    (("synology", "qnap", "nas", "mycloud", "wdmycloud"), "NAS"),
    (("printer", "laserjet", "deskjet", "canon", "epson", "brother", "xerox"), "Printer"),
    (("tv", "smart-tv", "roku", "firetv", "appletv", "chromecast", "shield", "vizio"), "Smart TV"),
    (("echo", "alexa", "google-home", "nest", "homepod"), "Smart Speaker"),
    (("camera", "ipcam", "hikvision", "dahua", "foscam", "axis"), "IP Camera"),
    (("hue", "philips-hue", "ikea", "tuya", "smart-plug", "smart-bulb"), "IoT Light"),
    (("thermostat", "ecobee", "nest-thermostat"), "Thermostat"),
    (("sonos", "speaker"), "Speaker"),
    (("playstation", "xbox", "nintendo", "switch"), "Game Console"),
    (("windows", "win-", "pc-", "desktop"), "Desktop"),
    (("laptop", "notebook", "thinkpad", "latitude", "elitebook", "probook"), "Laptop"),
    (("vmware", "virtualbox", "kvm", "qemu", "xen", "hyper-v"), "Virtual Machine"),
    (("airport", "airport-extreme"), "Wireless AP"),
    (("drone", "parrot", "dji"), "Drone"),
    (("kindle", "kobo"), "E-reader"),
    (("watch", "gear", "fitbit", "garmin"), "Wearable"),
]

# Vendor substring -> device type (when hostname is empty)
_VENDOR_MAP = [
    (("apple", "samsung electronics", "xiaomi", "huawei", "oppo", "oneplus", "motorola"), "Phone"),
    (("dell", "hp", "lenovo", "asus", "acer", "msi"), "Laptop"),
    (("raspberry pi", "banana pro"), "Single-board PC"),
    (("synology", "qnap", "western digital"), "NAS"),
    (("canon", "epson", "brother", "xerox"), "Printer"),
    (("cisco", "tp-link", "netgear", "linksys", "asus"), "Router"),
    (("espressif", "tuya"), "IoT Device"),
    (("vmware", "oracle virtualbox", "qemu", "parallels"), "Virtual Machine"),
    (("super micro",), "Server"),
    (("microsoft",), "Desktop"),
]


class DeviceClassifier:
    """Classify a device based on hostname and vendor heuristics."""

    def classify(self, hostname: str = "", vendor: str = "", mac: str = "") -> str:
        hostname_l = (hostname or "").lower()
        vendor_l = (vendor or "").lower()

        # First try hostname keywords
        for keywords, dtype in _KEYWORD_MAP:
            for kw in keywords:
                if kw in hostname_l:
                    return dtype

        # Then vendor keywords
        for keywords, dtype in _VENDOR_MAP:
            for kw in keywords:
                if kw in vendor_l:
                    return dtype

        # If hostname looks like a generic OS hostname
        if hostname_l and any(x in hostname_l for x in ("android", "iphone")):
            return "Phone"

        # NOTE (GRID 1.1.0): a locally administered MAC no longer maps to
        # "Virtual Machine". The U/L bit alone only says the address was not
        # burned in by an IEEE-registered vendor - it can be a randomized
        # anti-tracking address, a virtual NIC, or a manually configured
        # address. That signal is carried by devices.mac_type instead, so
        # the device-type classifier no longer guesses from it.

        return "Unknown"

    def classify_device(self, device: Device) -> str:
        """Classify an existing Device in place and return the type."""
        dtype = self.classify(device.hostname, device.vendor, device.mac)
        device.device_type = dtype
        return dtype
