"""A database laid out as before the plugins had databases of their own: every plugin's tables inside Curo's database, nothing
attached (before migration 194 for Curotrack's, before plugin_db.move_waiting for the others').

The migrations up to 193 and the modules' migrations were written for that layout, and Curodav's databases come over in it, so their
tests run on one.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src import db, plugin_move


def make(path: Path) -> Path:
    """A new database at `path`, then every plugin's tables put back into it (their own files set aside)."""
    with db.connect(path):
        pass
    plugin_move.revert(path)
    return path


def connect(path: Path) -> sqlite3.Connection:
    """A plain connection, as the migrations get one before the plugins' databases are opened beside it."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def opened(path: Path) -> sqlite3.Connection:
    return connect(make(path))
