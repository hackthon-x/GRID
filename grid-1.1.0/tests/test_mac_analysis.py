"""Unit tests for grid.discovery.mac_analysis (classification honesty rules)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grid.discovery.mac_analysis import (
    MAC_NOT_AVAILABLE,
    MAC_NOT_OBSERVED,
    MAC_TYPE_LOCALLY_ADMINISTERED,
    MAC_TYPE_PERMANENT,
    MAC_TYPE_RANDOMIZED_SUSPECTED,
    MAC_TYPE_UNVERIFIED,
    MAC_TYPE_UNKNOWN,
    VERIFICATION_UNAVAILABLE,
    VERIFICATION_UNVERIFIED,
    VERIFICATION_VERIFIED,
    MacClassifier,
    identity_key_for_ip,
    ip_for_identity_key,
    is_broadcast,
    is_identity_key,
    is_identity_placeholder,
    is_locally_administered,
    is_multicast,
    is_virtual_platform_oui,
    normalize_mac,
    group_hosts_by_mac,
    permanent_display_text,
    MAC_NOT_AVAILABLE_REMOTE,
)


class FakeLookup:
    """Manufacturer lookup stub with one known vendor OUI (U/L bit set)."""

    def lookup(self, mac: str) -> str:
        if mac.startswith("0a:1f:6b"):
            return "Acme Corp"
        return "Unknown"  # mirrors ManufacturerLookup's behavior


class TestNormalize:
    def test_colon_format(self):
        assert normalize_mac("AA:BB:CC:DD:EE:FF") == "aa:bb:cc:dd:ee:ff"

    def test_dash_format(self):
        assert normalize_mac("AA-BB-CC-DD-EE-FF") == "aa:bb:cc:dd:ee:ff"

    def test_compact_format(self):
        assert normalize_mac("aabbccddeeff") == "aa:bb:cc:dd:ee:ff"

    def test_invalid(self):
        assert normalize_mac("") == ""
        assert normalize_mac("unavailable:1.2.3.4") == ""
        assert normalize_mac("zz:bb:cc:dd:ee:ff") == ""

    def test_identity_key(self):
        assert is_identity_key("aa:bb:cc:dd:ee:ff")
        assert not is_identity_key("unavailable:1.2.3.4")
        assert not is_identity_key("")

    def test_placeholder_roundtrip(self):
        key = identity_key_for_ip("192.168.1.77")
        assert key == "unavailable:192.168.1.77"
        assert is_identity_placeholder(key)
        assert ip_for_identity_key(key) == "192.168.1.77"


class TestBits:
    def test_broadcast(self):
        assert is_broadcast("ff:ff:ff:ff:ff:ff")
        assert not is_broadcast("aa:bb:cc:dd:ee:ff")

    def test_multicast(self):
        assert is_multicast("01:00:5e:00:00:01")
        assert not is_multicast("02:00:5e:00:00:01")

    def test_locally_administered(self):
        # U/L bit set (0x02)
        assert is_locally_administered("02:00:00:00:00:01")
        assert is_locally_administered("0a:1b:2c:3d:4e:5f")
        # U/L bit clear
        assert not is_locally_administered("00:1a:2b:3c:4d:5e")
        assert not is_locally_administered("ac:1f:6b:11:22:33")

    def test_virtual_oui(self):
        assert is_virtual_platform_oui("00:0c:29:aa:bb:cc")
        assert is_virtual_platform_oui("52:54:00:aa:bb:cc")
        assert not is_virtual_platform_oui("ac:1f:6b:aa:bb:cc")


class TestClassification:
    def setup_method(self):
        self.classifier = MacClassifier(manufacturer_lookup=FakeLookup())

    def test_no_current_mac(self):
        mac_type, ver = self.classifier.classify_current("")
        assert mac_type == MAC_TYPE_UNKNOWN
        assert ver == VERIFICATION_UNAVAILABLE

    def test_verified_match_is_permanent(self):
        mac_type, ver = self.classifier.classify_current(
            "ac:1f:6b:11:22:33", "ac:1f:6b:11:22:33", True
        )
        assert mac_type == MAC_TYPE_PERMANENT
        assert ver == VERIFICATION_VERIFIED

    def test_verified_mismatch_locally_administered_is_randomized_suspected(self):
        mac_type, ver = self.classifier.classify_current(
            "9a:4f:ab:cd:ef:01", "ac:1f:6b:11:22:33", True
        )
        assert mac_type == MAC_TYPE_RANDOMIZED_SUSPECTED
        assert ver == VERIFICATION_VERIFIED

    def test_verified_mismatch_global_oui_is_unverified(self):
        # Spoofed address with a real vendor OUI: report facts, not intent
        mac_type, ver = self.classifier.classify_current(
            "3c:5a:b4:0f:11:22", "ac:1f:6b:11:22:33", True
        )
        assert mac_type == MAC_TYPE_UNVERIFIED
        assert ver == VERIFICATION_VERIFIED

    def test_locally_administered_with_known_vendor_is_not_randomized(self):
        # U/L set AND manufacturer resolvable -> Locally Administered
        mac_type, ver = self.classifier.classify_current("0a:1f:6b:11:22:33")
        assert mac_type == MAC_TYPE_LOCALLY_ADMINISTERED
        assert ver == VERIFICATION_UNAVAILABLE

    def test_randomized_suspected_requires_unresolvable_oui(self):
        # Locally administered + no manufacturer -> suspected randomization
        mac_type, _ = self.classifier.classify_current("02:1a:2b:3c:4d:5e")
        assert mac_type == MAC_TYPE_RANDOMIZED_SUSPECTED
        mac_type, _ = self.classifier.classify_current("c2:11:22:33:44:55")
        assert mac_type == MAC_TYPE_RANDOMIZED_SUSPECTED

    def test_vm_oui_is_not_randomized(self):
        # KVM/QEMU locally-administered OUI is NOT labeled randomized
        mac_type, _ = self.classifier.classify_current("52:54:00:aa:bb:cc")
        assert mac_type == MAC_TYPE_LOCALLY_ADMINISTERED

    def test_global_oui_without_permanent_is_unverified(self):
        mac_type, ver = self.classifier.classify_current("ac:1f:6b:11:22:33")
        assert mac_type == MAC_TYPE_UNVERIFIED
        assert ver == VERIFICATION_UNAVAILABLE


class TestCompare:
    def setup_method(self):
        self.classifier = MacClassifier(manufacturer_lookup=FakeLookup())

    def test_match_verdict(self):
        verdict = self.classifier.compare("ac:1f:6b:11:22:33", "ac:1f:6b:11:22:33", "Verified")
        assert verdict.comparison == "match"
        assert verdict.permanent_display == "ac:1f:6b:11:22:33"

    def test_mismatch_verdict(self):
        verdict = self.classifier.compare("c2:11:22:33:44:55", "ac:1f:6b:11:22:33", "Verified")
        assert verdict.comparison == "mismatch"
        assert verdict.mac_type == MAC_TYPE_RANDOMIZED_SUSPECTED

    def test_permanent_unavailable_verdict(self):
        verdict = self.classifier.compare("ac:1f:6b:11:22:33", "", "Unavailable")
        assert verdict.comparison == "permanent_unavailable"
        assert verdict.permanent_display == MAC_NOT_AVAILABLE

    def test_current_unobserved_verdict(self):
        verdict = self.classifier.compare("", "", "Unavailable")
        assert verdict.comparison == "current_unavailable"
        assert verdict.current_display == MAC_NOT_OBSERVED


class TestDuplicateGroups:
    def test_grouping(self):
        class Host:
            def __init__(self, ip, mac):
                self.ip, self.mac = ip, mac

        hosts = [
            Host("192.168.1.2", "aa:bb:cc:dd:ee:01"),
            Host("192.168.1.3", "aa:bb:cc:dd:ee:01"),
            Host("192.168.1.4", "aa:bb:cc:dd:ee:02"),
            Host("192.168.1.5", ""),               # ignored: no MAC
            Host("192.168.1.6", "ff:ff:ff:ff:ff:ff"),  # ignored: broadcast
            Host("192.168.1.7", "01:00:5e:00:00:fb"),  # ignored: multicast
        ]
        groups = group_hosts_by_mac(hosts)
        assert groups == {"aa:bb:cc:dd:ee:01": ["192.168.1.2", "192.168.1.3"]}


class TestPermanentDisplayWording:
    """The permanent-MAC placeholder must be honest AND context-aware:
    GRID's own adapters say 'Not Available', remote devices say
    'Not available remotely'. Nothing is ever generated or guessed."""

    def test_stored_value_passes_through(self):
        assert permanent_display_text("aa:bb:cc:dd:ee:01", "arp") == "aa:bb:cc:dd:ee:01"
        assert permanent_display_text("aa:bb:cc:dd:ee:01", "local") == "aa:bb:cc:dd:ee:01"

    def test_local_adapter_reports_not_available(self):
        assert permanent_display_text("", "local") == "Not Available"

    def test_remote_device_reports_not_available_remotely(self):
        assert permanent_display_text("", "arp") == "Not available remotely"
        assert permanent_display_text("", "dhcp_lease") == "Not available remotely"
        assert permanent_display_text("", "router_api") == "Not available remotely"
        assert permanent_display_text("", "") == "Not available remotely"

    def test_remote_constant_matches_spec(self):
        assert MAC_NOT_AVAILABLE_REMOTE == "Not available remotely"

    def test_device_model_property_is_context_aware(self):
        from grid.database.models import Device

        remote = Device(mac="aa:bb:cc:dd:ee:01", ip="192.168.1.2",
                        current_mac="aa:bb:cc:dd:ee:01", mac_observed=True,
                        detection_method="arp")
        assert remote.permanent_mac_display == "Not available remotely"

        local = Device(mac="aa:bb:cc:dd:ee:02", ip="192.168.1.3",
                       current_mac="aa:bb:cc:dd:ee:02", mac_observed=True,
                       detection_method="local")
        assert local.permanent_mac_display == "Not Available"

        verified = Device(mac="aa:bb:cc:dd:ee:02", ip="192.168.1.3",
                          current_mac="aa:bb:cc:dd:ee:02", mac_observed=True,
                          permanent_mac="aa:bb:cc:dd:ee:02",
                          permanent_mac_verified=True, detection_method="local")
        assert verified.permanent_mac_display == "aa:bb:cc:dd:ee:02"

    def test_verdict_placeholder_stays_generic(self):
        # MacVerdict has no device context, so it keeps the generic wording.
        verdict = MacClassifier().compare("", "", "Unavailable")
        assert verdict.permanent_display == MAC_NOT_AVAILABLE
