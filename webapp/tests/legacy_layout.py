"""A database laid out as before migration 194: Curotrack's tables still inside Curo's database, nothing attached.

The migrations up to 193 were written for that layout, and Curodav's databases come over in it, so their tests run on one.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src import curotrack_move, db


def make(path: Path) -> Path:
    """A new database at `path`, then Curotrack's tables put back into it (its own file set aside)."""
    with db.connect(path):
        pass
    curotrack_move.revert(path)
    return path


def connect(path: Path) -> sqlite3.Connection:
    """A plain connection, as the migrations get one before Curotrack's database is opened beside it."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def opened(path: Path) -> sqlite3.Connection:
    return connect(make(path))
