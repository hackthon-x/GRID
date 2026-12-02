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
from grid.database.models import Device, DeviceHistory, NetworkEvent, TrustedDevice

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
        Insert a new device or update an existing one keyed by MAC.

        Detects field changes and writes DeviceHistory records for tracked
        fields. Returns the persisted Device with id set.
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
                             notes, label)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            device.mac, device.ip, device.hostname, device.vendor,
                            device.device_type, device.os_guess, int(device.is_trusted),
                            now, now, int(device.is_online), device.notes, device.label,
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

                device.id = device_id
                device.first_seen = existing["first_seen"]
                device.last_seen = now
                return device
        except sqlite3.Error as exc:
            raise DatabaseError(f"upsert_device failed: {exc}", cause=exc) from exc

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
            notes=row["notes"] if "notes" in row.keys() else "",
            label=row["label"],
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
