"""Curocast's own database: `plugins/curocast/curocast.sqlite` beside Curo's, with its own migration series from 1 (plugin_db).

It holds Curocast's feeds, their articles and the saved links. Every connection Curo opens attaches it as the schema `curocast`, so the
SQL in feeds.py finds these tables without naming a schema, and may still join them with Curo's own. Curo's database gave them up at
the first start of this version (plugin_db.move_waiting); a schema change from now on is a new migration here, never one of Curo's or a
module's.
"""

from __future__ import annotations

import sqlite3

from ... import plugin_db

TABLES = ("feed_sources", "feed_items", "feed_links")

# The tables as they were when they left Curo's database.
TABLES_SQL = """
CREATE TABLE IF NOT EXISTS feed_sources (
            uid TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            site_url TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL DEFAULT '',
            keyword TEXT NOT NULL DEFAULT '',
            importance TEXT NOT NULL DEFAULT 'medium',
            keep_limit INTEGER NOT NULL DEFAULT 200,
            etag TEXT NOT NULL DEFAULT '',
            last_modified TEXT NOT NULL DEFAULT '',
            last_fetch TEXT NOT NULL DEFAULT '',
            next_fetch TEXT NOT NULL DEFAULT '',
            interval_min INTEGER NOT NULL DEFAULT 60,
            failures INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            deleted_at TEXT NOT NULL DEFAULT ''
        );
CREATE TABLE IF NOT EXISTS feed_items (
            uid TEXT PRIMARY KEY,
            source_uid TEXT NOT NULL,
            guid TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            link TEXT NOT NULL DEFAULT '',
            author TEXT NOT NULL DEFAULT '',
            published TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            is_read INTEGER NOT NULL DEFAULT 0,
            starred INTEGER NOT NULL DEFAULT 0,
            fetched_at TEXT NOT NULL,
            UNIQUE (source_uid, guid)
        );
CREATE TABLE IF NOT EXISTS feed_links (
            uid TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            keywords TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            deleted_at TEXT NOT NULL DEFAULT '',
            cover TEXT NOT NULL DEFAULT '',
            position INTEGER NOT NULL DEFAULT 0,
            origin_uid TEXT NOT NULL DEFAULT ''
        );
CREATE INDEX IF NOT EXISTS idx_feed_items_time ON feed_items(published DESC);
CREATE INDEX IF NOT EXISTS idx_feed_items_source ON feed_items(source_uid, is_read);
"""


_PODCAST_COLUMNS = {
    "feed_sources": (("kind", "TEXT NOT NULL DEFAULT 'articles'"), ("image_url", "TEXT NOT NULL DEFAULT ''"), ("author", "TEXT NOT NULL DEFAULT ''"),
                     ("about", "TEXT NOT NULL DEFAULT ''"), ("track_uid", "TEXT NOT NULL DEFAULT ''")),
    "feed_items": (("audio_url", "TEXT NOT NULL DEFAULT ''"), ("audio_type", "TEXT NOT NULL DEFAULT ''"), ("audio_bytes", "INTEGER NOT NULL DEFAULT 0"),
                   ("duration", "INTEGER NOT NULL DEFAULT 0"), ("position", "INTEGER NOT NULL DEFAULT 0"), ("played", "INTEGER NOT NULL DEFAULT 0"),
                   ("heard_at", "TEXT NOT NULL DEFAULT ''"),
                   # Opened or played: it no longer calls for attention, yet it is not read (István 2026-12-26, Curocast's one rule).
                   ("seen", "INTEGER NOT NULL DEFAULT 0"),
                   # Curocast's migration 6 (István 2026-12-31, webtoons in the feed): an article keeps its pictures (a JSON list of
                   # addresses, a webcomic episode's pages) and whether reading it already counted a chapter in Tracker (comics.py).
                   ("images", "TEXT NOT NULL DEFAULT '[]'"), ("counted", "INTEGER NOT NULL DEFAULT 0"),
                   ("place", "REAL NOT NULL DEFAULT 0")),  # how far down the episode the reader was left, 0 to 1
}


def podcast_columns(conn: sqlite3.Connection) -> None:
    """Curo's migration 195 and Curocast's migration 1: podcasts in Curocast (sources know their kind, episodes their audio and place); Curocast's migration 3 adds
    `seen` the same way. Idempotent."""
    for table, columns in _PODCAST_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}  # noqa: S608 (this module's own table names)
        for name, kind in columns:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")  # noqa: S608
    conn.execute("CREATE INDEX IF NOT EXISTS idx_feed_items_heard ON feed_items(heard_at) WHERE heard_at != ''")


def _tables(conn: sqlite3.Connection) -> None:
    """The tables, then what Curo's migration 195 gave them for podcasts (that one runs on Curo's database before the move)."""
    conn.executescript(TABLES_SQL)
    podcast_columns(conn)


def _podcasts(conn: sqlite3.Connection) -> None:
    """A curocast.sqlite made before migration 1 added the podcast columns (a dev build of 26 December 2026) gets them now."""
    podcast_columns(conn)


def _collections(conn: sqlite3.Connection) -> None:
    from .collections import tables

    tables(conn)


def _collection_looks(conn: sqlite3.Connection) -> None:
    from .collections import own_columns

    own_columns(conn)


DB = plugin_db.register(plugin_db.PluginDB("curocast", "Feeds", TABLES, (
    (1, "Curocast's tables, as they were when they left Curo's database", _tables),
    (2, "Feeds and episodes gain the podcast columns where migration 1 left them out", _podcasts),
    (3, "An article or episode opened is seen: quiet, yet not read", _podcasts),
    (4, "Collections: one stream from several sources; each keyword in use becomes one", _collections),
    (5, "A collection has an icon of its own and keywords that bring their feeds and podcasts by themselves; a source can be pinned", _collection_looks),
    (6, "An article keeps its pictures, and a feed listed in Tracker counts each episode read once", _podcasts),
)))
