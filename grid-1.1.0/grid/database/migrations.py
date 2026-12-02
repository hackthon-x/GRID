"""
Database schema migrations for GRID.

Tracks schema version in a 'schema_version' table and applies migrations
sequentially. Each migration is a function that receives a sqlite3.Connection
and executes DDL inside a transaction.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Callable, Dict, List

from grid.core.errors import DatabaseError
from grid.core.logging import get_logger

logger = get_logger("database.migrations")

SCHEMA_VERSION_TABLE = "schema_version"

# SQLite cannot bind identifiers (table names) as SQL parameters, so the
# table name must be part of the statement text. It is a trusted, hardcoded
# module-level constant; this import-time check guarantees it is a plain SQL
# identifier so nothing external can influence the statements below
# (CWE-89 hardening).
if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", SCHEMA_VERSION_TABLE):
    raise DatabaseError(
        "SCHEMA_VERSION_TABLE must be a plain SQL identifier, got: "
        + repr(SCHEMA_VERSION_TABLE)
    )

# Precomputed statement text for the schema-version bookkeeping table.
# The interpolated-in name was validated above; all variable data at the
# call sites is still passed via bound "?" parameters.
_SQL_SELECT_SCHEMA_VERSION = (
    "SELECT MAX(version) FROM " + SCHEMA_VERSION_TABLE
)
_SQL_CREATE_SCHEMA_VERSION = (
    "CREATE TABLE IF NOT EXISTS " + SCHEMA_VERSION_TABLE + " ("
    "version INTEGER PRIMARY KEY, applied_at TEXT DEFAULT (datetime('now')))"
)
_SQL_INSERT_SCHEMA_VERSION = (
    "INSERT INTO " + SCHEMA_VERSION_TABLE + " (version) VALUES (?)"
)


def _v1_initial(conn: sqlite3.Connection) -> None:
    """Create the initial schema (v1)."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS devices (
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
            label           TEXT DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_devices_ip       ON devices(ip);
        CREATE INDEX IF NOT EXISTS idx_devices_online   ON devices(is_online);
        CREATE INDEX IF NOT EXISTS idx_devices_trusted  ON devices(is_trusted);
        CREATE INDEX IF NOT EXISTS idx_devices_type     ON devices(device_type);

        CREATE TABLE IF NOT EXISTS device_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id   INTEGER,
            mac         TEXT NOT NULL,
            field_name  TEXT NOT NULL,
            old_value   TEXT DEFAULT '',
            new_value   TEXT DEFAULT '',
            timestamp   TEXT NOT NULL,
            FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_history_device ON device_history(device_id);
        CREATE INDEX IF NOT EXISTS idx_history_mac    ON device_history(mac);
        CREATE INDEX IF NOT EXISTS idx_history_time   ON device_history(timestamp);

        CREATE TABLE IF NOT EXISTS network_events (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type    TEXT NOT NULL,
            severity      TEXT DEFAULT 'info',
            message       TEXT NOT NULL,
            mac           TEXT DEFAULT '',
            ip            TEXT DEFAULT '',
            timestamp     TEXT NOT NULL,
            acknowledged  INTEGER DEFAULT 0
        );

        CREATE INDEX IF NOT EXISTS idx_events_type   ON network_events(event_type);
        CREATE INDEX IF NOT EXISTS idx_events_time   ON network_events(timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_sev    ON network_events(severity);

        CREATE TABLE IF NOT EXISTS trusted_devices (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            mac       TEXT NOT NULL UNIQUE,
            label     TEXT DEFAULT '',
            added_at  TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scan_runs (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            started_at      TEXT NOT NULL,
            finished_at     TEXT,
            interface       TEXT DEFAULT '',
            cidr            TEXT DEFAULT '',
            devices_found   INTEGER DEFAULT 0,
            status          TEXT DEFAULT 'running'
        );
        """
    )


def _v2_add_last_ip_change(conn: sqlite3.Connection) -> None:
    """Add columns for tracking the last IP change timestamp and alias."""
    try:
        conn.execute("ALTER TABLE devices ADD COLUMN last_ip_change TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    try:
        conn.execute("ALTER TABLE devices ADD COLUMN alias TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass


# Regexes used by the v3 backfill. Kept module-level so they are compiled
# once; they only touch in-memory strings, never SQL.
_MAC_RE = re.compile(r"^[0-9a-f]{2}(?::[0-9a-f]{2}){5}$")


def _v3_legacy_synth_mac(ip: str) -> str:
    """Recompute GRID <=1.0.1's deterministic placeholder MAC for an IP.

    The old IntelligenceEngine._synth_mac() built '02:00:<ip octets as hex>'.
    Migration v3 recognizes those rows and converts them to honest
    'unavailable:<ip>' identity keys so a fabricated address is never
    displayed as if it were hardware MAC.
    """
    try:
        b = [int(p) for p in ip.split(".")]
    except (ValueError, AttributeError):
        return ""
    if len(b) != 4 or any(x < 0 or x > 255 for x in b):
        return ""
    return f"02:00:{b[0]:02x}:{b[1]:02x}:{b[2]:02x}:{b[3]:02x}"


def _v3_dual_mac(conn: sqlite3.Connection) -> None:
    """
    Schema v3: dual MAC address detection and identification.

    * devices: add current_mac, permanent_mac, mac_type,
      permanent_mac_source, permanent_mac_verified, mac_observed,
      detection_method, network_interface.
    * new mac_change_history table for MAC address changes over time.
    * backfill: existing rows keep their observed MAC as current_mac;
      rows keyed by the old fabricated 02:00:<ip> placeholder are re-keyed
      to 'unavailable:<ip>' so GRID never displays a generated address.
    """
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(devices)")}

    additions = [
        ("current_mac", "TEXT DEFAULT ''"),
        ("permanent_mac", "TEXT DEFAULT ''"),
        ("mac_type", "TEXT DEFAULT 'Unknown'"),
        ("permanent_mac_source", "TEXT DEFAULT ''"),
        ("permanent_mac_verified", "INTEGER DEFAULT 0"),
        ("mac_observed", "INTEGER DEFAULT 1"),
        ("detection_method", "TEXT DEFAULT ''"),
        ("network_interface", "TEXT DEFAULT ''"),
    ]
    for column, decl in additions:
        if column not in existing_cols:
            conn.execute(f"ALTER TABLE devices ADD COLUMN {column} {decl}")

    # ---- backfill existing rows -------------------------------------------
    rows = conn.execute("SELECT id, mac, ip FROM devices").fetchall()
    taken_keys = {row[0] for row in conn.execute("SELECT mac FROM devices")}
    for row in rows:
        device_id, mac, ip = row[0], row[1] or "", row[2] or ""
        norm = mac.lower()
        # The legacy fabricated placeholder (02:00:<ip octets>) ALSO matches
        # the generic MAC pattern, so it must be checked FIRST.
        if norm and norm == _v3_legacy_synth_mac(ip):
            base_key = f"unavailable:{ip}"
            key = base_key
            suffix = 2
            while key in taken_keys and key != mac:
                key = f"{base_key}#{suffix}"
                suffix += 1
            if key != mac:
                conn.execute("UPDATE devices SET mac = ? WHERE id = ?",
                             (key, device_id))
                taken_keys.discard(mac)
                taken_keys.add(key)
            conn.execute(
                "UPDATE devices SET current_mac = '', mac_observed = 0, "
                "mac_type = 'Unknown' WHERE id = ?",
                (device_id,),
            )
        elif _MAC_RE.match(norm):
            # Real observed MAC: keep as identity + current MAC.
            conn.execute(
                "UPDATE devices SET current_mac = ?, mac_observed = 1, "
                "mac_type = 'Unverified' WHERE id = ?",
                (norm, device_id),
            )
            continue
        else:
            conn.execute(
                "UPDATE devices SET current_mac = '', mac_observed = 0, "
                "mac_type = 'Unknown' WHERE id = ?",
                (device_id,),
            )

    # ---- MAC change history table ------------------------------------------
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS mac_change_history (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id         INTEGER,
            device_key_mac    TEXT NOT NULL,
            old_current_mac   TEXT DEFAULT '',
            new_current_mac   TEXT DEFAULT '',
            old_permanent_mac TEXT DEFAULT '',
            new_permanent_mac TEXT DEFAULT '',
            old_ip            TEXT DEFAULT '',
            new_ip            TEXT DEFAULT '',
            mac_type          TEXT DEFAULT '',
            detected_via      TEXT DEFAULT '',
            verified_change   INTEGER DEFAULT 0,
            timestamp         TEXT NOT NULL,
            note              TEXT DEFAULT '',
            FOREIGN KEY (device_id) REFERENCES devices(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_macchg_device ON mac_change_history(device_id);
        CREATE INDEX IF NOT EXISTS idx_macchg_key    ON mac_change_history(device_key_mac);
        CREATE INDEX IF NOT EXISTS idx_macchg_time   ON mac_change_history(timestamp);

        CREATE INDEX IF NOT EXISTS idx_devices_mac_type     ON devices(mac_type);
        CREATE INDEX IF NOT EXISTS idx_devices_perm_verified ON devices(permanent_mac_verified);
        """
    )


MIGRATIONS: Dict[int, Callable[[sqlite3.Connection], None]] = {
    1: _v1_initial,
    2: _v2_add_last_ip_change,
    3: _v3_dual_mac,
}


def _get_user_version(conn: sqlite3.Connection) -> int:
    """Read the current schema version."""
    try:
        row = conn.execute(_SQL_SELECT_SCHEMA_VERSION).fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except sqlite3.OperationalError:
        # Schema version table does not exist yet
        conn.execute(_SQL_CREATE_SCHEMA_VERSION)
        return 0


def run_migrations(conn: sqlite3.Connection) -> int:
    """
    Apply all pending migrations.

    Returns the new schema version.
    """
    current = _get_user_version(conn)
    target = max(MIGRATIONS)
    if current >= target:
        logger.debug("Schema already at v%d", current)
        return current

    pending: List[int] = sorted(v for v in MIGRATIONS if v > current)
    logger.info("Applying migrations: %s", pending)

    try:
        for version in pending:
            migration = MIGRATIONS[version]
            with conn:  # transactional
                migration(conn)
                conn.execute(_SQL_INSERT_SCHEMA_VERSION, (version,))
            logger.info("Migration v%d applied", version)
        return target
    except sqlite3.Error as exc:
        raise DatabaseError(f"Migration failed: {exc}", cause=exc) from exc
