"""Unit tests for the MAC comparison engine and migration/manager behavior."""
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grid.database.manager import DatabaseManager
from grid.database.migrations import _v3_legacy_synth_mac, run_migrations
from grid.database.models import Device
from grid.intelligence.mac_comparison import (
    MACComparisonEngine,
    MacChangeRecord,
    format_comparison_line,
)


class TestLegacySynth:
    def test_known_shape(self):
        assert _v3_legacy_synth_mac("192.168.1.5") == "02:00:c0:a8:01:05"

    def test_invalid_ip(self):
        assert _v3_legacy_synth_mac("not-an-ip") == ""


def _make_v2_db(path):
    """Create a DB with the pre-1.1.0 (v2) schema and legacy rows."""
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE schema_version (
            version INTEGER PRIMARY KEY,
            applied_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE devices (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            mac             TEXT NOT NULL UNIQUE,
            ip              TEXT NOT NULL,
            hostname        TEXT DEFAULT '',
            vendor          TEXT DEFAULT '',
            device_type     TEXT DEFAULT 'Unknown',
            os_guess        TEXT DEFAULT 'Unknown',
            is_trusted      INTEGER DEFAULT 0,
            first_seen      TEXT NOT NULL,
            last_seen       TEXT NOT NULL,
            is_online       INTEGER DEFAULT 1,
            notes           TEXT DEFAULT '',
            label           TEXT DEFAULT '',
            last_ip_change  TEXT DEFAULT '',
            alias           TEXT DEFAULT ''
        );
        CREATE TABLE device_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id   INTEGER,
            mac         TEXT NOT NULL,
            field_name  TEXT NOT NULL,
            old_value   TEXT DEFAULT '',
            new_value   TEXT DEFAULT '',
            timestamp   TEXT NOT NULL
        );
        CREATE TABLE network_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            severity TEXT DEFAULT 'info',
            message TEXT NOT NULL,
            mac TEXT DEFAULT '',
            ip TEXT DEFAULT '',
            timestamp TEXT NOT NULL,
            acknowledged INTEGER DEFAULT 0
        );
        CREATE TABLE trusted_devices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mac TEXT NOT NULL UNIQUE,
            label TEXT DEFAULT '',
            added_at TEXT NOT NULL
        );
        CREATE TABLE scan_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at TEXT NOT NULL,
            finished_at TEXT,
            interface TEXT DEFAULT '',
            cidr TEXT DEFAULT '',
            devices_found INTEGER DEFAULT 0,
            status TEXT DEFAULT 'running'
        );
        INSERT INTO devices (mac, ip, first_seen, last_seen) VALUES
            ('aa:bb:cc:dd:ee:01', '192.168.1.10', '2024-01-01T00:00:00', '2024-01-01T00:00:00'),
            ('02:00:c0:a8:01:05', '192.168.1.5',  '2024-01-01T00:00:00', '2024-01-01T00:00:00');
        INSERT INTO schema_version (version) VALUES (1);
        INSERT INTO schema_version (version) VALUES (2);
        """
    )
    conn.commit()
    conn.close()


class TestMigrations:
    def test_upgrade_from_v2_preserves_and_converts(self, tmp_path):
        db_file = tmp_path / "legacy.db"
        _make_v2_db(str(db_file))

        conn = sqlite3.connect(str(db_file))
        conn.row_factory = sqlite3.Row
        version = run_migrations(conn)
        assert version == 3

        real = conn.execute(
            "SELECT * FROM devices WHERE ip = '192.168.1.10'"
        ).fetchone()
        assert real["current_mac"] == "aa:bb:cc:dd:ee:01"
        assert real["mac_observed"] == 1
        assert real["mac_type"] == "Unverified"

        # Fabricated 02:00:<ip> identity converted to honest placeholder
        synth = conn.execute(
            "SELECT * FROM devices WHERE ip = '192.168.1.5'"
        ).fetchone()
        assert synth["mac"] == "unavailable:192.168.1.5"
        assert synth["current_mac"] == ""
        assert synth["mac_observed"] == 0
        assert synth["mac_type"] == "Unknown"

        # mac_change_history table exists
        tables = {
            r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "mac_change_history" in tables
        conn.close()


class TestManager:
    def _db(self, tmp_path):
        return DatabaseManager(str(tmp_path / "grid.db"))

    def test_insert_and_fetch_dual_fields(self, tmp_path):
        db = self._db(tmp_path)
        device = Device(
            mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10", hostname="pc",
            current_mac="aa:bb:cc:dd:ee:01",
            permanent_mac="aa:bb:cc:dd:ee:01",
            permanent_mac_source="ethtool",
            permanent_mac_verified=True,
            mac_observed=True,
            mac_type="Permanent",
            detection_method="arp",
            network_interface="eth0",
        )
        stored = db.upsert_device(device)
        fetched = db.get_device_by_mac("aa:bb:cc:dd:ee:01")
        assert fetched is not None
        assert fetched.permanent_mac == "aa:bb:cc:dd:ee:01"
        assert fetched.permanent_mac_verified is True
        assert fetched.mac_type == "Permanent"
        assert fetched.verification_display == "Verified"
        assert stored.id == fetched.id

    def test_verified_permanent_never_overwritten_by_unverified(self, tmp_path):
        db = self._db(tmp_path)
        device = Device(
            mac="aa:bb:cc:dd:ee:02", ip="192.168.1.11",
            current_mac="aa:bb:cc:dd:ee:02",
            permanent_mac="aa:bb:cc:dd:ee:02",
            permanent_mac_source="ethtool",
            permanent_mac_verified=True,
            mac_observed=True, mac_type="Permanent",
        )
        db.upsert_device(device)
        # Later scan with no permanent info + a bogus unverified value
        hostile = Device(
            mac="aa:bb:cc:dd:ee:02", ip="192.168.1.11",
            current_mac="aa:bb:cc:dd:ee:02",
            permanent_mac="11:22:33:44:55:66",
            permanent_mac_source="",
            permanent_mac_verified=False,
            mac_observed=True, mac_type="Unknown",
        )
        db.upsert_device(hostile)
        fetched = db.get_device_by_mac("aa:bb:cc:dd:ee:02")
        assert fetched.permanent_mac == "aa:bb:cc:dd:ee:02"
        assert fetched.permanent_mac_verified is True

    def test_unverified_fills_blank_but_is_marked_unverified(self, tmp_path):
        db = self._db(tmp_path)
        db.upsert_device(Device(
            mac="aa:bb:cc:dd:ee:03", ip="192.168.1.12",
            current_mac="aa:bb:cc:dd:ee:03",
            mac_observed=True, mac_type="Unverified",
        ))
        db.upsert_device(Device(
            mac="aa:bb:cc:dd:ee:03", ip="192.168.1.12",
            current_mac="aa:bb:cc:dd:ee:03",
            permanent_mac="aa:bb:cc:dd:ee:03",
            permanent_mac_source="macos_networksetup",
            permanent_mac_verified=False,
            mac_observed=True, mac_type="Permanent",
        ))
        fetched = db.get_device_by_mac("aa:bb:cc:dd:ee:03")
        assert fetched.permanent_mac == "aa:bb:cc:dd:ee:03"
        assert fetched.permanent_mac_verified is False
        assert fetched.verification_display == "Unverified"

    def test_mac_change_recorded_in_history(self, tmp_path):
        db = self._db(tmp_path)
        db.upsert_device(Device(
            mac="aa:bb:cc:dd:ee:04", ip="192.168.1.13",
            current_mac="aa:bb:cc:dd:ee:04",
            permanent_mac="aa:bb:cc:dd:ee:04",
            permanent_mac_verified=True,
            mac_observed=True, mac_type="Permanent",
            detection_method="local", network_interface="wlan0",
        ))
        # Same identity record comes back with a rotated current MAC
        rotated = db.upsert_device(Device(
            mac="aa:bb:cc:dd:ee:04", ip="192.168.1.13",
            current_mac="9a:bb:cc:dd:ee:04",
            permanent_mac="aa:bb:cc:dd:ee:04",
            permanent_mac_verified=True,
            mac_observed=True, mac_type="Randomized (suspected)",
            detection_method="arp", network_interface="wlan0",
        ))
        assert rotated.last_mac_change is not None
        assert rotated.last_mac_change.old_current_mac == "aa:bb:cc:dd:ee:04"
        assert rotated.last_mac_change.new_current_mac == "9a:bb:cc:dd:ee:04"

        history = db.get_mac_change_history(rotated.id)
        assert len(history) == 1
        assert history[0].new_current_mac == "9a:bb:cc:dd:ee:04"

        # device_history also tracks the field change
        generic = db.get_device_history(rotated.id)
        fields = [h.field_name for h in generic]
        assert "current_mac" in fields

    def test_count_mac_stats_and_duplicates(self, tmp_path):
        db = self._db(tmp_path)
        db.upsert_device(Device(
            mac="aa:bb:cc:dd:ee:05", ip="192.168.1.14",
            current_mac="aa:bb:cc:dd:ee:05",
            permanent_mac="aa:bb:cc:dd:ee:05",
            permanent_mac_verified=True, mac_observed=True, mac_type="Permanent",
        ))
        db.upsert_device(Device(
            mac="c2:11:22:33:44:55", ip="192.168.1.15",
            current_mac="c2:11:22:33:44:55",
            mac_observed=True, mac_type="Randomized (suspected)",
        ))
        db.upsert_device(Device(
            mac="unavailable:192.168.1.16", ip="192.168.1.16",
            mac_observed=False, mac_type="Unknown",
        ))
        stats = db.count_mac_stats()
        assert stats["verified"] == 1
        assert stats["randomized_suspected"] == 1
        assert stats["no_mac_observed"] == 1
        assert stats["permanent_available"] == 1
        assert db.find_duplicate_current_macs() == []


class TestComparisonEngine:
    def test_current_mac_changed(self):
        previous = Device(mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10",
                          current_mac="aa:bb:cc:dd:ee:01")
        changed, record = MACComparisonEngine.current_mac_changed(
            previous, "9a:bb:cc:dd:ee:09"
        )
        assert changed and record.new_current_mac == "9a:bb:cc:dd:ee:09"

    def test_current_mac_not_changed(self):
        previous = Device(mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10",
                          current_mac="aa:bb:cc:dd:ee:01")
        changed, record = MACComparisonEngine.current_mac_changed(
            previous, "aa:bb:cc:dd:ee:01"
        )
        assert not changed and record is None

    def test_suspected_rotation_requires_offline_same_ip_recent(self):
        engine = MACComparisonEngine()
        previous = Device(
            mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10",
            current_mac="aa:bb:cc:dd:ee:01",
            is_online=False,
            last_seen=(datetime.now() - timedelta(minutes=10)).isoformat(timespec="seconds"),
        )
        record = engine.suspected_rotation(previous, "c2:11:22:33:44:55", "192.168.1.10")
        assert record is not None
        assert record.detected_via == "ip_reuse_heuristic"

    def test_suspected_rotation_rejected_when_still_online(self):
        engine = MACComparisonEngine()
        previous = Device(
            mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10",
            current_mac="aa:bb:cc:dd:ee:01", is_online=True,
        )
        assert engine.suspected_rotation(previous, "c2:11:22:33:44:55", "192.168.1.10") is None

    def test_suspected_rotation_rejected_on_ip_change(self):
        engine = MACComparisonEngine()
        previous = Device(
            mac="aa:bb:cc:dd:ee:01", ip="192.168.1.10",
            current_mac="aa:bb:cc:dd:ee:01", is_online=False,
        )
        assert engine.suspected_rotation(previous, "c2:11:22:33:44:55", "192.168.1.99") is None

    def test_duplicate_message_is_precise(self):
        msg = MACComparisonEngine.duplicate_event_message(
            "aa:bb:cc:dd:ee:01", ["192.168.1.2", "192.168.1.3"]
        )
        assert "Duplicate current MAC address detected" in msg
        assert "cloning" in msg

    def test_format_comparison_line(self):
        class FakeVerdict:
            comparison = "permanent_unavailable"
        assert "Not Available" in format_comparison_line(FakeVerdict())
