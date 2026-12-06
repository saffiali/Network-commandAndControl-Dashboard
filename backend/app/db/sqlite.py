"""Thread-safe local SQLite repository for profiles, pauses, and admin settings."""

from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Iterator


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS admin_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS device_profiles (
    device_key TEXT PRIMARY KEY,
    display_name TEXT NOT NULL DEFAULT '',
    profile_tag TEXT NOT NULL DEFAULT 'Unassigned',
    device_type TEXT NOT NULL DEFAULT 'device',
    owner_name TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS timed_pauses (
    device_key TEXT PRIMARY KEY,
    client_identifier TEXT NOT NULL,
    paused_until INTEGER,
    reason TEXT NOT NULL DEFAULT '',
    previous_groups_json TEXT NOT NULL DEFAULT '[0]',
    synced_clients_json TEXT NOT NULL DEFAULT '[]',
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS custom_domain_meta (
    domain_key TEXT PRIMARY KEY,
    label TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'Custom',
    scope_label TEXT NOT NULL DEFAULT 'Global',
    created_at INTEGER NOT NULL
);
"""


class LocalStore:
    """Thread-isolated SQLite persistence using per-operation connections."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
        self.initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self._write_lock, self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            existing_cols = {
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(timed_pauses)").fetchall()
            }
            if "previous_groups_json" not in existing_cols:
                conn.execute(
                    "ALTER TABLE timed_pauses ADD COLUMN previous_groups_json TEXT NOT NULL DEFAULT '[0]'"
                )
            if "synced_clients_json" not in existing_cols:
                conn.execute(
                    "ALTER TABLE timed_pauses ADD COLUMN synced_clients_json TEXT NOT NULL DEFAULT '[]'"
                )

    # --- Key-Value Admin Settings ---

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM admin_settings WHERE key = ?", (key,)
            ).fetchone()
            return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        now = int(time.time())
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO admin_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, value, now),
            )

    # --- Device Profiles ---

    def list_device_profiles(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM device_profiles").fetchall()
            return {str(r["device_key"]): dict(r) for r in rows}

    def get_device_profile(self, device_key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM device_profiles WHERE device_key = ?",
                (device_key.lower(),),
            ).fetchone()
            return dict(row) if row else None

    def upsert_device_profile(
        self,
        device_key: str,
        display_name: str,
        profile_tag: str = "Unassigned",
        device_type: str = "device",
        owner_name: str = "",
        notes: str = "",
    ) -> dict[str, Any]:
        normalized = device_key.strip().lower()
        now = int(time.time())
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO device_profiles (
                    device_key, display_name, profile_tag, device_type, owner_name, notes, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_key) DO UPDATE SET
                    display_name = excluded.display_name,
                    profile_tag = excluded.profile_tag,
                    device_type = excluded.device_type,
                    owner_name = excluded.owner_name,
                    notes = excluded.notes,
                    updated_at = excluded.updated_at
                """,
                (
                    normalized,
                    display_name.strip(),
                    profile_tag.strip() or "Unassigned",
                    device_type.strip() or "device",
                    owner_name.strip(),
                    notes.strip(),
                    now,
                ),
            )
        return self.get_device_profile(normalized) or {}

    # --- Timed Internet Pauses ---

    def set_timed_pause(
        self,
        device_key: str,
        client_identifier: str,
        paused_until: int | None,
        reason: str = "",
        previous_groups: list[int] | None = None,
        synced_clients: list[dict[str, Any]] | None = None,
    ) -> None:
        normalized = device_key.strip().lower()
        now = int(time.time())
        prev_json = json.dumps(sorted(set(previous_groups or [0])))
        synced_json = json.dumps(synced_clients or [])
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO timed_pauses (
                    device_key, client_identifier, paused_until, reason,
                    previous_groups_json, synced_clients_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(device_key) DO UPDATE SET
                    client_identifier = excluded.client_identifier,
                    paused_until = excluded.paused_until,
                    reason = excluded.reason,
                    previous_groups_json = excluded.previous_groups_json,
                    synced_clients_json = excluded.synced_clients_json,
                    created_at = excluded.created_at
                """,
                (
                    normalized,
                    client_identifier,
                    paused_until,
                    reason.strip(),
                    prev_json,
                    synced_json,
                    now,
                ),
            )

    def get_timed_pause(self, device_key: str) -> dict[str, Any] | None:
        normalized = device_key.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM timed_pauses WHERE device_key = ?", (normalized,)
            ).fetchone()
            return dict(row) if row else None

    def remove_timed_pause(self, device_key: str) -> None:
        normalized = device_key.strip().lower()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                "DELETE FROM timed_pauses WHERE device_key = ?", (normalized,)
            )

    def list_timed_pauses(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM timed_pauses").fetchall()
            return {str(r["device_key"]): dict(r) for r in rows}

    def list_expired_pauses(self, now_ts: int | None = None) -> list[dict[str, Any]]:
        ts = int(time.time()) if now_ts is None else now_ts
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM timed_pauses
                WHERE paused_until IS NOT NULL AND paused_until <= ?
                """,
                (ts,),
            ).fetchall()
            return [dict(r) for r in rows]

    # --- Custom Domain Rule Metadata ---

    def save_custom_domain_meta(
        self,
        domain_key: str,
        label: str = "",
        category: str = "Custom",
        scope_label: str = "Global",
    ) -> None:
        now = int(time.time())
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO custom_domain_meta (domain_key, label, category, scope_label, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(domain_key) DO UPDATE SET
                    label = excluded.label,
                    category = excluded.category,
                    scope_label = excluded.scope_label
                """,
                (domain_key, label.strip(), category.strip(), scope_label.strip(), now),
            )

    def delete_custom_domain_meta(self, domain_key: str) -> None:
        with self._write_lock, self._connect() as conn:
            conn.execute(
                "DELETE FROM custom_domain_meta WHERE domain_key = ?", (domain_key,)
            )

    def list_custom_domain_meta(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM custom_domain_meta").fetchall()
            return {str(r["domain_key"]): dict(r) for r in rows}
