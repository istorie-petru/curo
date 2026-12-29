"""The signing secret, password hash, recovery token and the keys of other services live in an owner-only file next to
the database, not in it.

A backup, a pre-migration copy or an export of the database therefore never carries them.
A database with no file path (in memory) keeps them in app_meta."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import threading
from pathlib import Path

from . import db

FILE_NAME = "secrets.json"
KEYS = ("auth_session_secret", "auth_username", "auth_password_hash", "auth_recovery_token",
        "push_vapid_private_pem", "radicale_password", "syncthing_api_key")


def _path(conn: sqlite3.Connection) -> Path | None:
    row = conn.execute("PRAGMA database_list").fetchone()
    return Path(row[2]).parent / FILE_NAME if row and row[2] else None


def _read(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


# One change at a time: two requests that each read, change and write the file (a sign-in and a token renewal) would
# otherwise share one temporary name, and one of them failed with a 500, or lose the other's key.
_LOCK = threading.RLock()


def _write(path: Path, data: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")  # owner-only, its own name
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def has_login(db_path: str | Path) -> bool:
    """Whether an account is stored beside this database, without opening the database."""
    data = _read(Path(db_path).parent / FILE_NAME)
    return bool(data.get("auth_username") and data.get("auth_password_hash"))


def get(conn: sqlite3.Connection, key: str) -> str | None:
    path = _path(conn)
    if path is None:
        return db.get_app_meta(conn, key)
    return _read(path).get(key) or None


def put(conn: sqlite3.Connection, key: str, value: str) -> None:
    path = _path(conn)
    if path is None:
        db.set_app_meta(conn, key, value)
        return
    with _LOCK:
        data = _read(path)
        data[key] = value
        _write(path, data)


def remove(conn: sqlite3.Connection, key: str) -> None:
    path = _path(conn)
    if path is None:
        conn.execute("DELETE FROM app_meta WHERE key = ?", (key,))
        conn.commit()
        return
    with _LOCK:
        data = _read(path)
        if data.pop(key, None) is not None:
            _write(path, data)


def move_from_database(conn: sqlite3.Connection) -> None:
    """One-time move of the values out of app_meta; a value already in the file wins."""
    path = _path(conn)
    if path is None:
        return
    with _LOCK:
        data = _read(path)
        for key in KEYS:
            row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
            if row and row[0]:
                data.setdefault(key, row[0])
        if data:
            _write(path, data)
        conn.execute(f"DELETE FROM app_meta WHERE key IN ({', '.join('?' for _ in KEYS)})", KEYS)
