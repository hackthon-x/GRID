"""Network Discovery Engine: local network discovery, ARP, interface detection,
dual MAC address detection (current vs permanent), DHCP lease corroboration,
and authorized remote management sources."""

from grid.discovery.interfaces import InterfaceDetector, NetworkInterface
from grid.discovery.scanner import NetworkScanner, ScanResult, DiscoveredHost
from grid.discovery.mac_analysis import (
    MacClassifier,
    MacVerdict,
    normalize_mac,
    MAC_NOT_AVAILABLE,
    MAC_NOT_OBSERVED,
)
from grid.discovery.local_mac import LocalMacDetector, LocalAdapterInfo
from grid.discovery.dhcp_leases import LeaseRecord, read_leases
from grid.discovery.remote_sources import RouterAPIClient, RemoteClientInfo

__all__ = [
    "InterfaceDetector",
    "NetworkInterface",
    "NetworkScanner",
    "ScanResult",
    "DiscoveredHost",
    "MacClassifier",
    "MacVerdict",
    "normalize_mac",
    "MAC_NOT_AVAILABLE",
    "MAC_NOT_OBSERVED",
    "LocalMacDetector",
    "LocalAdapterInfo",
    "LeaseRecord",
    "read_leases",
    "RouterAPIClient",
    "RemoteClientInfo",
]
