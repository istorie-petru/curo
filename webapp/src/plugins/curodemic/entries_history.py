"""Curodemic's part of the API history: one entry with its sections.

The snapshot and restore of api_history (the undoable changes made through the API and MCP) for Curodemic's entries; they register
themselves in api_history.SNAPSHOTS and RESTORES, so the hub's history never reads Curodemic's tables (MG-2).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ... import db
from ...api_history import RESTORES, SNAPSHOTS, _put_rows, _rows


def _entry(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM glossary_terms WHERE uid = ?", (uid,)).fetchone()
    if row is None:
        return None
    return {"row": dict(row), "sections": _rows(conn, "SELECT * FROM glossary_term_sections WHERE term_uid = ? ORDER BY position, rowid", (uid,))}


def _restore_entry(conn: sqlite3.Connection, uid: str, snap: dict[str, Any] | None) -> None:
    if snap is None:
        db.delete_glossary_term(conn, uid)
        return
    conn.execute("DELETE FROM glossary_term_sections WHERE term_uid = ?", (uid,))
    _put_rows(conn, "glossary_terms", [snap["row"]])
    _put_rows(conn, "glossary_term_sections", snap["sections"])
    conn.commit()


SNAPSHOTS["entry"] = _entry
RESTORES["entry"] = _restore_entry
