"""Unit tests for DHCP lease parsing, local MAC detection, remote sources,
and the enrichment engine's dual-MAC behavior."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import datetime, timedelta

from grid.discovery.dhcp_leases import (
    LeaseRecord,
    _dnsmasq_line,
    _isc_leases,
    _lease_is_fresh,
    read_leases,
)
from grid.discovery.local_mac import LocalAdapterInfo, LocalMacDetector
from grid.discovery.mac_analysis import identity_key_for_ip, normalize_mac
from grid.discovery.remote_sources import RouterAPIClient
from grid.discovery.scanner import DiscoveredHost
from grid.intelligence.engine import IntelligenceEngine


class TestDhcpLeases:
    def test_dnsmasq_line(self):
        epoch = int((datetime.now() + timedelta(hours=2)).timestamp())
        rec = _dnsmasq_line(f"{epoch} aa:bb:cc:dd:ee:01 192.168.1.10 my-laptop 01:aa:bb")
        assert rec is not None
        assert rec.mac == "aa:bb:cc:dd:ee:01"
        assert rec.ip == "192.168.1.10"
        assert rec.hostname == "my-laptop"
        assert rec.source == "dnsmasq"

    def test_dnsmasq_line_invalid(self):
        assert _dnsmasq_line("garbage line") is None
        assert _dnsmasq_line("123 zz:bb:cc:dd:ee:ff 192.168.1.10") is None

    def test_isc_leases(self):
        text = """
lease 192.168.1.20 {
  starts 3 2024/01/01 00:00:00;
  ends 3 2025/01/01 00:00:00;
  hardware ethernet 0a:1b:2c:3d:4e:5f;
  client-hostname "android-phone";
}
lease 192.168.1.21 {
  starts 3 2024/01/01 00:00:00;
  ends 3 2025/01/01 00:00:00;
}
"""
        records = _isc_leases(text)
        assert len(records) == 1
        assert records[0].ip == "192.168.1.20"
        assert records[0].mac == "0a:1b:2c:3d:4e:5f"
        assert records[0].hostname == "android-phone"

    def test_freshness(self):
        future = LeaseRecord(ip="1.2.3.4", mac="aa:bb:cc:dd:ee:01",
                             expires_at=(datetime.now() + timedelta(hours=1))
                             .isoformat(timespec="seconds"))
        stale = LeaseRecord(ip="1.2.3.4", mac="aa:bb:cc:dd:ee:01",
                            expires_at=(datetime.now() - timedelta(days=3))
                            .isoformat(timespec="seconds"))
        unknown = LeaseRecord(ip="1.2.3.4", mac="aa:bb:cc:dd:ee:01", expires_at="")
        assert _lease_is_fresh(future, 24)
        assert not _lease_is_fresh(stale, 24)
        assert _lease_is_fresh(unknown, 24)

    def test_read_leases_missing_files(self, tmp_path):
        # No readable lease files -> empty list, never raises
        assert read_leases(extra_paths=[str(tmp_path / "none.leases")]) == []

    def test_read_leases_from_file(self, tmp_path):
        epoch = int((datetime.now() + timedelta(hours=2)).timestamp())
        lease_file = tmp_path / "dnsmasq.leases"
        lease_file.write_text(
            f"{epoch} aa:bb:cc:dd:ee:02 192.168.1.30 test-host *\n"
        )
        records = read_leases(extra_paths=[str(lease_file)])
        assert len(records) == 1
        assert records[0].hostname == "test-host"


class TestLocalMacParsing:
    def test_windows_permanent_string(self):
        assert LocalMacDetector._parse_windows_permanent("AA-BB-CC-DD-EE-FF") == \
            "aa:bb:cc:dd:ee:ff"

    def test_windows_permanent_byte_array(self):
        assert LocalMacDetector._parse_windows_permanent([0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF]) == \
            "aa:bb:cc:dd:ee:ff"

    def test_windows_permanent_empty(self):
        assert LocalMacDetector._parse_windows_permanent("") == ""
        assert LocalMacDetector._parse_windows_permanent(None) == ""

    def test_adapter_verification_states(self):
        verified = LocalAdapterInfo(name="eth0", permanent_mac="aa:bb:cc:dd:ee:01",
                                    permanent_verified=True, permanent_source="ethtool")
        assert verified.verification == "Verified"
        assert verified.permanent_display == "aa:bb:cc:dd:ee:01"

        unverified = LocalAdapterInfo(name="en0", permanent_mac="aa:bb:cc:dd:ee:02",
                                      permanent_verified=False)
        assert unverified.verification == "Unverified"

        unavailable = LocalAdapterInfo(name="wlan0", permanent_mac="")
        assert unavailable.verification == "Unavailable"
        assert unavailable.permanent_display == "Not Available"

    def test_detect_linux_unsupported_interface_graceful(self):
        """On any machine, detection must return a list without raising and
        adapters without ethtool data must honestly report Not Available."""
        detector = LocalMacDetector(platform_name="Linux")
        adapters = detector.detect()
        assert isinstance(adapters, list)
        for adapter in adapters:
            assert adapter.permanent_note  # every adapter carries an honest note
            if not adapter.permanent_mac:
                assert adapter.permanent_display == "Not Available"

    def test_unsupported_platform(self):
        detector = LocalMacDetector(platform_name="SunOS")
        adapters = detector.detect()
        assert all(not a.supported for a in adapters)


class TestRemoteSources:
    def test_parse_clients_list(self):
        client = RouterAPIClient(base_url="http://x", trust_permanent_fields=False)
        payload = {
            "clients": [
                {"mac": "AA:BB:CC:DD:EE:01", "ip": "192.168.1.10", "hostname": "pc1",
                 "permanent_address": "aa:bb:cc:dd:ee:01"},
                {"mac": "invalid"},                       # skipped: no valid mac
                "not-a-dict",                              # skipped
            ]
        }
        parsed = client.parse_payload(payload)
        assert len(parsed) == 1
        info = parsed[0]
        assert info.mac == "aa:bb:cc:dd:ee:01"
        assert info.permanent_mac == "aa:bb:cc:dd:ee:01"
        # Untrusted source: permanent MAC is UNVERIFIED, never verified
        assert info.permanent_verified is False

    def test_parse_trusted_source(self):
        client = RouterAPIClient(base_url="http://x", trust_permanent_fields=True)
        parsed = client.parse_payload({
            "devices": [{"mac": "aa:bb:cc:dd:ee:02", "permanent_mac": "aa:bb:cc:dd:ee:02"}]
        })
        assert parsed[0].permanent_verified is True

    def test_no_permanent_field_means_no_permanent(self):
        client = RouterAPIClient(base_url="http://x")
        parsed = client.parse_payload({
            "clients": [{"mac": "aa:bb:cc:dd:ee:03", "ip": "192.168.1.11"}]
        })
        assert parsed[0].permanent_mac == ""
        assert parsed[0].permanent_verified is False

    def test_fetch_clients_unconfigured(self):
        assert RouterAPIClient().fetch_clients() == []


class TestEngineEnrich:
    def setup_method(self):
        self.engine = IntelligenceEngine()

    def _host(self, ip="192.168.1.40", mac="ac:1f:6b:11:22:33", hostname="phone"):
        return DiscoveredHost(ip=ip, mac=mac, hostname=hostname, source="arp",
                              interface="wlan0")

    def test_remote_host_gets_unverified_type_and_no_permanent(self):
        device = self.engine.enrich(self._host())
        assert device.current_mac == "ac:1f:6b:11:22:33"
        assert device.permanent_mac == ""
        assert device.permanent_mac_display == "Not available remotely"
        assert device.mac_type == "Unverified"
        assert device.mac_observed is True
        assert device.detection_method == "arp"
        assert device.network_interface == "wlan0"

    def test_randomized_remote_host(self):
        device = self.engine.enrich(self._host(mac="c2:11:22:33:44:55"))
        assert device.mac_type == "Randomized (suspected)"
        assert device.permanent_mac == ""

    def test_macless_host_gets_honest_identity(self):
        device = self.engine.enrich(self._host(mac="", ip="192.168.1.41", hostname="box"))
        assert device.mac == "unavailable:192.168.1.41"
        assert device.current_mac == ""
        assert device.mac_observed is False
        assert device.current_mac_display == "Not Available (no MAC observed)"
        assert device.mac_type == "Unknown"

    def test_local_adapter_attaches_verified_permanent(self):
        from grid.discovery.local_mac import LocalAdapterInfo
        adapters = [LocalAdapterInfo(
            name="wlan0", ipv4="192.168.1.40",
            current_mac="9a:bb:cc:dd:ee:04",
            permanent_mac="ac:1f:6b:11:22:33",
            permanent_source="ethtool", permanent_verified=True,
        )]
        device = self.engine.enrich(
            self._host(ip="192.168.1.40", mac="9a:bb:cc:dd:ee:04"),
            local_adapters=adapters,
        )
        # Current is the randomized address; permanent is the verified factory one
        assert device.current_mac == "9a:bb:cc:dd:ee:04"
        assert device.permanent_mac == "ac:1f:6b:11:22:33"
        assert device.permanent_mac_verified is True
        assert device.mac_type == "Randomized (suspected)"
        assert device.detection_method == "arp"

    def test_foreign_host_cannot_inherit_local_permanent(self):
        from grid.discovery.local_mac import LocalAdapterInfo
        adapters = [LocalAdapterInfo(
            name="wlan0", ipv4="192.168.1.40",
            current_mac="9a:bb:cc:dd:ee:04",
            permanent_mac="ac:1f:6b:11:22:33",
            permanent_source="ethtool", permanent_verified=True,
        )]
        # Same IP but DIFFERENT MAC -> must NOT inherit the permanent MAC
        device = self.engine.enrich(
            self._host(ip="192.168.1.40", mac="de:ad:be:ef:00:01"),
            local_adapters=adapters,
        )
        assert device.permanent_mac == ""

    def test_identity_uses_normalized_mac(self):
        device = self.engine.enrich(self._host(mac="AC-1F-6B-11-22-33"))
        assert device.mac == "ac:1f:6b:11:22:33"
        assert normalize_mac(device.mac) == device.mac
