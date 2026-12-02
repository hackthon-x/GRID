"""
Authorized remote management sources.

GRID may retrieve permanent MAC information for REMOTE devices only through
authorized device APIs or management interfaces that EXPLICITLY expose it.
This module implements a conservative client for such interfaces:

* The source is disabled by default and must be enabled in Settings.
* Credentials are never stored in the GRID config file; the API token is
  read from the GRID_ROUTER_API_TOKEN environment variable at request time.
* The client accepts only fields the API explicitly provides:
    - client lists (mac / ip / hostname)  -> corroborates CURRENT MACs
    - an explicit permanent-MAC field (permanent_mac / permanent_address /
      hardware_mac / factory_mac) -> stored as UNVERIFIED unless the source
      is marked trusted in the configuration.
* ARP, DHCP, DNS and OUI lookups are NOT management interfaces and never
  provide permanent MACs; that is enforced by simply not parsing them here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional

from grid.core.logging import get_logger
from grid.discovery.mac_analysis import normalize_mac

logger = get_logger("discovery.remote_sources")

#: Field names a management API may use to explicitly expose the permanent
#: (factory) MAC address of a client device.
_PERMANENT_FIELD_NAMES = (
    "permanent_mac", "permanent_address", "hardware_mac", "factory_mac",
)

#: Timeouts kept short so scans never stall on a misbehaving API.
_DEFAULT_TIMEOUT_SECONDS = 4.0


@dataclass
class RemoteClientInfo:
    """What an authorized management source says about one client."""

    mac: str = ""                  # normalized current MAC reported by the API
    ip: str = ""
    hostname: str = ""
    permanent_mac: str = ""        # '' when the API does not expose it
    permanent_source: str = ""     # e.g. router_api:openwrt
    permanent_verified: bool = False
    source_name: str = ""


class RouterAPIClient:
    """Conservative client for an authorized router/AP management API.

    The endpoint must return JSON - either a list of client objects or an
    object with a "clients" / "devices" array. Unknown shapes are ignored;
    the client never fabricates values it did not receive.
    """

    def __init__(
        self,
        base_url: str = "",
        source_name: str = "router_api",
        trust_permanent_fields: bool = False,
        timeout: float = _DEFAULT_TIMEOUT_SECONDS,
    ):
        self.base_url = (base_url or "").rstrip("/")
        self.source_name = source_name
        self.trust_permanent_fields = trust_permanent_fields
        self.timeout = timeout

    # ------------------------------------------------------------------ api
    def is_configured(self) -> bool:
        return bool(self.base_url)

    def fetch_clients(self) -> List[RemoteClientInfo]:
        """Fetch and parse the client list. Never raises."""
        if not self.is_configured():
            return []
        try:
            import urllib.request

            request = urllib.request.Request(self.base_url)
            token = os.environ.get("GRID_ROUTER_API_TOKEN", "")
            if token:
                request.add_header("Authorization", f"Bearer {token}")
            request.add_header("Accept", "application/json")
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                import json
                payload = json.loads(response.read().decode("utf-8", errors="replace"))
        except Exception as exc:
            logger.warning("Router API %s failed: %s", self.source_name, exc)
            return []
        return self.parse_payload(payload)

    # ----------------------------------------------------------------- parse
    def parse_payload(self, payload) -> List[RemoteClientInfo]:
        """Parse an API payload into client records (pure, unit-testable)."""
        clients_raw = payload
        if isinstance(payload, dict):
            clients_raw = (
                payload.get("clients")
                or payload.get("devices")
                or payload.get("data")
                or []
            )
        if not isinstance(clients_raw, list):
            return []

        results: List[RemoteClientInfo] = []
        for item in clients_raw:
            if not isinstance(item, dict):
                continue
            mac = normalize_mac(str(
                item.get("mac") or item.get("mac_addr") or item.get("macaddr") or ""
            ))
            if not mac:
                continue
            info = RemoteClientInfo(
                mac=mac,
                ip=str(item.get("ip") or item.get("ip_addr") or "").strip(),
                hostname=str(item.get("hostname") or item.get("name") or "").strip(),
                source_name=self.source_name,
            )
            for field in _PERMANENT_FIELD_NAMES:
                value = item.get(field)
                if value:
                    permanent = normalize_mac(str(value))
                    if permanent:
                        info.permanent_mac = permanent
                        info.permanent_source = f"{self.source_name}:{field}"
                        info.permanent_verified = bool(self.trust_permanent_fields)
                        break
            results.append(info)
        return results
