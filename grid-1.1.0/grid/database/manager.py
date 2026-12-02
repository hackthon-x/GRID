"""
SQLite database manager for GRID.

Encapsulates connection handling, migrations, and CRUD operations for devices,
device history, network events, trusted devices, and scan runs. All write
operations run inside transactions and convert sqlite3 errors into
DatabaseError.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, List, Optional

from grid.core.errors import DatabaseError
from grid.core.logging import get_logger
from grid.database.migrations import run_migrations
from grid.database.models import (
    Device,
    DeviceHistory,
    MacChangeRecord,
    NetworkEvent,
    TrustedDevice,
)
from grid.discovery.mac_analysis import normalize_mac, is_identity_placeholder

logger = get_logger("database.manager")


class DatabaseManager:
    """Thread-safe SQLite manager.

    SQLite objects created in one thread can only be used in that same thread,
    so this manager opens a fresh connection per thread via the connection
    context manager. The `check_same_thread=False` flag is NOT used: we want
    SQLite to enforce thread isolation.
    """

    def __init__(self, db_path: str):
        self.db_path = str(db_path)
        self._initialize()

    # ------------------------------------------------------------------ init
    def _initialize(self) -> None:
        """Create the database file, tables, and indexes if needed."""
        try:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("PRAGMA foreign_keys=ON")
                run_migrations(conn)
            logger.info("Database ready at %s", self.db_path)
        except sqlite3.Error as exc:
            raise DatabaseError(f"Cannot initialize database: {exc}", cause=exc) from exc

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a short-lived connection; commit on success, rollback on error."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ================================================================== devices
    def upsert_device(self, device: Device) -> Device:
        """
        Insert a new device or update an existing one keyed by the identity
        MAC (devices.mac).

        Dual-MAC rules enforced here:
        * ``permanent_mac`` is NEVER overwritten by empty or unverified
          values once it has been stored as verified; only a new VERIFIED
          value may replace a verified one, and every change is recorded.
        * current MAC changes are recorded in device_history AND in
          mac_change_history; the caller finds a MacChangeRecord on
          ``device.last_mac_change`` after the call.
        * detection_method / network_interface are refreshed only with
          non-empty values (existing data is never blanked out).

        Returns the persisted Device with id set.
        """
        now = datetime.now().isoformat(timespec="seconds")
        try:
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT * FROM devices WHERE mac = ?", (device.mac,)
                ).fetchone()

                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO devices
                            (mac, ip, hostname, vendor, device_type, os_guess,
                             is_trusted, first_seen, last_seen, is_online,
                             notes, label,
                             current_mac, permanent_mac, mac_type,
                             permanent_mac_source, permanent_mac_verified,
                             mac_observed, detection_method, network_interface)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                                ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            device.mac, device.ip, device.hostname, device.vendor,
                            device.device_type, device.os_guess, int(device.is_trusted),
                            now, now, int(device.is_online), device.notes, device.label,
                            device.current_mac,
                            device.permanent_mac,
                            device.mac_type or "Unknown",
                            device.permanent_mac_source,
                            int(device.permanent_mac_verified),
                            int(device.mac_observed),
                            device.detection_method,
                            device.network_interface,
                        ),
                    )
                    device.id = conn.execute(
                        "SELECT last_insert_rowid()"
                    ).fetchone()[0]
                    device.first_seen = now
                    device.last_seen = now
                    logger.info("New device stored: %s (%s)", device.mac, device.ip)
                    return device

                # Existing device - track changes
                tracked = ("ip", "hostname", "vendor", "device_type", "os_guess")
                device_id = existing["id"]
                updates: List[tuple] = []
                history_rows: List[tuple] = []

                for field in tracked:
                    old = str(existing[field] or "")
                    new = str(getattr(device, field) or "")
                    if new and new != old:
                        updates.append((field, new))
                        history_rows.append(
                            (device_id, device.mac, field, old, new, now)
                        )

                # ------------------------------------------------ dual MAC
                old_current = str(existing["current_mac"] or "")
                new_current = str(device.current_mac or "")
                if device.mac_observed and new_current and new_current != old_current:
                    updates.append(("current_mac", new_current))
                    updates.append(("mac_observed", 1))
                    history_rows.append(
                        (device_id, device.mac, "current_mac", old_current, new_current, now)
                    )
                    device.last_mac_change = MacChangeRecord(
                        device_id=device_id,
                        device_key_mac=device.mac,
                        old_current_mac=old_current,
                        new_current_mac=new_current,
                        old_ip=str(existing["ip"] or ""),
                        new_ip=str(device.ip or ""),
                        mac_type=device.mac_type,
                        detected_via="scan",
                        timestamp=now,
                        note="Current MAC address changed for this device record.",
                    )

                # Permanent MAC protection: only verified data may overwrite
                # verified data; unverified fills a blank; nothing erases.
                old_permanent = str(existing["permanent_mac"] or "")
                old_perm_verified = bool(existing["permanent_mac_verified"])
                new_permanent = normalize_mac(device.permanent_mac or "")
                new_perm_verified = bool(device.permanent_mac_verified)
                if new_permanent and new_permanent != old_permanent:
                    if old_perm_verified and not new_perm_verified:
                        # Refuse: keep verified value, ignore unverified update.
                        logger.info(
                            "Kept verified permanent MAC %s for %s; refused "
                            "unverified update %s",
                            old_permanent, device.mac, new_permanent,
                        )
                    else:
                        updates.append(("permanent_mac", new_permanent))
                        updates.append(("permanent_mac_source", device.permanent_mac_source))
                        updates.append(("permanent_mac_verified", int(new_perm_verified)))
                        history_rows.append(
                            (device_id, device.mac, "permanent_mac",
                             old_permanent, new_permanent, now)
                        )
                        self._insert_mac_change(conn, MacChangeRecord(
                            device_id=device_id,
                            device_key_mac=device.mac,
                            old_permanent_mac=old_permanent,
                            new_permanent_mac=new_permanent,
                            old_ip=str(existing["ip"] or ""),
                            new_ip=str(device.ip or ""),
                            mac_type=device.mac_type,
                            detected_via="scan",
                            verified_change=True,
                            timestamp=now,
                            note=(
                                "Permanent MAC verified." if new_perm_verified
                                else "Permanent MAC updated from an unverified source."
                            ),
                        ))
                elif (not old_perm_verified and new_perm_verified
                      and old_permanent and new_permanent == old_permanent):
                    # Same value, newly verified - upgrade the trust level.
                    updates.append(("permanent_mac_verified", 1))
                    updates.append(("permanent_mac_source", device.permanent_mac_source))

                if device.mac_type and device.mac_type != str(existing["mac_type"] or ""):
                    updates.append(("mac_type", device.mac_type))
                if device.detection_method and \
                        device.detection_method != str(existing["detection_method"] or ""):
                    updates.append(("detection_method", device.detection_method))
                if device.network_interface and \
                        device.network_interface != str(existing["network_interface"] or ""):
                    updates.append(("network_interface", device.network_interface))
                if not old_current and not new_current and not device.mac_observed \
                        and not bool(existing["mac_observed"]):
                    pass  # still no MAC observed - keep honest state

                # online status change is also tracked in events but not history
                if device.is_online != bool(existing["is_online"]):
                    updates.append(("is_online", int(device.is_online)))

                if device.label and device.label != existing["label"]:
                    updates.append(("label", device.label))
                if device.notes and device.notes != existing["notes"]:
                    updates.append(("notes", device.notes))

                updates.append(("last_seen", now))

                # Identifiers (column names) cannot be passed as bound SQL
                # parameters, so allowlist them against the actual table
                # schema before building the statement (CWE-89 hardening:
                # no externally influenced name can reach the SQL text).
                valid_cols = {
                    row[1] for row in conn.execute("PRAGMA table_info(devices)")
                }
                for col, _ in updates:
                    if col not in valid_cols:
                        raise DatabaseError(
                            "upsert_device refused unknown column: " + repr(col)
                        )

                if updates:
                    set_clause = ", ".join(col + " = ?" for col, _ in updates)
                    values = [v for _, v in updates] + [device_id]
                    sql = "UPDATE devices SET " + set_clause + " WHERE id = ?"
                    conn.execute(sql, values)

                if history_rows:
                    conn.executemany(
                        """
                        INSERT INTO device_history
                            (device_id, mac, field_name, old_value, new_value, timestamp)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        history_rows,
                    )

                if device.last_mac_change is not None:
                    self._insert_mac_change(conn, device.last_mac_change)

                device.id = device_id
                device.first_seen = existing["first_seen"]
                device.last_seen = now
                return device
        except sqlite3.Error as exc:
            raise DatabaseError(f"upsert_device failed: {exc}", cause=exc) from exc

    @staticmethod
    def _insert_mac_change(conn: sqlite3.Connection, change: MacChangeRecord) -> None:
        """Persist one structured MAC change record."""
        conn.execute(
            """
            INSERT INTO mac_change_history
                (device_id, device_key_mac, old_current_mac, new_current_mac,
                 old_permanent_mac, new_permanent_mac, old_ip, new_ip,
                 mac_type, detected_via, verified_change, timestamp, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                change.device_id, change.device_key_mac,
                change.old_current_mac, change.new_current_mac,
                change.old_permanent_mac, change.new_permanent_mac,
                change.old_ip, change.new_ip, change.mac_type,
                change.detected_via, int(change.verified_change),
                change.timestamp, change.note,
            ),
        )

    def record_mac_change(self, change: MacChangeRecord) -> int:
        """Store a caller-built MAC change record (e.g. suspected rotation)."""
        try:
            with self._connect() as conn:
                self._insert_mac_change(conn, change)
                row = conn.execute("SELECT last_insert_rowid()").fetchone()
                return int(row[0])
        except sqlite3.Error as exc:
            raise DatabaseError(f"record_mac_change failed: {exc}", cause=exc) from exc

    def get_mac_change_history(
        self, device_id: int, limit: int = 50
    ) -> List[MacChangeRecord]:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT * FROM mac_change_history
                    WHERE device_id = ? OR device_key_mac =
                        (SELECT mac FROM devices WHERE id = ?)
                    ORDER BY timestamp DESC
                    LIMIT ?
                    """,
                    (device_id, device_id, limit),
                ).fetchall()
                records = []
                for r in rows:
                    records.append(MacChangeRecord(
                        id=r["id"],
                        device_id=r["device_id"],
                        device_key_mac=r["device_key_mac"],
                        old_current_mac=r["old_current_mac"],
                        new_current_mac=r["new_current_mac"],
                        old_permanent_mac=r["old_permanent_mac"],
                        new_permanent_mac=r["new_permanent_mac"],
                        old_ip=r["old_ip"],
                        new_ip=r["new_ip"],
                        mac_type=r["mac_type"],
                        detected_via=r["detected_via"],
                        verified_change=bool(r["verified_change"]),
                        timestamp=r["timestamp"],
                        note=r["note"],
                    ))
                return records
        except sqlite3.Error as exc:
            raise DatabaseError(
                f"get_mac_change_history failed: {exc}", cause=exc
            ) from exc

    def find_duplicate_current_macs(self) -> List[dict]:
        """Report current MACs stored on more than one device row.

        GRID deliberately keeps such devices as separate records; this query
        only powers warnings and reports.
        """
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT d.current_mac AS mac, COUNT(*) AS occurrences,
                           GROUP_CONCAT(d.ip) AS ips
                    FROM devices d
                    WHERE d.mac_observed = 1 AND d.current_mac != ''
                    GROUP BY d.current_mac
                    HAVING COUNT(*) > 1
                    """
                ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(
                f"find_duplicate_current_macs failed: {exc}", cause=exc
            ) from exc

    def count_mac_stats(self) -> dict:
        """Counts for dashboard/report summaries keyed by MAC type/verification."""
        try:
            with self._connect() as conn:
                stats = {
                    "verified": conn.execute(
                        "SELECT COUNT(*) FROM devices WHERE permanent_mac_verified = 1"
                    ).fetchone()[0],
                    "permanent": conn.execute(
                        "SELECT COUNT(*) FROM devices WHERE mac_type = 'Permanent'"
                    ).fetchone()[0],
                    "randomized_suspected": conn.execute(
                        "SELECT COUNT(*) FROM devices WHERE mac_type = 'Randomized (suspected)'"
                    ).fetchone()[0],
                    "locally_administered": conn.execute(
                        "SELECT COUNT(*) FROM devices WHERE mac_type = 'Locally Administered'"
                    ).fetchone()[0],
                    "unverified": conn.execute(
                        "SELECT COUNT(*) FROM devices WHERE mac_type = 'Unverified'"
                    ).fetchone()[0],
                    "no_mac_observed": conn.execute(
                        "SELECT COUNT(*) FROM devices WHERE mac_observed = 0"
                    ).fetchone()[0],
                    "permanent_available": conn.execute(
                        "SELECT COUNT(*) FROM devices WHERE permanent_mac != ''"
                    ).fetchone()[0],
                }
                return stats
        except sqlite3.Error as exc:
            raise DatabaseError(f"count_mac_stats failed: {exc}", cause=exc) from exc

    def get_device_by_mac(self, mac: str) -> Optional[Device]:
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM devices WHERE mac = ?", (mac,)
                ).fetchone()
                return self._row_to_device(row) if row else None
        except sqlite3.Error as exc:
            raise DatabaseError(f"get_device_by_mac failed: {exc}", cause=exc) from exc

    def get_device(self, device_id: int) -> Optional[Device]:
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM devices WHERE id = ?", (device_id,)
                ).fetchone()
                return self._row_to_device(row) if row else None
        except sqlite3.Error as exc:
            raise DatabaseError(f"get_device failed: {exc}", cause=exc) from exc

    def list_devices(self, online_only: bool = False) -> List[Device]:
        try:
            with self._connect() as conn:
                if online_only:
                    rows = conn.execute(
                        "SELECT * FROM devices WHERE is_online = 1 ORDER BY ip"
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM devices ORDER BY is_online DESC, ip"
                    ).fetchall()
                return [self._row_to_device(r) for r in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"list_devices failed: {exc}", cause=exc) from exc

    def set_device_trusted(self, device_id: int, trusted: bool, label: str = "") -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    "UPDATE devices SET is_trusted = ? WHERE id = ?",
                    (int(trusted), device_id),
                )
                row = conn.execute(
                    "SELECT mac FROM devices WHERE id = ?", (device_id,)
                ).fetchone()
                if not row:
                    return
                mac = row["mac"]
                if trusted:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO trusted_devices (mac, label, added_at)
                        VALUES (?, ?, ?)
                        """,
                        (mac, label, datetime.now().isoformat(timespec="seconds")),
                    )
                else:
                    conn.execute(
                        "DELETE FROM trusted_devices WHERE mac = ?", (mac,)
                    )
        except sqlite3.Error as exc:
            raise DatabaseError(f"set_device_trusted failed: {exc}", cause=exc) from exc

    def update_device_label(self, device_id: int, label: str) -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    "UPDATE devices SET label = ? WHERE id = ?", (label, device_id)
                )
        except sqlite3.Error as exc:
            raise DatabaseError(f"update_device_label failed: {exc}", cause=exc) from exc

    def delete_device(self, device_id: int) -> None:
        try:
            with self._connect() as conn:
                conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))
        except sqlite3.Error as exc:
            raise DatabaseError(f"delete_device failed: {exc}", cause=exc) from exc

    def mark_all_offline(self) -> None:
        """Mark every known device offline (used at the start of a scan)."""
        try:
            with self._connect() as conn:
                conn.execute("UPDATE devices SET is_online = 0")
        except sqlite3.Error as exc:
            raise DatabaseError(f"mark_all_offline failed: {exc}", cause=exc) from exc

    def count_devices(self) -> dict:
        """Return summary counts for dashboard stat cards."""
        try:
            with self._connect() as conn:
                total = conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
                online = conn.execute(
                    "SELECT COUNT(*) FROM devices WHERE is_online = 1"
                ).fetchone()[0]
                trusted = conn.execute(
                    "SELECT COUNT(*) FROM devices WHERE is_trusted = 1"
                ).fetchone()[0]
                unknown = conn.execute(
                    "SELECT COUNT(*) FROM devices WHERE is_trusted = 0"
                ).fetchone()[0]
                return {
                    "total": total,
                    "online": online,
                    "offline": total - online,
                    "trusted": trusted,
                    "unknown": unknown,
                }
        except sqlite3.Error as exc:
            raise DatabaseError(f"count_devices failed: {exc}", cause=exc) from exc

    # ================================================================== history
    def get_device_history(self, device_id: int, limit: int = 100) -> List[DeviceHistory]:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT * FROM device_history
                    WHERE device_id = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                    """,
                    (device_id, limit),
                ).fetchall()
                return [self._row_to_history(r) for r in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"get_device_history failed: {exc}", cause=exc) from exc

    # ================================================================== events
    def add_event(self, event: NetworkEvent) -> int:
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO network_events
                        (event_type, severity, message, mac, ip, timestamp, acknowledged)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.event_type, event.severity, event.message,
                        event.mac, event.ip, event.timestamp,
                        int(event.acknowledged),
                    ),
                )
                return int(cur.lastrowid)
        except sqlite3.Error as exc:
            raise DatabaseError(f"add_event failed: {exc}", cause=exc) from exc

    def list_events(self, limit: int = 200, unacknowledged_only: bool = False) -> List[NetworkEvent]:
        try:
            with self._connect() as conn:
                if unacknowledged_only:
                    rows = conn.execute(
                        """
                        SELECT * FROM network_events
                        WHERE acknowledged = 0
                        ORDER BY timestamp DESC
                        LIMIT ?
                        """,
                        (limit,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        "SELECT * FROM network_events ORDER BY timestamp DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                return [self._row_to_event(r) for r in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"list_events failed: {exc}", cause=exc) from exc

    def acknowledge_event(self, event_id: int) -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    "UPDATE network_events SET acknowledged = 1 WHERE id = ?",
                    (event_id,),
                )
        except sqlite3.Error as exc:
            raise DatabaseError(f"acknowledge_event failed: {exc}", cause=exc) from exc

    def acknowledge_all_events(self) -> None:
        try:
            with self._connect() as conn:
                conn.execute("UPDATE network_events SET acknowledged = 1")
        except sqlite3.Error as exc:
            raise DatabaseError(f"acknowledge_all_events failed: {exc}", cause=exc) from exc

    # ================================================================== trusted
    def list_trusted_devices(self) -> List[TrustedDevice]:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM trusted_devices ORDER BY added_at DESC"
                ).fetchall()
                return [self._row_to_trusted(r) for r in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"list_trusted_devices failed: {exc}", cause=exc) from exc

    # ================================================================== scan runs
    def start_scan_run(self, interface: str, cidr: str) -> int:
        try:
            with self._connect() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO scan_runs (started_at, interface, cidr, status)
                    VALUES (?, ?, ?, 'running')
                    """,
                    (datetime.now().isoformat(timespec="seconds"), interface, cidr),
                )
                return int(cur.lastrowid)
        except sqlite3.Error as exc:
            raise DatabaseError(f"start_scan_run failed: {exc}", cause=exc) from exc

    def finish_scan_run(self, run_id: int, devices_found: int, status: str = "completed") -> None:
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    UPDATE scan_runs
                    SET finished_at = ?, devices_found = ?, status = ?
                    WHERE id = ?
                    """,
                    (
                        datetime.now().isoformat(timespec="seconds"),
                        devices_found, status, run_id,
                    ),
                )
        except sqlite3.Error as exc:
            raise DatabaseError(f"finish_scan_run failed: {exc}", cause=exc) from exc

    def list_scan_runs(self, limit: int = 50) -> List[dict]:
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM scan_runs ORDER BY started_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"list_scan_runs failed: {exc}", cause=exc) from exc

    # ================================================================== helpers
    @staticmethod
    def _row_to_device(row: sqlite3.Row) -> Device:
        keys = set(row.keys())

        def _get(name, default=""):
            return row[name] if name in keys else default

        return Device(
            id=row["id"],
            mac=row["mac"],
            ip=row["ip"],
            hostname=row["hostname"],
            vendor=row["vendor"],
            device_type=row["device_type"],
            os_guess=row["os_guess"],
            is_trusted=bool(row["is_trusted"]),
            first_seen=row["first_seen"],
            last_seen=row["last_seen"],
            is_online=bool(row["is_online"]),
            notes=_get("notes", ""),
            label=row["label"],
            current_mac=_get("current_mac", ""),
            permanent_mac=_get("permanent_mac", ""),
            mac_type=_get("mac_type", "Unknown"),
            permanent_mac_source=_get("permanent_mac_source", ""),
            permanent_mac_verified=bool(_get("permanent_mac_verified", 0)),
            mac_observed=bool(_get("mac_observed", 0)),
            detection_method=_get("detection_method", ""),
            network_interface=_get("network_interface", ""),
        )

    @staticmethod
    def _row_to_history(row: sqlite3.Row) -> DeviceHistory:
        return DeviceHistory(
            id=row["id"], device_id=row["device_id"], mac=row["mac"],
            field_name=row["field_name"], old_value=row["old_value"],
            new_value=row["new_value"], timestamp=row["timestamp"],
        )

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> NetworkEvent:
        return NetworkEvent(
            id=row["id"], event_type=row["event_type"], severity=row["severity"],
            message=row["message"], mac=row["mac"], ip=row["ip"],
            timestamp=row["timestamp"], acknowledged=bool(row["acknowledged"]),
        )

    @staticmethod
    def _row_to_trusted(row: sqlite3.Row) -> TrustedDevice:
        return TrustedDevice(
            id=row["id"], mac=row["mac"], label=row["label"], added_at=row["added_at"],
        )
