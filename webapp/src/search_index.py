"""Full-text search over notes, entries, tasks, events and contacts (FTS5), used by the REST API and the MCP server.

Feature document: docs/canon.md (20. API and MCP)

Tasks, events, contacts and entries are kept in step by triggers, like `citations_fts`, each index in the database its table
lives in. The notes' index is Curonotes' own (note_search.py).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from .plugins.curotrack.citation_library import fts_query
from .plugins.curonotes.search import (  # noqa: F401  the notes' index is Curonotes' (MG-2)
    note_plain_text,
    refresh_notes,
    search_notes,
)

TOKENIZE = "tokenize='unicode61 remove_diacritics 2'"

# kind -> (source table, FTS table, title expression, body expression) over a row alias.
SOURCES = {
    "task": ("tasks", "tasks_fts", "{r}.title", "{r}.description"),
    "event": ("events", "events_fts", "{r}.title", "coalesce({r}.description, '') || ' ' || coalesce({r}.location, '')"),
    "contact": ("contacts", "contacts_fts", "{r}.full_name",
                "coalesce({r}.org, '') || ' ' || coalesce({r}.title, '') || ' ' || coalesce({r}.pseudonym, '') || ' ' "
                "|| coalesce({r}.role, '') || ' ' || coalesce({r}.notes, '')"),
    "entry": ("glossary_terms", "entries_fts", "{r}.term",
              "{r}.definition || ' ' || coalesce((SELECT group_concat(value, ' ') FROM json_each({r}.aliases_json)), '')"),
}





def install(conn: sqlite3.Connection) -> None:
    """Creates every index table and trigger and fills them from the current rows. Safe to run twice."""
    for kind, (table, fts, title, body) in SOURCES.items():
        schema = schema_of(conn, table)
        if schema is None:
            continue
        conn.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS {schema}.{fts} USING fts5(title, body, {TOKENIZE})")
        new_values = f"new.rowid, {title.format(r='new')}, {body.format(r='new')}"
        # A trigger lives in its table's database, and the names in its body are read there too.
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {schema}.{fts}_insert AFTER INSERT ON {table} BEGIN "
                     f"INSERT INTO {fts}(rowid, title, body) VALUES ({new_values}); END")
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {schema}.{fts}_delete AFTER DELETE ON {table} BEGIN "
                     f"DELETE FROM {fts} WHERE rowid = old.rowid; END")
        conn.execute(f"CREATE TRIGGER IF NOT EXISTS {schema}.{fts}_update AFTER UPDATE ON {table} BEGIN "
                     f"DELETE FROM {fts} WHERE rowid = old.rowid; INSERT INTO {fts}(rowid, title, body) VALUES ({new_values}); END")
        conn.execute(f"DELETE FROM {schema}.{fts}")
        conn.execute(f"INSERT INTO {schema}.{fts}(rowid, title, body) SELECT rowid, {title.format(r='r')}, {body.format(r='r')} "
                     f"FROM {schema}.{table} r")
    from .plugins.curonotes import search as note_search

    note_search.install(conn)


def schema_of(conn: sqlite3.Connection, table: str) -> str | None:
    """The database a table lives in: main, or the plugin file it moved to (entries live in Curodemic's)."""
    for row in conn.execute("PRAGMA database_list"):
        name = row[1]
        if name != "temp" and conn.execute("SELECT 1 FROM pragma_table_list WHERE schema = ? AND type = 'table' AND name = ?", (name, table)).fetchone():
            return name
    return None






def _snippet(fts: str) -> str:
    return f"snippet({fts}, -1, '[', ']', '…', 12)"



_EXTRA = {
    "task": "s.status, s.due_at AS date",
    "event": "s.status, s.start_at AS date",
    "contact": "NULL AS status, NULL AS date",
    "entry": "s.kind AS status, NULL AS date",
}
_LIVE = {"task": "s.deleted_at IS NULL", "event": "s.deleted_at IS NULL", "contact": "s.deleted_at IS NULL", "entry": "1 = 1"}


def search_kind(conn: sqlite3.Connection, kind: str, query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Tasks, events, contacts or entries matching `query`, best match first."""
    match = fts_query(query)
    if not match:
        return []
    table, fts, title, _body = SOURCES[kind]
    rows = conn.execute(
        f"SELECT s.uid, {title.format(r='s')} AS title, {_EXTRA[kind]}, s.updated_at, {_snippet(fts)} AS snippet, "
        f"bm25({fts}, 4, 1) AS score FROM {fts} JOIN {table} s ON s.rowid = {fts}.rowid "
        f"WHERE {fts} MATCH ? AND {_LIVE[kind]} ORDER BY score LIMIT ?",
        (match, limit),
    ).fetchall()
    return [dict(r) | {"kind": kind} for r in rows]
