"""Bookmarks in a book: a place with a label, kept apart from highlights.

Feature document: docs/canon.md (7. Library, reader and Plack)
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any


def add(conn: sqlite3.Connection, citation_uid: str, section: int, cfi: str, label: str, fraction: float, uid: str = "") -> str:
    uid = uid[:64] or str(uuid.uuid4())
    conn.execute("INSERT OR IGNORE INTO book_bookmarks (uid, citation_uid, section, cfi, label, fraction, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (uid, citation_uid, section, (cfi or "")[:2000], " ".join((label or "").split())[:200], max(0.0, min(1.0, float(fraction))),
                  datetime.now(timezone.utc).isoformat()))
    conn.commit()
    return uid


def listing(conn: sqlite3.Connection, citation_uid: str) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute("SELECT * FROM book_bookmarks WHERE citation_uid = ? ORDER BY fraction, created_at", (citation_uid,))]


def rename(conn: sqlite3.Connection, citation_uid: str, uid: str, label: str) -> bool:
    label = " ".join((label or "").split())[:200]
    if not label:
        return False
    cur = conn.execute("UPDATE book_bookmarks SET label = ? WHERE uid = ? AND citation_uid = ?", (label, uid, citation_uid))
    conn.commit()
    return cur.rowcount > 0


def remove(conn: sqlite3.Connection, citation_uid: str, uid: str) -> None:
    conn.execute("DELETE FROM book_bookmarks WHERE uid = ? AND citation_uid = ?", (uid, citation_uid))
    conn.commit()
