"""
Intelligence Engine.

Combines the hostname resolver, manufacturer lookup, classifier, and OS
detector into a single pipeline that turns a DiscoveredHost into a fully
enriched Device. Designed to be called from a worker thread.
"""
from __future__ import annotations

from typing import Optional

from grid.core.logging import get_logger
from grid.database.models import Device
from grid.discovery.scanner import DiscoveredHost
from grid.intelligence.classifier import DeviceClassifier
from grid.intelligence.hostname import HostnameResolver
from grid.intelligence.manufacturer import ManufacturerLookup
from grid.intelligence.os_detect import OSDetector

logger = get_logger("intelligence.engine")


class IntelligenceEngine:
    """Orchestrates enrichment of a discovered host."""

    def __init__(
        self,
        hostname_resolver: Optional[HostnameResolver] = None,
        manufacturer_lookup: Optional[ManufacturerLookup] = None,
        classifier: Optional[DeviceClassifier] = None,
        os_detector: Optional[OSDetector] = None,
    ):
        self.hostname_resolver = hostname_resolver or HostnameResolver()
        self.manufacturer_lookup = manufacturer_lookup or ManufacturerLookup()
        self.classifier = classifier or DeviceClassifier()
        self.os_detector = os_detector or OSDetector()

    def enrich(self, host: DiscoveredHost, gateway_ip: str = "") -> Device:
        """
        Convert a DiscoveredHost into a Device with all available intelligence.

        :param host: the discovered host.
        :param gateway_ip: the gateway IP, used to mark the device as a router.
        """
        # Manufacturer
        vendor = self.manufacturer_lookup.lookup(host.mac) if host.mac else ""
        if host.vendor:
            vendor = host.vendor

        # Hostname
        hostname = host.hostname
        if not hostname:
            hostname = self.hostname_resolver.resolve(host.ip) or ""

        # Classify
        device_type = self.classifier.classify(hostname, vendor, host.mac)

        # If this IP is the gateway, classify as Router regardless
        if gateway_ip and host.ip == gateway_ip:
            device_type = "Router"

        # OS estimation
        os_guess = self.os_detector.estimate(hostname, vendor, device_type, ttl=host.ttl)

        return Device(
            mac=host.mac or self._synth_mac(host.ip),
            ip=host.ip,
            hostname=hostname,
            vendor=vendor,
            device_type=device_type,
            os_guess=os_guess,
            is_trusted=False,
            is_online=True,
        )

    def enrich_many(self, hosts: list, gateway_ip: str = "") -> list:
        """Enrich a list of discovered hosts. Returns Device instances."""
        devices = []
        for host in hosts:
            try:
                devices.append(self.enrich(host, gateway_ip=gateway_ip))
            except Exception:  # pragma: no cover
                logger.exception("Failed to enrich host %s", getattr(host, "ip", "?"))
        return devices

    @staticmethod
    def _synth_mac(ip: str) -> str:
        """Generate a deterministic placeholder MAC when one is unavailable."""
        parts = ip.split(".")
        if len(parts) != 4:
            return "00:00:00:00:00:00"
        try:
            b = [int(p) for p in parts]
        except ValueError:
            return "00:00:00:00:00:00"
        # Locally-administered MAC derived from IP
        return f"02:00:{b[0]:02x}:{b[1]:02x}:{b[2]:02x}:{b[3]:02x}"
