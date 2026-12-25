"""The shell database's migration series (curo.sqlite)."""

from __future__ import annotations

import sqlite3

from ..migrations import Migration


def _m1_meta_and_switches(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("CREATE TABLE plugin_state (key TEXT PRIMARY KEY, is_on INTEGER NOT NULL CHECK (is_on IN (0, 1)), changed_at INTEGER NOT NULL)")


SERIES = (
    Migration(1, "app_meta and plugin switches", _m1_meta_and_switches),
)


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO app_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
