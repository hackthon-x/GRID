"""
Intelligence Engine.

Combines the hostname resolver, manufacturer lookup, classifier, OS detector,
and the dual MAC address analyzer into a single pipeline that turns a
DiscoveredHost into a fully enriched Device. Designed to be called from a
worker thread.

Dual MAC handling (GRID 1.1.0):
* The observed network MAC is stored as ``current_mac`` and classified
  (Permanent / Randomized suspected / Locally Administered / Unverified /
  Unknown) without ever fabricating data.
* Hosts whose MAC was never observed get the honest identity key
  ``unavailable:<ip>`` and report "Not Available" - GRID 1.0.1 used to
  generate a placeholder ``02:00:<ip>`` MAC and display it as if it were
  hardware MAC, which violated the honesty policy and has been removed.
* Permanent MAC information is NEVER derived from ARP, DHCP, DNS or OUI
  lookups; it is attached only by authorized local detection
  (grid.discovery.local_mac) or explicitly exposing management APIs
  (grid.discovery.remote_sources).
"""
from __future__ import annotations

from typing import List, Optional

from grid.core.logging import get_logger
from grid.database.models import Device
from grid.discovery.local_mac import LocalAdapterInfo, LocalMacDetector
from grid.discovery.mac_analysis import (
    MAC_NOT_AVAILABLE,
    MAC_TYPE_UNKNOWN,
    MacClassifier,
    identity_key_for_ip,
    is_identity_key,
    is_identity_placeholder,
    normalize_mac,
    ip_for_identity_key,
)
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
        mac_classifier: Optional[MacClassifier] = None,
    ):
        self.hostname_resolver = hostname_resolver or HostnameResolver()
        self.manufacturer_lookup = manufacturer_lookup or ManufacturerLookup()
        self.classifier = classifier or DeviceClassifier()
        self.os_detector = os_detector or OSDetector()
        # MAC classification uses the same manufacturer DB as device vendor
        # lookup so OUI evidence is consistent across the application.
        self.mac_classifier = mac_classifier or MacClassifier(
            manufacturer_lookup=self.manufacturer_lookup,
        )

    # ------------------------------------------------------------------ enrich
    def enrich(
        self,
        host: DiscoveredHost,
        gateway_ip: str = "",
        local_adapters: Optional[List[LocalAdapterInfo]] = None,
    ) -> Device:
        """
        Convert a DiscoveredHost into a Device with all available intelligence.

        :param host: the discovered host. May carry ``permanent_from_api``
            (dict with mac/source/verified) attached by the enrichment
            pipeline when an authorized management API explicitly exposed a
            permanent MAC for this exact address.
        :param gateway_ip: the gateway IP, used to mark the device as a router.
        :param local_adapters: local adapters detected by LocalMacDetector;
            when the host IS this machine, its verified permanent MAC is
            attached (authorized local access only).
        """
        # ------------------------------------------------------- current MAC
        observed_mac = normalize_mac(host.mac or "")
        mac_observed = bool(observed_mac)
        current_mac = observed_mac

        # ------------------------------------------------------- manufacturer
        vendor = ""
        if mac_observed:
            vendor = self.manufacturer_lookup.lookup(current_mac) or ""
        if host.vendor:
            vendor = host.vendor

        # ---------------------------------------------------------- hostname
        hostname = host.hostname
        if not hostname and host.lease_hostname:
            hostname = host.lease_hostname
        if not hostname:
            hostname = self.hostname_resolver.resolve(host.ip) or ""

        # -------------------------------------------------------- classify
        device_type = self.classifier.classify(hostname, vendor, current_mac)

        # If this IP is the gateway, classify as Router regardless
        if gateway_ip and host.ip == gateway_ip:
            device_type = "Router"

        # OS estimation
        os_guess = self.os_detector.estimate(hostname, vendor, device_type, ttl=host.ttl)

        # ------------------------------------------------------ permanent MAC
        # Authorized sources only. The engine itself NEVER invents one.
        permanent_mac = ""
        permanent_source = ""
        permanent_verified = False
        adapter = self._matching_local_adapter(host, current_mac, local_adapters)
        api_perm = getattr(host, "permanent_from_api", None)
        if adapter is not None and adapter.permanent_mac:
            permanent_mac = adapter.permanent_mac
            permanent_source = adapter.permanent_source
            permanent_verified = adapter.permanent_verified
        elif api_perm and api_perm.get("mac"):
            # Explicitly exposed by an authorized management API for this
            # exact MAC - trusted only when the source is marked trusted.
            permanent_mac = normalize_mac(api_perm["mac"])
            permanent_source = api_perm.get("source", "router_api")
            permanent_verified = bool(api_perm.get("verified", False))

        # MAC type + verification come from the analyzer; no guessing.
        from grid.discovery.mac_analysis import (
            VERIFICATION_UNAVAILABLE,
            VERIFICATION_UNVERIFIED,
            VERIFICATION_VERIFIED,
        )
        verification = VERIFICATION_UNAVAILABLE
        if permanent_mac and permanent_verified:
            verification = VERIFICATION_VERIFIED
        elif permanent_mac:
            verification = VERIFICATION_UNVERIFIED
        mac_type, _ = self.mac_classifier.classify_current(
            current_mac, permanent_mac, permanent_verified,
        )

        # Identity: the observed MAC when real, otherwise the honest
        # 'unavailable:<ip>' placeholder key (displayed as "Not Available").
        identity = current_mac if mac_observed else identity_key_for_ip(host.ip)

        return Device(
            mac=identity,
            ip=host.ip,
            hostname=hostname,
            vendor=vendor,
            device_type=device_type,
            os_guess=os_guess,
            is_trusted=False,
            is_online=True,
            current_mac=current_mac,
            permanent_mac=permanent_mac,
            mac_type=mac_type if mac_observed else MAC_TYPE_UNKNOWN,
            permanent_mac_source=permanent_source,
            permanent_mac_verified=permanent_verified,
            mac_observed=mac_observed,
            detection_method=host.source or "arp",
            network_interface=host.interface or "",
        )

    def enrich_many(
        self,
        hosts: list,
        gateway_ip: str = "",
        local_adapters: Optional[List[LocalAdapterInfo]] = None,
    ) -> list:
        """Enrich a list of discovered hosts. Returns Device instances."""
        devices = []
        for host in hosts:
            try:
                devices.append(
                    self.enrich(host, gateway_ip=gateway_ip, local_adapters=local_adapters)
                )
            except Exception:  # pragma: no cover
                logger.exception("Failed to enrich host %s", getattr(host, "ip", "?"))
        return devices

    # ------------------------------------------------------------- internals
    @staticmethod
    def _matching_local_adapter(
        host: DiscoveredHost,
        current_mac: str,
        local_adapters: Optional[List[LocalAdapterInfo]],
    ) -> Optional[LocalAdapterInfo]:
        """Return the local adapter matching this host, when the host is us.

        Matching requires BOTH the IP and (when available) the MAC to match,
        so a foreign device can never inherit this machine's permanent MAC.
        """
        if not local_adapters:
            return None
        for adapter in local_adapters:
            if adapter.ipv4 and adapter.ipv4 == host.ip:
                if current_mac and adapter.current_mac and adapter.current_mac != current_mac:
                    return None  # same IP, different MAC: not this adapter
                return adapter
        return None
