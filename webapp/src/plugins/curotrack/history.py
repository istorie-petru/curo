"""Curotrack's part of the API history: one library entry with its ratings and a show's seasons.

The snapshots and restores of api_history (the undoable changes made through the API and MCP) for Curotrack's entries; they register
themselves in api_history.SNAPSHOTS and RESTORES, so the hub's history never reads Curotrack's tables (MG-3).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ... import db
from ...api_history import RESTORES, SNAPSHOTS, _put_rows, _rows


def _library(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM citations WHERE uid = ?", (uid,)).fetchone()
    if row is None:
        return None
    return {"row": dict(row), "ratings": _rows(conn, "SELECT * FROM citation_ratings WHERE citation_uid = ? ORDER BY criterion_uid", (uid,)),
            "seasons": _rows(conn, "SELECT * FROM track_seasons WHERE citation_uid = ? ORDER BY number", (uid,)),
            "shows": _rows(conn, "SELECT * FROM track_shows WHERE citation_uid = ?", (uid,))}


def _restore_library(conn: sqlite3.Connection, uid: str, snap: dict[str, Any] | None) -> None:
    from . import media_books

    if snap is None:
        media_books.delete_work(conn, uid)
        db.delete_citation(conn, uid)
        return
    conn.execute("DELETE FROM citation_ratings WHERE citation_uid = ?", (uid,))
    _put_rows(conn, "citations", [snap["row"]])
    _put_rows(conn, "citation_ratings", snap["ratings"])
    if "seasons" in snap:  # a snapshot taken before seasons (2026-12-31) leaves them as they are
        conn.execute("DELETE FROM track_seasons WHERE citation_uid = ?", (uid,))
        conn.execute("DELETE FROM track_shows WHERE citation_uid = ?", (uid,))
        _put_rows(conn, "track_seasons", snap["seasons"])
        _put_rows(conn, "track_shows", snap.get("shows") or [])
    conn.commit()
    media_books.push(conn, uid)


def totals(conn: sqlite3.Connection) -> tuple[int, str | None]:
    """How many entries there are and when one last changed, for a backup's comparison."""
    n, latest = conn.execute("SELECT count(*), max(updated_at) FROM citations").fetchone()
    return n, latest


SNAPSHOTS["library"] = _library
RESTORES["library"] = _restore_library
