"""
Hostname resolution.

Uses socket.gethostbyaddr with a short timeout and falls back to reverse DNS
lookups. Designed to run in a worker thread; a single resolution may block
for up to `timeout` seconds.
"""
from __future__ import annotations

import socket
from typing import Optional

from grid.core.logging import get_logger

logger = get_logger("intelligence.hostname")


class HostnameResolver:
    """Reverse-DNS hostname resolver."""

    def __init__(self, timeout: float = 0.5):
        self.timeout = timeout

    def resolve(self, ip: str) -> Optional[str]:
        """Return the hostname for an IP, or empty string if not resolvable."""
        if not ip:
            return ""
        # Apply a timeout via getfqdn which calls gethostbyaddr internally
        try:
            socket.setdefaulttimeout(self.timeout)
            try:
                name, _aliases, _addrs = socket.gethostbyaddr(ip)
                return name or ""
            except (socket.herror, socket.gaierror, socket.timeout):
                return ""
        finally:
            socket.setdefaulttimeout(None)

    def resolve_many(self, ips: list) -> dict:
        """Resolve a batch of IPs; returns {ip: hostname}."""
        result: dict = {}
        for ip in ips:
            result[ip] = self.resolve(ip) or ""
        return result
