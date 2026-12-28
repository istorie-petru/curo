"""Curonotes' search index over every note (FTS5), used by the shell's search, the REST API and the MCP server.

A note's text needs Python (Markdown with inline HTML), so a trigger only queues the note in `notes_fts_pending` and
`refresh_notes` indexes the queue before every note search. The index and its triggers live in the database the notes live in
(Curonotes', MG-2).
"""

from __future__ import annotations

import html
import json
import re
import sqlite3
from typing import Any

from ..curotrack.citation_library import fts_query

TOKENIZE = "tokenize='unicode61 remove_diacritics 2'"
_TAG = re.compile(r"<[^>]+>")

NOTES_UPDATE_TRIGGER = ("CREATE TRIGGER IF NOT EXISTS {schema}.notes_fts_update AFTER UPDATE OF title, {body} ON notebook_documents "
                        "BEGIN {queue}; END")
NOTES_QUEUE = "INSERT INTO notes_fts_pending(uid) SELECT new.uid WHERE NOT EXISTS (SELECT 1 FROM notes_fts_pending WHERE uid = new.uid)"


def _schema(conn: sqlite3.Connection) -> str | None:
    from ...search_index import schema_of

    return schema_of(conn, "notebook_documents")


def install(conn: sqlite3.Connection) -> None:
    """Creates the index, its queue and triggers beside the notes, and queues every note. Safe to run twice."""
    schema = _schema(conn)
    if schema is None:
        return
    conn.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS {schema}.notes_fts USING fts5(uid UNINDEXED, title, body, {TOKENIZE})")
    conn.execute(f"CREATE TABLE IF NOT EXISTS {schema}.notes_fts_pending (uid TEXT PRIMARY KEY)")
    # A trigger's own OR IGNORE gives way to the firing statement's conflict policy (an upsert), so the queue insert
    # checks for the uid itself. A trigger lives in its table's database, and the names in its body are read there too.
    queue = NOTES_QUEUE
    conn.execute(f"CREATE TRIGGER IF NOT EXISTS {schema}.notes_fts_insert AFTER INSERT ON notebook_documents BEGIN {queue}; END")
    conn.execute(NOTES_UPDATE_TRIGGER.format(schema=schema, body=body_column(conn, schema), queue=queue))
    conn.execute(f"CREATE TRIGGER IF NOT EXISTS {schema}.notes_fts_delete AFTER DELETE ON notebook_documents BEGIN "
                 "DELETE FROM notes_fts WHERE uid = old.uid; DELETE FROM notes_fts_pending WHERE uid = old.uid; END")
    conn.execute(f"DELETE FROM {schema}.notes_fts")
    conn.execute(f"INSERT OR IGNORE INTO {schema}.notes_fts_pending(uid) SELECT uid FROM {schema}.notebook_documents")


def _strings(value: Any, out: list[str]) -> None:
    if isinstance(value, str):
        if not value.startswith("data:"):
            out.append(value)
    elif isinstance(value, dict):
        for v in value.values():
            _strings(v, out)
    elif isinstance(value, list):
        for v in value:
            _strings(v, out)


def body_column(conn: sqlite3.Connection, schema: str = "main") -> str:
    """Where a note's body is: content_md, or content_json in a database migration 182 has not reached yet."""
    columns = {row[1] for row in conn.execute(f"PRAGMA {schema}.table_info(notebook_documents)")}
    return "content_md" if "content_md" in columns else "content_json"


def note_plain_text(content_md: str) -> str:
    """The prose of a note: every string in its blocks' data, with inline markup removed."""
    from . import markdown as notebook_markdown

    try:
        blocks = notebook_markdown.markdown_to_blocks(content_md or "")
    except Exception:  # noqa: BLE001 -- one note's text never stops the index
        return ""
    out: list[str] = []
    for block in blocks:
        if isinstance(block, dict):
            _strings(block.get("data"), out)
    return re.sub(r"\s+", " ", " ".join(html.unescape(_TAG.sub(" ", s)) for s in out)).strip()


def refresh_notes(conn: sqlite3.Connection) -> int:
    """Indexes the queued notes and returns how many were done."""
    uids = [r[0] for r in conn.execute("SELECT uid FROM notes_fts_pending").fetchall()]
    if not uids:
        return 0
    # A few statements for the whole queue rather than four per note (after a rebuild, thousands of notes wait at once).
    rows = conn.execute("SELECT d.uid, d.title, d.content_md FROM notes_fts_pending p JOIN notebook_documents d ON d.uid = p.uid").fetchall()
    conn.execute("DELETE FROM notes_fts WHERE uid IN (SELECT uid FROM notes_fts_pending)")
    conn.executemany("INSERT INTO notes_fts(uid, title, body) VALUES (?, ?, ?)", ((r[0], r[1] or "", note_plain_text(r[2])) for r in rows))
    conn.execute("DELETE FROM notes_fts_pending WHERE uid IN (SELECT value FROM json_each(?))", (json.dumps(uids),))
    conn.commit()
    return len(uids)


def _snippet(fts: str) -> str:
    return f"snippet({fts}, -1, '[', ']', '…', 12)"


def search_notes(conn: sqlite3.Connection, query: str, limit: int = 20) -> list[dict[str, Any]]:
    """Notes (templates left out) best match first, each with a short snippet around the matched words."""
    match = fts_query(query)
    if not match:
        return []
    refresh_notes(conn)
    rows = conn.execute(
        f"SELECT d.uid, d.title, d.note_type, d.updated_at, {_snippet('notes_fts')} AS snippet, bm25(notes_fts, 0, 4, 1) AS score "
        "FROM notes_fts JOIN notebook_documents d ON d.uid = notes_fts.uid "
        "WHERE notes_fts MATCH ? AND d.is_template = 0 ORDER BY score LIMIT ?",
        (match, limit),
    ).fetchall()
    return [dict(r) | {"kind": "note"} for r in rows]
