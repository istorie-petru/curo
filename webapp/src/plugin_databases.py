"""Databases that plugins keep beside Curo's own, attached to every connection Curo opens.

A plugin that owns its tables registers (schema name, attach) here; `attach_all` calls each one on a new connection, so SQL that names
one of its tables without a schema finds it in the plugin's file. The shell itself names no plugin: the plugins register themselves
when module_apps imports them.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

_ATTACH: dict[str, Callable[[sqlite3.Connection, Path], None]] = {}
_loaded = False


def register(schema: str, attach: Callable[[sqlite3.Connection, Path], None]) -> None:
    _ATTACH[schema] = attach


def schemas() -> list[str]:
    _load()
    return list(_ATTACH)


def _load() -> None:
    global _loaded
    if not _loaded:
        _loaded = True
        from . import module_apps  # noqa: F401  the plugins register their databases on import


def attach_all(conn: sqlite3.Connection, main_db: Path) -> None:
    _load()
    if conn.in_transaction:
        conn.commit()  # an ATTACH cannot run inside a transaction
    for attach in _ATTACH.values():
        attach(conn, main_db)


def files(conn: sqlite3.Connection) -> dict[str, Path]:
    """The attached plugin databases of a connection: {schema: file}."""
    return {r[1]: Path(r[2]) for r in conn.execute("PRAGMA database_list") if r[1] in _ATTACH and r[2]}
