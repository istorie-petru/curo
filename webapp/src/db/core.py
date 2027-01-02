"""Connection, init,  shared helpers and app settings.

Part of the db package; src/db/__init__.py re-exports every name.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from ..log import get_logger
from .schema import LEGACY_LIBRARY_SQL, SCHEMA_SQL


logger = get_logger(__name__)


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, coldef: str) -> None:
    """Lightweight migration for columns added to a table that already
    existed on disk. `CREATE TABLE IF NOT EXISTS` (below) only helps for
    tables that are entirely new -- it's a silent no-op against an
    existing table missing a newer column, which is exactly what happened
    when `exdates_json` was added to `events`: anyone with a cache.sqlite
    from before that change got `sqlite3.OperationalError: table events
    has no column named exdates_json` on every write, since the DB file
    persists across app restarts/updates."""
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coldef}")


def init_schema(conn: sqlite3.Connection) -> None:
    from .labels import backfill_group_rows
    from ..plugins.curonotes.notebook_db import seed_builtin_notebook_fields
    from .sync import backfill_server_sync_writes
    from ..migrations import CUROTRACK_MOVED, applied_numbers, is_new, start_new

    if is_new(conn):
        start_new(conn)  # Curodav 5.9.0's schema in one step (decisions D38)
    conn.executescript(SCHEMA_SQL)

    if CUROTRACK_MOVED not in applied_numbers(conn):
        conn.executescript(LEGACY_LIBRARY_SQL)
    # Values an old vCard import wrote as the text None.
    conn.execute("UPDATE contacts SET org = NULL WHERE org = 'None'")
    conn.execute("UPDATE contacts SET phone = NULL WHERE phone = 'None'")
    conn.execute("UPDATE contacts SET email = NULL WHERE email = 'None'")
    conn.execute("UPDATE events SET location = NULL WHERE location = 'None'")
    conn.execute("UPDATE events SET meeting_url = NULL WHERE meeting_url = 'None'")
    conn.execute("UPDATE events SET recurrence = NULL WHERE recurrence = 'None'")
    conn.execute("UPDATE tasks SET recurrence = NULL WHERE recurrence = 'None'")
    backfill_server_sync_writes(conn)
    backfill_group_rows(conn)
    from .. import migrations
    migrations.run(conn)  # without the plugins' databases: old migrations must find only this one's tables (194 opens Curotrack's)
    from .. import plugin_databases

    conn.commit()  # an ATTACH cannot run inside a transaction
    plugin_databases.attach_all(conn, _main_file(conn))
    seed_builtin_notebook_fields(conn)  # the notes' fields are in Curonotes' database, attached above
    from .. import module_apps  # noqa: F401  (the modules declare their own schema changes)
    from .. import modules as _modules
    _modules.run_migrations(conn)
    conn.commit()
    from .. import plugin_db

    plugin_db.move_waiting(conn)  # the plugins' tables the migrations above made or kept in this database move into their own files
    plugin_db.move_between(conn)  # and a table that changed plugin moves from the old one's file to the new one's


# Schema setup and migrations are idempotent but cost milliseconds. Startup and scripts run them on every connect;
# the request path passes reuse_schema=True and skips them for a database this process already set up.
_initialized: set[tuple[str, int]] = set()


def _main_file(conn: sqlite3.Connection) -> Path:
    return Path(conn.execute("PRAGMA database_list").fetchone()[2])


def _init_once(conn: sqlite3.Connection, db_path: Path, reuse_schema: bool) -> None:
    if not reuse_schema:
        init_schema(conn)
        try:
            _initialized.add((str(db_path), db_path.stat().st_ino))
        except OSError:
            pass
        return
    try:
        key = (str(db_path), db_path.stat().st_ino)
    except OSError:
        key = None
    if key is not None and key in _initialized:
        return
    init_schema(conn)
    if key is None:
        try:
            key = (str(db_path), db_path.stat().st_ino)
        except OSError:
            return
    _initialized.add(key)


_wal_set: set[str] = set()


def _memo_held(conn: sqlite3.Connection) -> dict | None:
    token = conn.total_changes
    held = getattr(conn, "_memo", None)
    if held is None or held[0] != token:
        held = (token, {})
        try:
            conn._memo = held
        except AttributeError:
            return None  # a plain connection takes no attributes: no memo, still correct
    return held[1]


def memo_seed(conn: sqlite3.Connection, key: tuple, value) -> None:
    """Puts what one bulk read found under the key `memo` would read it by, so the many small reads after it run no query."""
    held = _memo_held(conn)
    if held is not None:
        held.setdefault(key, value)


def memo(conn: sqlite3.Connection, key: tuple, compute, shared: bool = False):
    """Something read from the database more than once in a request (a series' events, a teacher's contact) is worked out once per
    connection, until the connection writes. The caller gets its own copy, so changing it changes nothing for the next caller;
    `shared` hands over the kept value itself, for a caller that only reads it (copying 5,000 notes cost 30 ms a call; QA-2)."""
    import copy

    held = _memo_held(conn)
    if held is None:
        return compute()
    if key not in held:
        held[key] = compute()
    return held[key] if shared else _copied(held[key], copy.deepcopy)


def _copied(value, deep):
    """A copy of rows read from the database: dicts, lists and tuples of plain values are copied by hand, which is several times
    quicker than deepcopy on the hundreds of events a University page reads; anything else still goes through deepcopy."""
    kind = type(value)
    if kind is dict:
        return {k: _copied(v, deep) for k, v in value.items()}
    if kind is list:
        return [_copied(v, deep) for v in value]
    if kind is tuple:
        return tuple(_copied(v, deep) for v in value)
    if kind is set:
        return {_copied(v, deep) for v in value}
    if kind in (str, int, float, bool, bytes) or value is None:
        return value
    return deep(value)


@contextmanager
def connect(db_path: Path, reuse_schema: bool = False) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI's `get_db` dependency (deps.py) is a
    # sync generator, which normally runs in the threadpool same as sync
    # route handlers -- but an `async def` route (e.g. reschedule_event,
    # which needs `await request.json()`) runs directly on the event loop
    # thread instead, a *different* thread than whichever threadpool
    # worker executed the dependency and created this connection. sqlite3's
    # default same-thread check then raises. Safe to disable here because
    # each request gets its own fresh connection via this context manager
    # (see deps.get_db) -- it's never shared *concurrently* across threads,
    # just potentially closed by a different thread than opened it.
    from .. import perf

    # IMMEDIATE: a write takes the write lock of this database and of every plugin database attached to it at once, waiting for
    # it under busy_timeout. A deferred one locks only the first database it writes, so writing a second one after another
    # connection committed there fails at once with "database is locked", with no wait (laws L2.4, R1).
    conn = sqlite3.connect(db_path, check_same_thread=False, factory=perf.TimedConnection, isolation_level="IMMEDIATE")
    try:
        _prepare(conn, db_path, reuse_schema)
        yield conn
    finally:
        conn.close()


def _prepare(conn: sqlite3.Connection, db_path: Path, reuse_schema: bool) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL lets reads run beside a write; NORMAL sync is safe under WAL and skips an fsync per commit.
    if str(db_path) not in _wal_set:  # the mode is stored in the file: asking again on every connection of every request is wasted time
        conn.execute("PRAGMA journal_mode = WAL")
        _wal_set.add(str(db_path))
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA cache_size = -16000")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA busy_timeout = 5000")
    _init_once(conn, db_path, reuse_schema)
    from .. import plugin_databases

    plugin_databases.attach_all(conn, db_path)  # Curotrack's database and any other a plugin keeps beside this one


def forget(conn: sqlite3.Connection) -> None:
    """Drops what a connection remembered for the request that had it (the memo, the tag looks, label rows, class links...): each
    trusts this connection's own writes only, and others wrote since. Which plugin databases it holds stays true."""
    for name in [k for k in conn.__dict__ if k != "_plugin_dbs"]:
        del conn.__dict__[name]


# Connections kept open for pictures (2026-12-29, István: Sound's covers came one after another, a few seconds for a page).
# Opening a connection and attaching every plugin's database took about 8 ms of the 10 a ready cover cost, and a page asks
# for a hundred covers. A few are kept per database and lent to one request at a time.
# Since 2027-01-01 (Curo 7 gaps, pick 4) every request borrows one (deps.get_db): the server runs a few requests at once, so a few
# more are kept than pictures alone needed; a request beyond them opens its own and closes it after, as before.
KEPT_MAX = 8
_kept: dict[str, list[tuple[sqlite3.Connection, tuple]]] = {}
_kept_lock = threading.Lock()


def _files_of(conn: sqlite3.Connection) -> tuple:
    """The (file, inode) of every database a connection holds, to see that none was replaced (a restore) since it opened."""
    out = []
    for row in conn.execute("PRAGMA database_list"):
        if row[2]:
            try:
                out.append((row[2], os.stat(row[2]).st_ino))
            except OSError:
                out.append((row[2], None))
    return tuple(out)


def _still_same(files: tuple) -> bool:
    for path, inode in files:
        try:
            if inode is None or os.stat(path).st_ino != inode:
                return False
        except OSError:
            return False
    return True


@contextmanager
def kept(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Like `connect` with the schema reused, from a few connections kept open. It is lent to one request at a time and handed back
    with nothing open on it: an unfinished transaction is rolled back (as closing it did) and what it remembered is forgotten."""
    key = str(db_path)
    conn = files = None
    stale = []
    with _kept_lock:
        for other in [k for k in _kept if k != key]:  # one database is served at a time; tests make a new one each
            stale.extend(_kept.pop(other))
        pool = _kept.setdefault(key, [])
        while pool and conn is None:
            conn, files = pool.pop()
            if not _still_same(files):
                conn.close()
                conn = files = None
    for old, _ in stale:
        old.close()
    if conn is None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        from .. import perf

        conn = sqlite3.connect(db_path, check_same_thread=False, factory=perf.TimedConnection, isolation_level="IMMEDIATE")
        try:
            _prepare(conn, db_path, True)
            files = _files_of(conn)
        except BaseException:
            conn.close()
            raise
    else:
        forget(conn)
    good = False
    try:
        yield conn
        good = True
    finally:
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            good = False
        with _kept_lock:
            pool = _kept.setdefault(key, [])
            if good and len(pool) < KEPT_MAX:
                pool.append((conn, files))
                conn = None
        if conn is not None:
            conn.close()


def close_kept() -> None:
    """Closes the kept connections (a restore or a test that replaces the database calls this first)."""
    with _kept_lock:
        pools = list(_kept.values())
        _kept.clear()
    for pool in pools:
        for conn, _ in pool:
            conn.close()


def row_dict(row: Any) -> dict[str, Any]:
    """A row as a dict, in one pass: dict() of a sqlite3.Row looks every column up by name, so a wide table cost columns x columns
    compares a row (5,000 Tracker entries of 50 columns: 140 ms, this way 20 ms; QA-2). Anything else is handed to dict()."""
    return dict(zip(row.keys(), row)) if isinstance(row, sqlite3.Row) else dict(row)


def _row_to_dict(row: sqlite3.Row, json_fields: tuple[str, ...]) -> dict[str, Any]:
    """Decode each `*_json` column and rename it to its bare form (e.g.
    `tags_json` -> `tags`) -- every caller (templates, ical_rows.py,
    caldav_bridge.py) reads/writes the bare name, matching the flat-row
    contract those modules document. Previously this decoded the JSON but
    left the column name as `tags_json`/`reminders_json`, so `event.tags`
    and `event.reminders` were silently always empty in every template and
    in the edit-form pre-fill -- a real bug, just not one that crashed
    anything, so it went unnoticed until multi-calendar work started
    reading these fields more carefully."""
    d = row_dict(row)
    for f in json_fields:
        if f in d:
            raw = d.pop(f)
            bare = f.removesuffix("_json")
            try:
                d[bare] = json.loads(raw) if raw is not None else []
            except (json.JSONDecodeError, TypeError):
                d[bare] = []
    return d


class MultipleProjectLabelsError(ValueError):
    """Raised by upsert_task when its `tags` would give a task more than one
        is_project=1 label at once (1.5, § Task model: "never multiple projects
        at once, because multiple project ownership would make workload,
        progress, deadlines, and scheduling ambiguous"). Carries the offending
        project label names so the caller (routers/tasks.py) can surface a
        clear 400, the same "raise, don't silently corrupt or 500" pattern
        db.find_overlapping_project's callers already follow for the sibling
        "projects may not overlap" rule -- except here there's no confirm-anyway
        escape hatch, since the rule has no legitimate override the way a
        calendar overlap does.
    """

    def __init__(self, project_names: list[str], noun: str = "task"):
        self.project_names = list(project_names)
        names = ", ".join(self.project_names)
        super().__init__(f"A {noun} may belong to only one project label at a time (got: {names}).")


def purge_all_data(conn: sqlite3.Connection) -> None:
    """Settings' "Purge all" -- a full data wipe, confirmed
        explicitly by the user as "everything in the app," not just tasks.
        Deletes every row from every table this schema defines, including
        app_meta -- clearing app_meta's seeded-dashboard flags is
        deliberate, not collateral damage: it means the next visit to Home
        (or any label page) re-seeds a fresh default widget layout instead
        of landing on a permanently empty grid, same "purge should leave a
        usable app, not a bricked one" reasoning as a fresh install.

    """
    tables = [
        "events", "tasks", "contacts", "task_checklist_items",
        "event_task_relations", "object_labels", "label_config",
        "schedule_holidays", "habits",
        "habit_entries", "task_completions", "habit_pauses", "push_subscriptions", "push_sent", "dashboard_widgets",
        "time_blocks", "time_allocations", "time_allocation_tasks",
        "published_lists", "app_meta",
        "notebook_documents", "notebook_properties",
        "notebook_field_config", "notebook_field_options",
        "citations", "notebook_citations",
        "glossary_terms", "glossary_term_sections", "notebook_glossary_terms", "glossary_term_references",
        # Auto-detect override bookkeeping (item H, session 7) -- same
        # "purge wipes everything" treatment as the glossary tables above.
        "notebook_glossary_excluded_terms",
        "notebook_links", "notebook_images", "notebook_image_refs", "glossary_section_refs",
        # Personal finance (Phase P) -- same "purge wipes everything".
        "finance_accounts", "finance_transactions", "finance_scheduled", "finance_limits", "object_spaces", "legacy_label_tags", "legacy_object_tags",
    ]
    for table in tables:
        conn.execute(f"DELETE FROM {table}")
    conn.commit()
    row = conn.execute("PRAGMA database_list").fetchone()
    if row and row[2]:
        (Path(row[2]).parent / "secrets.json").unlink(missing_ok=True)


def _hours_between(start_at: str | None, end_at: str | None) -> float:
    if not start_at or not end_at:
        return 0.0
    try:
        start = datetime.fromisoformat(start_at)
        end = datetime.fromisoformat(end_at)
    except ValueError:
        return 0.0
    return max((end - start).total_seconds() / 3600.0, 0.0)

_BIRTHDAY_FULL_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BIRTHDAY_YEARLESS_RE = re.compile(r"^--\d{2}-\d{2}$")


_BIRTHDAY_MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


# Matches a wikilink marker's `data-target-uid` attribute inside
# the block list's own JSON-serialized text (static/notebook/
# notebook_wikilinks.js stamps this onto each `.cdx-wikilink` span at
# link-creation time). A plain regex over the whole serialized dict, not a
# recursive walk of blocks/data/items/cells, finds every marker regardless
# of which block type (paragraph, list item, table cell, quote caption...)
# it ended up inside, without this needing to know Editor.js's own
# per-tool data shape. The optional `\\?` either side covers both an
# escaped quote (the blocks serialized as JSON) and a plain one (a
# caller that passed an already-parsed dict straight through, e.g. a test).
_WIKILINK_TARGET_RE = re.compile(r'data-target-uid=\\?"([0-9a-fA-F-]+)\\?"')
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _collect_block_text(value: Any, out: list[str]) -> None:
    """Recursively collects every string leaf out of an Editor.js block's
    `data` payload, used by `_extract_notebook_plain_text` below.
    Deliberately not restricted to a known per-tool key ("text"/"items"/
    "caption"/table "content" rows/...) so a block type added later still
    participates without this function needing updating -- same "don't
    need to know every tool's shape" reasoning `_extract_wikilink_target_
    uids`'s own comment uses, just scoped to a block's `data` rather than
    the whole serialized dict."""
    if isinstance(value, str):
        if not value.startswith("data:"):  # an embedded image is not prose, and can be megabytes
            out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            _collect_block_text(v, out)
    elif isinstance(value, list):
        for v in value:
            _collect_block_text(v, out)


_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)


def annotate_item_colors(conn: sqlite3.Connection, items: list[dict[str, Any]], *, key: str = "calendar_color") -> list[dict[str, Any]]:
    """A task/event row's display color is its first tag's color (or, with no tag items, its first label's color)
        (alphabetical, for a stable pick when it carries more than one),
        falling back to 'blue' for an unlabeled row -- moved here from
        routers/calendar.py's `_annotate_calendar_colors` so
        routers/dashboard.py and routers/projects.py can reuse it too without
        importing routers/calendar, which already imports routers/dashboard
        (a real circular-import risk, not a style preference). Mutates and
        returns the same list. of an event/task
        should be as the label's, not default on blue or any other accent
        color".
    """
    from .labels import effective_label_config
    color_by_label: dict[str, str] = {}
    for item in items:
        if item.get("tag_items"):  # a tag's own colour comes first
            item[key] = item["tag_items"][0]["color"] or "blue"
            continue
        tags = sorted(item.get("tags") or [], key=str.lower)
        color = "blue"
        for name in tags:
            if name not in color_by_label:
                color_by_label[name] = effective_label_config(conn, name).get("color") or "blue"
            color = color_by_label[name]
            break
        item[key] = color
    return items


def _mirror_legacy_module_fields(row: dict[str, Any], existing: dict[str, Any], data: dict[str, Any]) -> None:
    """Translates the legacy Space/Project fields (generate_space,
        parent_name, a project's end_date) into the module fields, using the
        same rules as backfill_label_modules. Without this, such a
        restore would bring labels back ungrouped and unpinned. A new-field key
        passed explicitly in `row` always wins, so a newer backup's own values
        are kept. It only ever turns things on; it never guesses an "off".
    """
    def put(key: str, value: Any) -> None:
        if key not in row:
            data[key] = value

    if row.get("generate_space"):
        put("sidebar_pin", 1)
        put("widget_pin", 1)
        put("page_type", "sections")
        if not data.get("label_group"):
            put("label_group", data["name"])
    if row.get("is_project"):
        put("sidebar_pin", 1)
        put("widget_pin", 1)
        put("page_type", "sections")
    if "parent_name" in row:
        if row["parent_name"]:
            put("label_group", row["parent_name"])
            put("sidebar_pin", 1)
        elif existing.get("parent_name") and existing.get("label_group") == existing.get("parent_name"):
            # Moved out of its Space -- leave the group it came from too.
            put("label_group", None)
    if "end_date" in row and data.get("is_project"):
        put("deadline_date", row["end_date"] or None)
        put("has_deadline", 1 if row["end_date"] else 0)


def get_app_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def delete_app_meta(conn: sqlite3.Connection, key: str) -> None:
    conn.execute("DELETE FROM app_meta WHERE key = ?", (key,))
    conn.commit()


def app_meta_keys(conn: sqlite3.Connection, prefix: str) -> list[str]:
    """The kept keys that start with `prefix` (taken as it is, not as a pattern)."""
    return [r[0] for r in conn.execute("SELECT key FROM app_meta WHERE substr(key, 1, ?) = ?", (len(prefix), prefix))]


def set_app_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO app_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
    conn.commit()


PROFILE_PHOTO_B64_KEY = "profile_photo_b64"
PROFILE_PHOTO_TYPE_KEY = "profile_photo_type"
PROFILE_PHOTO_VERSION_KEY = "profile_photo_version"

_SEASON_DATE_FIELD = {"task": "due_at", "event": "start_at"}


def get_profile_photo(conn: sqlite3.Connection) -> dict[str, str] | None:
    """The app user's own profile picture -- {photo_b64, photo_type,
    version} (same shape as a contact's photo_b64/photo_type/photo_version
    columns), or None when none is set. Unlike a contact's photo there's
    no vCard anywhere -- this is app-level identity (Settings >
    General)."""
    b64 = get_app_meta(conn, PROFILE_PHOTO_B64_KEY)
    if not b64:
        return None
    version = get_app_meta(conn, PROFILE_PHOTO_VERSION_KEY)
    if not version:
        version = hashlib.md5(b64.encode("ascii")).hexdigest()[:12]
        set_app_meta(conn, PROFILE_PHOTO_VERSION_KEY, version)
    return {
        "photo_b64": b64,
        "photo_type": get_app_meta(conn, PROFILE_PHOTO_TYPE_KEY) or "jpeg",
        "version": version,
    }


def set_profile_photo(conn: sqlite3.Connection, photo_b64: str, photo_type: str) -> None:
    set_app_meta(conn, PROFILE_PHOTO_B64_KEY, photo_b64)
    set_app_meta(conn, PROFILE_PHOTO_TYPE_KEY, photo_type)
    set_app_meta(conn, PROFILE_PHOTO_VERSION_KEY, hashlib.md5(photo_b64.encode("ascii")).hexdigest()[:12])


def clear_profile_photo(conn: sqlite3.Connection) -> None:
    """Both keys are cleared ("" stored, not deleted -- same "an existing
    key keeps existing, just empty" convention every other app_meta
    unset in this app uses), so a cleared photo reads as None."""
    set_app_meta(conn, PROFILE_PHOTO_B64_KEY, "")
    set_app_meta(conn, PROFILE_PHOTO_TYPE_KEY, "")
    set_app_meta(conn, PROFILE_PHOTO_VERSION_KEY, "")


# The entity tables and per-field sync whitelist, shared by offline_sync.py
# (which only ever receives *device* ops) and the server-write recording
# below (which makes the server itself a participant in the same scheme).
# One copy lives here, not two -- offline_sync.py aliases it so a field
# added to the sync protocol in one place can't silently diverge from the
# other. Deliberately excludes `importance`/`urgency`: those axes were
# removed as columns in an earlier side-work rework (see the `tasks`
# CREATE TABLE comment), so a device op or server write targeting them has
# no column to land in.
ENTITY_TABLES: dict[str, str] = {
    "task": "tasks",
    "event": "events",
    "contact": "contacts",
}

ENTITY_SYNC_FIELDS: dict[str, set[str]] = {
    "task": {
        "title", "description", "start_at", "due_at", "status", "progress",
        "recurrence", "exdates_json", "completed_at", "target_per_day",
        "habits_per_period", "habit_unit", "habit_kind",
        "created_at", "updated_at", "deleted_at",
    },
    "event": {
        "title", "description", "start_at", "end_at", "all_day", "location",
        "meeting_url", "status", "recurrence", "exdates_json", "reminders_json",
        "holiday_calendar", "exclude_saturday", "exclude_sunday",
        "created_at", "updated_at", "deleted_at",
    },
    "contact": {
        "full_name", "pseudonym", "title", "role", "org", "phone", "email", "address", "notes",
        "photo_b64", "photo_type", "created_at", "updated_at", "deleted_at",
    },
}


SERVER_DEVICE_ID = "server"
_SERVER_HLC_KEY = "server_hlc_clock"


def _row_columns(
    conn: sqlite3.Connection, table: str, uid: str, columns: list[str]
) -> dict[str, Any]:
    """Raw stored values for a fixed set of columns -- the diff substrate
    for record_server_sync_write. Reads the real column names straight off
    the table (not via get_*, which decodes *_json columns into bare names
    and attaches labels), so the comparison always operates on the stored
    representation, the same values a pull would deliver."""
    row = conn.execute(
        f"SELECT {', '.join(columns)} FROM {table} WHERE uid = ?", (uid,)
    ).fetchone()
    return dict(row) if row else {}


_SERVER_WRITES_BACKFILLED_KEY = "sync_server_writes_backfilled"


def get_field_hlc(
    conn: sqlite3.Connection, entity_type: str, entity_uid: str, field_name: str
) -> tuple[int, int, str] | None:
    row = conn.execute(
        "SELECT hlc_physical, hlc_logical, hlc_device_id FROM field_versions "
        "WHERE entity_type = ? AND entity_uid = ? AND field_name = ?",
        (entity_type, entity_uid, field_name),
    ).fetchone()
    return (row[0], row[1], row[2]) if row else None


def set_field_hlc(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_uid: str,
    field_name: str,
    hlc: tuple[int, int, str],
) -> None:
    conn.execute(
        "INSERT INTO field_versions (entity_type, entity_uid, field_name, "
        "hlc_physical, hlc_logical, hlc_device_id) VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(entity_type, entity_uid, field_name) DO UPDATE SET "
        "hlc_physical=excluded.hlc_physical, hlc_logical=excluded.hlc_logical, "
        "hlc_device_id=excluded.hlc_device_id",
        (entity_type, entity_uid, field_name, hlc[0], hlc[1], hlc[2]),
    )


def list_field_versions_since(
    conn: sqlite3.Connection, cursor_hlc: tuple[int, int, str] | None
) -> list[dict[str, Any]]:
    """Every field write with a stored HLC strictly newer than `cursor_hlc`
    -- the incremental pull delta (§8). `cursor_hlc=None` means "give me
    everything" (a brand-new device's first pull, or the fresh-cursor
    reset a forced full resync performs). Row-value comparison
    (`(a, b, c) > (?, ?, ?)`) matches HLC's own lexicographic total order
    (§3) directly in SQL."""
    if cursor_hlc is None:
        rows = conn.execute(
            "SELECT entity_type, entity_uid, field_name, hlc_physical, hlc_logical, hlc_device_id "
            "FROM field_versions ORDER BY hlc_physical, hlc_logical, hlc_device_id"
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT entity_type, entity_uid, field_name, hlc_physical, hlc_logical, hlc_device_id "
            "FROM field_versions WHERE (hlc_physical, hlc_logical, hlc_device_id) > (?, ?, ?) "
            "ORDER BY hlc_physical, hlc_logical, hlc_device_id",
            cursor_hlc,
        ).fetchall()
    return [
        {
            "entity_type": r[0],
            "entity_uid": r[1],
            "field_name": r[2],
            "hlc": (r[3], r[4], r[5]),
        }
        for r in rows
    ]


def max_field_hlc(conn: sqlite3.Connection) -> tuple[int, int, str] | None:
    """The server's own newest known HLC across every tracked field --
    what a forced full resync (§8, stale cursor) resets a device's cursor
    to once it has re-fetched everything, so the device's next incremental
    pull only asks for changes after that point rather than replaying the
    resync itself."""
    row = conn.execute(
        "SELECT hlc_physical, hlc_logical, hlc_device_id FROM field_versions "
        "ORDER BY hlc_physical DESC, hlc_logical DESC, hlc_device_id DESC LIMIT 1"
    ).fetchone()
    return (row[0], row[1], row[2]) if row else None


def _hlc_to_str(hlc: tuple[int, int, str]) -> str:
    return f"{hlc[0]}:{hlc[1]}:{hlc[2]}"
