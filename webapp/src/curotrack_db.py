"""Curotrack's own database: `plugins/curotrack/curotrack.sqlite` beside Curo's, with its own migration series from 1.

Curotrack (and the players that need it: Curoread, Curofinn, Curogame) keep their entries, editions, ratings, collections, reading
state, bookmarks, highlights in the reader and video files here, not in Curo's database (István 2026-12-26: "remove the old library
tables and build its own worker and database"). Every connection Curo opens attaches this file as the schema `track`
(plugin_databases), so SQL that names a table without a schema finds it here once Curo's own copy is gone; joints that still read it
from the secretary's code are listed in tests/core/table_reach.json and become API calls later.

The series runs on a plain connection to this file alone, so a CREATE here can never land in Curo's database. Migration 194 of Curo
moves the rows of a database that still holds the old tables (curotrack_move). The files (books, covers, videos) stay where they are.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from . import plugin_databases
from .log import get_logger

logger = get_logger(__name__)

SCHEMA = "track"
FOLDER = ("plugins", "curotrack")
NAME = "curotrack.sqlite"
SERIES_TABLE = "curotrack_migrations"

# Curotrack's tables, in the order rows move (an entry before what hangs on it). citations_fts is rebuilt, not moved.
TABLES = ("citations", "citation_editions", "citation_handles", "citation_ratings", "rating_criteria", "media_kinds", "media_progress_log",
          "plack_collections", "plack_collection_entries", "book_annotations", "book_bookmarks", "book_found", "book_reading_state",
          "book_reading_time", "book_store", "book_store_files", "video_files", "video_places")

# What the search index holds for one entry: its text, its authors' names and its editions.
_FTS_ROW = ("SELECT c.rowid, c.title, coalesce((SELECT group_concat(coalesce(json_extract(value, '$.family'), '') || ' ' || "
            "coalesce(json_extract(value, '$.given'), ''), ' ') FROM json_each(c.authors_json)), ''), c.container_title, c.publisher, c.isbn, "
            "c.doi, c.note, c.keywords_json, coalesce((SELECT group_concat(e.edition || ' ' || e.year || ' ' || e.publisher || ' ' || e.place "
            "|| ' ' || e.isbn || ' ' || e.doi, ' ') FROM citation_editions e WHERE e.citation_uid = c.uid), '') FROM citations c")
FTS_COLUMNS = "rowid, title, authors, container_title, publisher, isbn, doi, note, keywords, editions"


def _refresh(uid: str) -> str:
    """Trigger body: the search row of the entry whose uid is `uid` (an SQL expression), written again."""
    return (f"DELETE FROM citations_fts WHERE rowid = (SELECT rowid FROM citations WHERE uid = {uid}); "
            f"INSERT INTO citations_fts({FTS_COLUMNS}) {_FTS_ROW} WHERE c.uid = {uid};")


TABLES_SQL = f"""
CREATE TABLE IF NOT EXISTS citations (
    uid TEXT PRIMARY KEY, type TEXT NOT NULL DEFAULT 'book', title TEXT NOT NULL DEFAULT '', authors_json TEXT NOT NULL DEFAULT '[]',
    year TEXT NOT NULL DEFAULT '', container_title TEXT NOT NULL DEFAULT '', doi TEXT NOT NULL DEFAULT '', url TEXT NOT NULL DEFAULT '',
    created_at TEXT, updated_at TEXT, subtitle TEXT NOT NULL DEFAULT '', edition TEXT NOT NULL DEFAULT '', volume TEXT NOT NULL DEFAULT '',
    issue TEXT NOT NULL DEFAULT '', pages TEXT NOT NULL DEFAULT '', publisher TEXT NOT NULL DEFAULT '', place TEXT NOT NULL DEFAULT '',
    isbn TEXT NOT NULL DEFAULT '', issn TEXT NOT NULL DEFAULT '', accessed TEXT NOT NULL DEFAULT '', institution TEXT NOT NULL DEFAULT '',
    degree TEXT NOT NULL DEFAULT '', editors TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT '',
    keywords_json TEXT NOT NULL DEFAULT '[]', progress INTEGER NOT NULL DEFAULT 0, progress_total INTEGER NOT NULL DEFAULT 0,
    season INTEGER NOT NULL DEFAULT 0, started_on TEXT NOT NULL DEFAULT '', finished_on TEXT NOT NULL DEFAULT '', repeats INTEGER NOT NULL DEFAULT 0,
    score REAL, summary TEXT NOT NULL DEFAULT '', cover_fetched TEXT NOT NULL DEFAULT '', cover_custom TEXT NOT NULL DEFAULT '',
    external_json TEXT NOT NULL DEFAULT '{{}}', series TEXT NOT NULL DEFAULT '', space TEXT NOT NULL DEFAULT '', genres_json TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS citation_editions (
    uid TEXT PRIMARY KEY, citation_uid TEXT NOT NULL, edition TEXT NOT NULL DEFAULT '', year TEXT NOT NULL DEFAULT '',
    publisher TEXT NOT NULL DEFAULT '', place TEXT NOT NULL DEFAULT '', isbn TEXT NOT NULL DEFAULT '', doi TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '', file_name TEXT NOT NULL DEFAULT '', file_label TEXT NOT NULL DEFAULT '', created_at TEXT,
    calibre_uuid TEXT NOT NULL DEFAULT '', calibre_formats TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT ''
);
CREATE VIRTUAL TABLE IF NOT EXISTS citations_fts USING fts5(title, authors, container_title, publisher, isbn, doi, note, keywords, editions,
    tokenize='unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS citation_handles (handle TEXT PRIMARY KEY COLLATE NOCASE, citation_uid TEXT NOT NULL, edition_uid TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL, UNIQUE (citation_uid, edition_uid));
CREATE TABLE IF NOT EXISTS rating_criteria (uid TEXT PRIMARY KEY, name TEXT NOT NULL, weight REAL NOT NULL DEFAULT 1, kinds_json TEXT NOT NULL DEFAULT '[]',
    position REAL NOT NULL DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS citation_ratings (citation_uid TEXT NOT NULL, criterion_uid TEXT NOT NULL, value REAL NOT NULL,
    PRIMARY KEY (citation_uid, criterion_uid));
CREATE TABLE IF NOT EXISTS media_kinds (uid TEXT PRIMARY KEY, name TEXT NOT NULL, icon TEXT NOT NULL DEFAULT 'folder', verb TEXT NOT NULL DEFAULT 'read',
    unit TEXT NOT NULL DEFAULT 'none', position REAL NOT NULL DEFAULT 0, created_at TEXT);
CREATE TABLE IF NOT EXISTS media_progress_log (citation_uid TEXT NOT NULL, day TEXT NOT NULL, delta INTEGER NOT NULL DEFAULT 0,
    progress INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (citation_uid, day));
CREATE TABLE IF NOT EXISTS plack_collections (uid TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
    rules_json TEXT NOT NULL DEFAULT '', picture BLOB, picture_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT '', part TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS plack_collection_entries (collection_uid TEXT NOT NULL, citation_uid TEXT NOT NULL, position INTEGER NOT NULL,
    PRIMARY KEY (collection_uid, citation_uid));
CREATE TABLE IF NOT EXISTS book_annotations (uid TEXT PRIMARY KEY, citation_uid TEXT NOT NULL, section INTEGER NOT NULL DEFAULT 0, quote TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, cfi TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT 'yellow');
CREATE TABLE IF NOT EXISTS book_reading_state (citation_uid TEXT PRIMARY KEY, cfi TEXT NOT NULL DEFAULT '', fraction REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS book_bookmarks (uid TEXT PRIMARY KEY, citation_uid TEXT NOT NULL, section INTEGER NOT NULL DEFAULT 0, cfi TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL DEFAULT '', fraction REAL NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS book_reading_time (citation_uid TEXT NOT NULL, day TEXT NOT NULL, seconds INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (citation_uid, day));
CREATE TABLE IF NOT EXISTS book_found (uid TEXT PRIMARY KEY, data TEXT NOT NULL DEFAULT '', sure INTEGER NOT NULL DEFAULT 0, found_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS book_store (
    uuid TEXT PRIMARY KEY, path TEXT NOT NULL, title TEXT NOT NULL DEFAULT '', authors TEXT NOT NULL DEFAULT '[]',
    author_sorts TEXT NOT NULL DEFAULT '[]', pubdate TEXT NOT NULL DEFAULT '', publisher TEXT NOT NULL DEFAULT '', isbn TEXT NOT NULL DEFAULT '',
    doi TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '[]', series TEXT NOT NULL DEFAULT '', series_index REAL NOT NULL DEFAULT 1,
    rating INTEGER NOT NULL DEFAULT 0, comments TEXT NOT NULL DEFAULT '', languages TEXT NOT NULL DEFAULT '[]', has_cover INTEGER NOT NULL DEFAULT 0,
    last_modified TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS book_store_files (uuid TEXT NOT NULL, format TEXT NOT NULL, file TEXT NOT NULL, size INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (uuid, format));
CREATE TABLE IF NOT EXISTS video_files (id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL UNIQUE, size INTEGER NOT NULL, mtime INTEGER NOT NULL,
    kind TEXT NOT NULL, title TEXT NOT NULL, show TEXT NOT NULL DEFAULT '', season INTEGER NOT NULL DEFAULT 0, episode INTEGER NOT NULL DEFAULT 0,
    year TEXT NOT NULL DEFAULT '', probe TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL, uid TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS video_places (path TEXT PRIMARY KEY, position REAL NOT NULL, duration REAL NOT NULL, watched INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL);

CREATE INDEX IF NOT EXISTS idx_citations_title ON citations(title COLLATE NOCASE, uid);
CREATE INDEX IF NOT EXISTS idx_citations_doi ON citations(doi) WHERE doi != '';
CREATE INDEX IF NOT EXISTS idx_citations_isbn ON citations(isbn) WHERE isbn != '';
CREATE INDEX IF NOT EXISTS idx_citations_status ON citations(status, type);
CREATE INDEX IF NOT EXISTS idx_citation_editions_citation ON citation_editions(citation_uid);
CREATE INDEX IF NOT EXISTS idx_citation_editions_calibre ON citation_editions(calibre_uuid) WHERE calibre_uuid != '';
CREATE INDEX IF NOT EXISTS idx_book_annotations_citation ON book_annotations(citation_uid, section);
CREATE INDEX IF NOT EXISTS idx_book_bookmarks_citation ON book_bookmarks(citation_uid);
CREATE INDEX IF NOT EXISTS idx_plack_collection_entries_citation ON plack_collection_entries(citation_uid);
CREATE UNIQUE INDEX IF NOT EXISTS idx_video_files_uid ON video_files(uid) WHERE uid != '';

CREATE TRIGGER IF NOT EXISTS citations_fts_insert AFTER INSERT ON citations BEGIN {_refresh("new.uid")} END;
CREATE TRIGGER IF NOT EXISTS citations_fts_update AFTER UPDATE ON citations BEGIN DELETE FROM citations_fts WHERE rowid = old.rowid; {_refresh("new.uid")} END;
CREATE TRIGGER IF NOT EXISTS citations_fts_delete AFTER DELETE ON citations BEGIN DELETE FROM citations_fts WHERE rowid = old.rowid; END;
CREATE TRIGGER IF NOT EXISTS citation_editions_fts_insert AFTER INSERT ON citation_editions BEGIN {_refresh("new.citation_uid")} END;
CREATE TRIGGER IF NOT EXISTS citation_editions_fts_update AFTER UPDATE ON citation_editions BEGIN {_refresh("new.citation_uid")} END;
CREATE TRIGGER IF NOT EXISTS citation_editions_fts_delete AFTER DELETE ON citation_editions BEGIN {_refresh("old.citation_uid")} END;
CREATE TRIGGER IF NOT EXISTS video_files_uid AFTER INSERT ON video_files WHEN NEW.uid = '' BEGIN
    UPDATE video_files SET uid = lower(hex(randomblob(8))) WHERE id = NEW.id; END;
"""


def _tables(conn: sqlite3.Connection) -> None:
    conn.executescript(TABLES_SQL)


def _jobs(conn: sqlite3.Connection) -> None:
    """The worker's queue (curotrack_jobs): what the web app asked for, picked up one at a time by the worker process, with its
    progress and the bell's run it is in (`ref`), so Stop reaches it."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS track_jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, args TEXT NOT NULL DEFAULT '{}',
            state TEXT NOT NULL DEFAULT 'queued', message TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, started_at TEXT NOT NULL DEFAULT '',
            finished_at TEXT NOT NULL DEFAULT '', stop INTEGER NOT NULL DEFAULT 0, ref TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '');
        CREATE INDEX IF NOT EXISTS idx_track_jobs_state ON track_jobs(state, id);
    """)


# (number, what it does, apply). Numbers only grow; a database that knows a number this code does not is refused.
MIGRATIONS: tuple[tuple[int, str, Callable[[sqlite3.Connection], None]], ...] = (
    (1, "Curotrack's tables, as they were when they left Curo's database", _tables),
    (2, "The worker's queue of jobs", _jobs),
)

_ready: set[tuple[str, int]] = set()
_ready_lock = threading.Lock()


class TrackError(RuntimeError):
    """Curotrack's database could not be opened or migrated."""


def path_for(main_db: Path | str) -> Path:
    """Where Curotrack's database sits for Curo's database `main_db`: in the same data folder, plugins/curotrack/curotrack.sqlite.
    A database by another name (a copy, a test's) gets its own beside it, so two databases in one folder never share one."""
    main_db = Path(main_db)
    name = NAME if main_db.stem == "curo" else f"curotrack.{main_db.stem}.sqlite"
    return main_db.parent.joinpath(*FOLDER, name)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def applied(conn: sqlite3.Connection) -> set[int]:
    conn.execute(f"CREATE TABLE IF NOT EXISTS {SERIES_TABLE} (number INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
    return {r[0] for r in conn.execute(f"SELECT number FROM {SERIES_TABLE}")}


def migrate(path: Path) -> list[int]:
    """Brings the file at `path` up to date on a connection of its own and returns the numbers applied."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        have = applied(conn)
        conn.commit()
        ahead = sorted(have - {m[0] for m in MIGRATIONS})
        if ahead:
            raise TrackError(f"Curotrack's database was migrated by a newer release (migrations {', '.join(map(str, ahead))})")
        done = []
        for number, name, apply in MIGRATIONS:
            if number in have:
                continue
            try:
                apply(conn)  # executescript commits what came before and runs its own statements
                conn.execute(f"INSERT INTO {SERIES_TABLE} (number, name, applied_at) VALUES (?, ?, ?)", (number, name, _now()))
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise TrackError(f"Curotrack migration {number} ({name}) failed: {exc}") from exc
            done.append(number)
        if done:
            logger.info("Curotrack's database %s: migrations %s applied", path, ", ".join(map(str, done)))
        return done
    finally:
        conn.close()


def ensure(main_db: Path | str) -> Path:
    """Curotrack's database for `main_db`, made and migrated once per process (again when the file is replaced)."""
    path = path_for(main_db)
    try:
        key = (str(path), path.stat().st_ino)
    except OSError:
        key = None
    if key is not None and key in _ready:
        return path
    with _ready_lock:
        migrate(path)
        _ready.add((str(path), path.stat().st_ino))
    return path


def attached(conn: sqlite3.Connection) -> bool:
    return any(r[1] == SCHEMA for r in conn.execute("PRAGMA database_list"))


def holds(conn: sqlite3.Connection, table: str) -> bool:
    """True when the table is Curotrack's own already (attached and made there)."""
    return attached(conn) and bool(conn.execute(f"SELECT 1 FROM {SCHEMA}.sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone())


def attach(conn: sqlite3.Connection, main_db: Path | str) -> None:
    """One statement per connection (pages count their queries): the file's WAL mode is stored in it, its sync level stays FULL."""
    if getattr(conn, "_track_attached", False):
        return
    path = ensure(main_db)
    try:
        conn.execute(f"ATTACH DATABASE ? AS {SCHEMA}", (str(path),))
    except sqlite3.OperationalError:
        if not attached(conn):  # "database track is already in use" is the only failure that is fine
            raise
    try:
        conn._track_attached = True
    except AttributeError:  # a plain sqlite3 connection takes no attributes: attached() asks next time
        pass


def fill_search(conn: sqlite3.Connection, schema: str = SCHEMA) -> None:
    """Writes every entry's search row again (after rows moved in without their triggers having seen the editions)."""
    conn.execute(f"DELETE FROM {schema}.citations_fts")
    conn.execute(f"INSERT INTO {schema}.citations_fts({FTS_COLUMNS}) {_FTS_ROW.replace('FROM citations c', f'FROM {schema}.citations c').replace('FROM citation_editions e', f'FROM {schema}.citation_editions e')}")


plugin_databases.register(SCHEMA, attach)
