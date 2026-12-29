"""What the rest of Curo may ask Curotrack about its library entries and their editions, so that no other part reads
Curotrack's tables by SQL (MG-3, table_owners): each function answers from Curotrack's own tables, and the caller never
names them. Moves with Curotrack into its plugin folder in MG-1.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any


def editions(conn: sqlite3.Connection, *, with_file: bool = False, order: str = "year") -> list[sqlite3.Row]:
    """Every edition (all columns), oldest year first (`order="year"`) or by when it was made (`order="made"`); `with_file` keeps
    only the editions that have a file to open."""
    where = " WHERE file_name != '' OR calibre_formats != ''" if with_file else ""
    by = "year, created_at, uid" if order == "year" else "created_at, uid"
    return conn.execute(f"SELECT * FROM citation_editions{where} ORDER BY {by}").fetchall()  # noqa: S608 (fixed clauses)


def entry_exists(conn: sqlite3.Connection, uid: str) -> bool:
    return conn.execute("SELECT 1 FROM citations WHERE uid = ?", (uid,)).fetchone() is not None


def entry_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM citations").fetchone()[0]


def has_entries(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM citations LIMIT 1").fetchone() is not None


def titles(conn: sqlite3.Connection, uids: list[str] | set[str] | None = None) -> dict[str, str]:
    """{uid: title} of the entries named, or of every entry."""
    if uids is None:
        return {r[0]: r[1] for r in conn.execute("SELECT uid, title FROM citations")}
    uids = list(uids)
    if not uids:
        return {}
    return {r[0]: r[1] for r in conn.execute("SELECT uid, title FROM citations WHERE uid IN (SELECT value FROM json_each(?))",
                                             (json.dumps(uids),))}


def kinds_and_spaces(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """{type, space} of every entry, all a count by kind and space needs."""
    return [dict(r) for r in conn.execute("SELECT type, space FROM citations")]


def kinds_in_use(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT DISTINCT type FROM citations")}


def space_renamed(conn: sqlite3.Connection, old: str, new: str) -> None:
    """Entries filed under a space follow it when it is renamed, merged or deleted; nothing happens on a database without them."""
    try:
        conn.execute("UPDATE citations SET space = ? WHERE space = ? COLLATE NOCASE", (new, old))
    except sqlite3.OperationalError:
        pass


def old_handles(conn: sqlite3.Connection) -> list[tuple[str, str, str]]:
    """(entry, edition, handle) as Curotrack kept them before Sources (migration 186) took the handles; only the migrations
    before it ask."""
    return [(r[0], r[1], r[2]) for r in conn.execute("SELECT citation_uid, edition_uid, handle FROM citation_handles")]


def lists(conn: sqlite3.Connection, citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The collections (lists) of Curotrack and its players, each with its entries in order: name, description, smart, part and
    the entries as dicts from `citations` (db.list_citations), smart ones worked out now. For the Explorer's list files (MG-7)."""
    from . import plack_collections

    try:
        conn.execute("SELECT 1 FROM plack_collections LIMIT 1")
    except sqlite3.Error:
        return []
    by_uid = {c["uid"]: c for c in citations}
    items = [{"uid": c["uid"], "type": c.get("type") or "", "title": c.get("title") or "", "year": c.get("year") or "",
              "authors": [" ".join(x for x in (a.get("given", ""), a.get("family", "")) if x) for a in c.get("authors") or []],
              "tags": c.get("keywords") or [], "genres": c.get("genres") or [], "status": c.get("status") or "", "score": c.get("score"),
              "added_at": c.get("created_at") or "", "updated_at": c.get("updated_at") or ""} for c in citations]
    return [{"uid": c["uid"], "name": c["name"], "description": c["description"], "smart": bool(c["rules"]), "part": c["part"],
             "entries": [by_uid[u] for u in c["entries"] if u in by_uid]} for c in plack_collections.listing(conn, items)]
