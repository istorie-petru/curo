"""Curocast's collections (István 2026-12-26): one stream from several sources, articles and episodes together, newest first.

A collection is a name and the sources it gathers; a source may sit in several (a news podcast in "Morning news" and in "Romania").
They took the place of the keyword folders: Curocast migration 4 made one collection for each keyword in use, and an OPML import
files the feeds it adds by their folder the same way. The keyword itself stays on the source (the API and the OPML export carry it).

The rows keep Curocast's one rule: opening only quiets (seen), read is set by hand or, for an episode, by hearing past three quarters.
"""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from . import feeds, podcasts

TABLES_SQL = """
CREATE TABLE IF NOT EXISTS feed_collections (
    uid TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feed_collection_sources (
    collection_uid TEXT NOT NULL,
    source_uid TEXT NOT NULL,
    PRIMARY KEY (collection_uid, source_uid)
);
CREATE INDEX IF NOT EXISTS idx_feed_collection_sources_source ON feed_collection_sources(source_uid);
"""

STATES = ("unread", "all")
NAME_MAX = 80


def tables(conn: sqlite3.Connection) -> None:
    """Curocast migration 4: the tables, then a collection for each keyword the feeds are filed under."""
    conn.executescript(TABLES_SQL)
    from_keywords(conn)


def _name(keyword: str) -> str:
    keyword = keyword.strip()
    return keyword[:1].upper() + keyword[1:]


def from_keywords(conn: sqlite3.Connection, since: str = "") -> int:
    """Files the sources by their keyword: a collection of that name (made when missing) gathers them. `since` keeps the sources
    followed from then on (an OPML import), so a source taken out of a collection by hand is not put back. Safe to run twice."""
    where, args = ["deleted_at = ''", "TRIM(keyword) != ''"], []
    if since:
        where.append("created_at >= ?"); args.append(since)
    rows = conn.execute(f"SELECT uid, keyword FROM feed_sources WHERE {' AND '.join(where)}", args).fetchall()  # noqa: S608 (this function's own)
    filed = 0
    for row in rows:
        uid = _by_name(conn, _name(row["keyword"])) or _make(conn, _name(row["keyword"]))
        filed += conn.execute("INSERT OR IGNORE INTO feed_collection_sources (collection_uid, source_uid) VALUES (?, ?)", (uid, row["uid"])).rowcount
    conn.commit()
    return filed


def _by_name(conn: sqlite3.Connection, name: str) -> str:
    row = conn.execute("SELECT uid FROM feed_collections WHERE LOWER(name) = LOWER(?)", (name,)).fetchone()
    return row["uid"] if row else ""


def _make(conn: sqlite3.Connection, name: str) -> str:
    uid = str(uuid.uuid4())
    position = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM feed_collections").fetchone()[0]
    conn.execute("INSERT INTO feed_collections (uid, name, position, created_at) VALUES (?, ?, ?, ?)", (uid, name, position, feeds._stamp(feeds._now())))
    return uid


def _clean_name(value: Any) -> str:
    name = " ".join(str(value or "").split())[:NAME_MAX]
    if not name:
        raise feeds.FeedsError("invalid", "Give the collection a name")
    return name


def _sources(conn: sqlite3.Connection, value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise feeds.FeedsError("invalid", "sources is a list of feed uids")
    known = {r[0] for r in conn.execute("SELECT uid FROM feed_sources WHERE deleted_at = ''")}
    return [v for v in dict.fromkeys(value) if v in known]


def list_all(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every collection in the sidebar's order, with its sources and what in it still calls (unread, not yet opened or played)."""
    members: dict[str, list[str]] = {}
    for row in conn.execute("SELECT cs.collection_uid, cs.source_uid FROM feed_collection_sources cs JOIN feed_sources s ON s.uid = cs.source_uid "
                            "WHERE s.deleted_at = '' ORDER BY LOWER(s.title)"):
        members.setdefault(row[0], []).append(row[1])
    new = dict(conn.execute("SELECT cs.collection_uid, COUNT(*) FROM feed_collection_sources cs JOIN feed_sources s ON s.uid = cs.source_uid "
                            "JOIN feed_items i ON i.source_uid = s.uid WHERE s.deleted_at = '' AND i.is_read = 0 AND i.seen = 0 GROUP BY cs.collection_uid").fetchall())
    return [{"uid": r["uid"], "name": r["name"], "sources": members.get(r["uid"], []), "new": new.get(r["uid"], 0)}
            for r in conn.execute("SELECT * FROM feed_collections ORDER BY position, LOWER(name)")]


def get(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    found = next((c for c in list_all(conn) if c["uid"] == uid), None)
    if found is None:
        raise feeds.FeedsError("not_found", f"No collection with uid {uid}")
    return found


def create(conn: sqlite3.Connection, fields: dict[str, Any]) -> dict[str, Any]:
    name = _clean_name(fields.get("name"))
    if _by_name(conn, name):
        raise feeds.FeedsError("exists", f"A collection named {name} exists already")
    sources = _sources(conn, fields.get("sources", []))
    uid = _make(conn, name)
    conn.executemany("INSERT OR IGNORE INTO feed_collection_sources (collection_uid, source_uid) VALUES (?, ?)", [(uid, s) for s in sources])
    conn.commit()
    return get(conn, uid)


def change(conn: sqlite3.Connection, uid: str, fields: dict[str, Any]) -> dict[str, Any]:
    get(conn, uid)
    if "name" in fields:
        name = _clean_name(fields["name"])
        other = _by_name(conn, name)
        if other and other != uid:
            raise feeds.FeedsError("exists", f"A collection named {name} exists already")
        conn.execute("UPDATE feed_collections SET name = ? WHERE uid = ?", (name, uid))
    if "sources" in fields:
        sources = _sources(conn, fields["sources"])
        conn.execute("DELETE FROM feed_collection_sources WHERE collection_uid = ?", (uid,))
        conn.executemany("INSERT INTO feed_collection_sources (collection_uid, source_uid) VALUES (?, ?)", [(uid, s) for s in sources])
    conn.commit()
    return get(conn, uid)


def delete(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    """Only the collection goes; its sources stay followed."""
    get(conn, uid)
    conn.execute("DELETE FROM feed_collection_sources WHERE collection_uid = ?", (uid,))
    conn.execute("DELETE FROM feed_collections WHERE uid = ?", (uid,))
    conn.commit()
    return {"deleted": uid}


def of_source(conn: sqlite3.Connection, source: str) -> list[str]:
    return [r[0] for r in conn.execute("SELECT collection_uid FROM feed_collection_sources WHERE source_uid = ?", (source,))]


def file_source(conn: sqlite3.Connection, source: str, collections: Any) -> list[str]:
    """Puts one source in exactly these collections (the feed's or show's own window)."""
    feeds.get_source(conn, source)
    if not isinstance(collections, list) or not all(isinstance(v, str) for v in collections):
        raise feeds.FeedsError("invalid", "collections is a list of collection uids")
    known = {r[0] for r in conn.execute("SELECT uid FROM feed_collections")}
    conn.execute("DELETE FROM feed_collection_sources WHERE source_uid = ?", (source,))
    conn.executemany("INSERT INTO feed_collection_sources (collection_uid, source_uid) VALUES (?, ?)", [(c, source) for c in dict.fromkeys(collections) if c in known])
    conn.commit()
    return of_source(conn, source)


def _row(row: sqlite3.Row) -> dict[str, Any]:
    if row["source_kind"] == "podcast":
        return {"kind": "episode", **podcasts._episode(row)}
    return {"kind": "article", **feeds._item(row)}


def stream(conn: sqlite3.Connection, uid: str, *, state: str = "unread", only: str = "", q: str = "", before: str = "", limit: int = 40) -> dict[str, Any]:
    """The collection's articles and episodes, newest first. `state`: unread (not read, opened or not) or all. `only` "episodes"
    keeps the episodes not heard, oldest first and in one page: what Play the new episodes plays in turn."""
    get(conn, uid)
    if state not in STATES:
        raise feeds.FeedsError("invalid", "state is unread or all")
    where = ["s.deleted_at = ''", "i.source_uid IN (SELECT source_uid FROM feed_collection_sources WHERE collection_uid = ?)"]
    args: list[Any] = [uid]
    if state == "unread":
        where.append("i.is_read = 0")
    for word in q.lower().split():
        where.append("(LOWER(i.title) LIKE ? OR LOWER(i.summary) LIKE ? OR LOWER(s.title) LIKE ?)"); args += [f"%{word}%"] * 3
    order = "i.published DESC, i.uid DESC"
    if only == "episodes":
        where += ["s.kind = 'podcast'", "i.played = 0", "i.audio_url != ''"]
        order, before, limit = "i.published ASC, i.uid ASC", "", 200
    elif before:
        moment, _, last = before.partition("|")
        where.append("(i.published < ? OR (i.published = ? AND i.uid < ?))"); args += [moment, moment, last]
    rows = conn.execute(
        "SELECT i.*, s.title AS source_title, s.title AS show_title, s.keyword AS keyword, s.importance AS importance, s.kind AS source_kind "
        f"FROM feed_items i JOIN feed_sources s ON s.uid = i.source_uid WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ?",  # noqa: S608 (this module's own clauses)
        (*args, limit + 1)).fetchall()
    page = rows[:limit]
    more = len(rows) > limit and only != "episodes"
    return {"items": [_row(r) for r in page], "next": f"{page[-1]['published']}|{page[-1]['uid']}" if more else ""}


def mark_all_read(conn: sqlite3.Connection, uid: str) -> dict[str, int]:
    """Mark all read in a collection: its articles are read; its episodes stop being new (seen) yet stay to be heard, since an
    episode is read only by hearing it or by Mark heard."""
    get(conn, uid)
    members = "source_uid IN (SELECT source_uid FROM feed_collection_sources WHERE collection_uid = ?)"
    articles = conn.execute(f"UPDATE feed_items SET is_read = 1 WHERE is_read = 0 AND {members} "  # noqa: S608
                            "AND source_uid IN (SELECT uid FROM feed_sources WHERE kind != 'podcast')", (uid,)).rowcount
    episodes = conn.execute(f"UPDATE feed_items SET seen = 1 WHERE is_read = 0 AND seen = 0 AND {members} "  # noqa: S608
                            "AND source_uid IN (SELECT uid FROM feed_sources WHERE kind = 'podcast')", (uid,)).rowcount
    conn.commit()
    return {"marked": articles + episodes}
