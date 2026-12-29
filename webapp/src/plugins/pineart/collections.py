"""Collections (István 2026-12-26): the infinite feed and the boards, filtered to one tag. Pineart starts with three, Art, Pictures
and Inspiration, each on the tag of the same name. A collection is only a named view of a tag: the pictures and the tag stay
when one is renamed or deleted, and "Everything" (no collection) always shows the whole collection.

A tag category can sort into one collection (art_categories.collection): a picture with any tag of that category shows in it too,
as if it had the collection's tag; the web page reads it from the categories it is sent (pineart.js, inCollection).

The Pictures collection's tag is also the one a new photo with camera details gets (art.add), so a photo you took lands in it.
"""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from ... import modules

DEFAULTS = (("art", "Art", "Art"), ("pictures", "Pictures", "Pictures"), ("inspiration", "Inspiration", "Inspiration"))
PHOTOS = "pictures"  # the default collection whose tag a photo with camera details gets
MOST = 20  # more would not fit the sidebar; a tag search does the rest


def _schema(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS art_collections (uid TEXT PRIMARY KEY, name TEXT NOT NULL, tag TEXT NOT NULL COLLATE NOCASE,
                    position INTEGER NOT NULL DEFAULT 0)""")
    if conn.execute("SELECT COUNT(*) FROM art_collections").fetchone()[0] == 0:
        conn.executemany("INSERT INTO art_collections (uid, name, tag, position) VALUES (?, ?, ?, ?)",
                         [(uid, name, tag, n) for n, (uid, name, tag) in enumerate(DEFAULTS)])


modules.migration("art", "005_collections", _schema)


def listed(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute("SELECT uid, name, tag FROM art_collections ORDER BY position, name COLLATE NOCASE")]


def photo_tag(conn: sqlite3.Connection) -> str:
    """The tag a new photo with camera details gets: the Pictures collection's, or none once that collection is deleted."""
    row = conn.execute("SELECT tag FROM art_collections WHERE uid = ?", (PHOTOS,)).fetchone()
    return row["tag"] if row else ""


def _clean(value: Any, what: str) -> str:
    text = " ".join(str(value or "").split())[:100]
    if not text:
        raise ValueError(f"A collection needs a {what}")
    if "," in text:
        raise ValueError("A tag cannot hold a comma")
    return text


def save(conn: sqlite3.Connection, uid: str, fields: dict[str, Any]) -> str:
    """Adds a collection (no uid) or changes one. A new one needs a name; its tag is the name unless one is given."""
    if uid:
        row = conn.execute("SELECT * FROM art_collections WHERE uid = ?", (uid,)).fetchone()
        if row is None:
            raise KeyError(uid)
        name = _clean(fields["name"], "name") if fields.get("name") is not None else row["name"]
        tag = _clean(fields["tag"], "tag") if fields.get("tag") is not None else row["tag"]
    else:
        if conn.execute("SELECT COUNT(*) FROM art_collections").fetchone()[0] >= MOST:
            raise ValueError(f"Pineart keeps at most {MOST} collections")
        name = _clean(fields.get("name"), "name")
        tag = _clean(fields.get("tag") or name, "tag")
        uid = str(uuid.uuid4())
    clash = conn.execute("SELECT name FROM art_collections WHERE tag = ? AND uid != ?", (tag, uid)).fetchone()
    if clash:
        raise ValueError(f"The collection {clash['name']} already shows the tag {tag}")
    conn.execute("INSERT OR IGNORE INTO art_tags (name) VALUES (?)", (tag,))  # so the tag exists for pickers before any picture has it
    if conn.execute("SELECT 1 FROM art_collections WHERE uid = ?", (uid,)).fetchone():
        conn.execute("UPDATE art_collections SET name = ?, tag = (SELECT name FROM art_tags WHERE name = ?) WHERE uid = ?", (name, tag, uid))
    else:
        position = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM art_collections").fetchone()[0]
        conn.execute("INSERT INTO art_collections (uid, name, tag, position) VALUES (?, ?, (SELECT name FROM art_tags WHERE name = ?), ?)",
                     (uid, name, tag, position))
    if "position" in fields and fields["position"] is not None:
        order = [r["uid"] for r in conn.execute("SELECT uid FROM art_collections WHERE uid != ? ORDER BY position", (uid,))]
        order.insert(max(0, min(int(fields["position"]), len(order))), uid)
        conn.executemany("UPDATE art_collections SET position = ? WHERE uid = ?", [(n, u) for n, u in enumerate(order)])
    conn.commit()
    return uid


def delete(conn: sqlite3.Connection, uid: str) -> None:
    """Forgets a collection; its pictures and its tag stay, and the categories that sorted into it sort into none."""
    if conn.execute("DELETE FROM art_collections WHERE uid = ?", (uid,)).rowcount == 0:
        raise KeyError(uid)
    conn.execute("UPDATE art_categories SET collection = '' WHERE collection = ?", (uid,))
    conn.commit()
