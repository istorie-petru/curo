"""What the rest of Curo may ask Curonotes about its notes, so that no other part reads Curonotes' tables by SQL (MG-2, table_owners).

Curonotes holds every note (István 2026-12-28); the shell's API, history, backups and data checks, and Curodemic (which needs
Curonotes) ask here. Moves with Curonotes into its plugin folder in MG-1. Nothing here commits unless it says so.
"""

from __future__ import annotations

import base64
import json
import sqlite3
from typing import Any

# How many notes there are and when the last changed, on any connection (a backup's file too).
SUMMARY_SQL = "SELECT count(*), max(updated_at) FROM notebook_documents WHERE is_template = 0"
COUNT_SQL = "SELECT COUNT(*) FROM notebook_documents"


def there(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT 1 FROM pragma_table_list('notebook_documents')").fetchone() is not None


def title_of(conn: sqlite3.Connection, uid: str) -> str | None:
    """A note's (or a template's) title, None when there is no such note."""
    row = conn.execute("SELECT title FROM notebook_documents WHERE uid = ?", (uid,)).fetchone()
    return None if row is None else row[0]


def is_note(conn: sqlite3.Connection, uid: str) -> bool:
    """A note, not a template."""
    return conn.execute("SELECT 1 FROM notebook_documents WHERE uid = ? AND is_template = 0", (uid,)).fetchone() is not None


def template_named(conn: sqlite3.Connection, title: str) -> str | None:
    row = conn.execute("SELECT uid FROM notebook_documents WHERE is_template = 1 AND title = ? COLLATE NOCASE", (title,)).fetchone()
    return row[0] if row else None


def notes(conn: sqlite3.Connection, uids: list[str] | None = None, *, newest_first: bool = False) -> list[dict[str, Any]]:
    """Notes (templates left out) A to Z, or by last edit: uid, title, note_type, updated_at. With `uids`, only those."""
    order = "updated_at DESC" if newest_first else "title COLLATE NOCASE"
    where = "is_template = 0" + (" AND uid IN (SELECT value FROM json_each(?))" if uids is not None else "")
    args = (json.dumps(list(uids)),) if uids is not None else ()
    return [dict(r) for r in conn.execute(f"SELECT uid, title, note_type, updated_at FROM notebook_documents WHERE {where} ORDER BY {order}", args)]


def stamps(conn: sqlite3.Connection) -> dict[str, tuple[str, str]]:
    """Every note's (title, updated_at), on any connection (a backup's file too)."""
    return {r[0]: (r[1], r[2]) for r in conn.execute("SELECT uid, title, updated_at FROM notebook_documents WHERE is_template = 0")}


def page(conn: sqlite3.Connection, *, space: str = "", tag: str = "", note_type: str = "", updated_since: str = "",
         after: list[str] | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """Notes newest edit first, filtered, from after the (updated_at, uid) given: up to `limit` whole rows."""
    where, args = ["d.is_template = 0"], []
    if space:
        where.append("EXISTS (SELECT 1 FROM object_spaces s WHERE s.object_type = 'notebook' AND s.object_id = d.uid AND s.space = ? COLLATE NOCASE)")
        args.append(space)
    if tag:
        where.append("EXISTS (SELECT 1 FROM object_labels t WHERE t.object_type = 'notebook' AND t.object_id = d.uid AND t.label_name = ? COLLATE NOCASE)")
        args.append(tag)
    if note_type:
        where.append("d.note_type = ?")
        args.append(note_type)
    if updated_since:
        where.append("coalesce(d.updated_at, '') >= ?")
        args.append(updated_since)
    if after and len(after) == 2:
        where.append("(coalesce(d.updated_at, ''), d.uid) < (?, ?)")
        args += after
    return [dict(r) for r in conn.execute(
        f"SELECT d.* FROM notebook_documents d WHERE {' AND '.join(where)} ORDER BY coalesce(d.updated_at, '') DESC, d.uid DESC LIMIT ?",
        [*args, limit])]


def links_from(conn: sqlite3.Connection, uid: str) -> list[dict[str, str]]:
    """The notes a note links to, A to Z."""
    return [{"uid": r[0], "title": r[1]} for r in conn.execute(
        "SELECT d.uid, d.title FROM notebook_links l JOIN notebook_documents d ON d.uid = l.target_uid WHERE l.source_uid = ? "
        "ORDER BY d.title COLLATE NOCASE", (uid,))]


def set_title(conn: sqlite3.Connection, uid: str, title: str) -> None:
    conn.execute("UPDATE notebook_documents SET title = ? WHERE uid = ?", (title, uid))


def notes_of_type(conn: sqlite3.Connection, note_type: str) -> list[sqlite3.Row]:
    """uid and is_template of every note and template of a type."""
    return conn.execute("SELECT uid, is_template FROM notebook_documents WHERE note_type = ?", (note_type,)).fetchall()


def fields_of(conn: sqlite3.Connection, uid: str) -> list[sqlite3.Row]:
    """A note's fields: key and value."""
    return conn.execute("SELECT key, value FROM notebook_properties WHERE notebook_uid = ?", (uid,)).fetchall()


def drop_field(conn: sqlite3.Connection, uid: str, key: str) -> None:
    conn.execute("DELETE FROM notebook_properties WHERE notebook_uid = ? AND lower(key) = ?", (uid, key.lower()))


def clear_type(conn: sqlite3.Connection, uid: str, now: str) -> None:
    conn.execute("UPDATE notebook_documents SET note_type = '', updated_at = ? WHERE uid = ?", (now, uid))


def notes_with_field(conn: sqlite3.Connection, key: str) -> list[sqlite3.Row]:
    """value and notebook_uid of every note's field of this key, oldest first."""
    return conn.execute("SELECT value, notebook_uid FROM notebook_properties WHERE key = ? ORDER BY rowid", (key,)).fetchall()


def note_with_field(conn: sqlite3.Connection, key: str, value: str) -> str | None:
    row = conn.execute("SELECT notebook_uid FROM notebook_properties WHERE key = ? AND value = ? LIMIT 1", (key, value)).fetchone()
    return row[0] if row else None


def tagged(conn: sqlite3.Connection, tag: str) -> list[dict[str, str]]:
    """The notes filed under a tag, A to Z."""
    return [{"uid": r[0], "title": r[1]} for r in conn.execute(
        "SELECT n.uid, n.title FROM notebook_documents n JOIN object_labels o ON o.object_id = n.uid AND o.object_type = 'notebook' "
        "WHERE o.label_name = ? COLLATE NOCASE ORDER BY n.title", (tag,))]


def tag_renamed(conn: sqlite3.Connection, old: str, new: str) -> None:
    """A tag was renamed: its folder page follows."""
    if conn.execute("SELECT 1 FROM pragma_table_list('notebook_folder_readmes')").fetchone():
        conn.execute("UPDATE notebook_folder_readmes SET label_name = ? WHERE label_name = ?", (new, old))


def file_path(conn: sqlite3.Connection, uid: str) -> str:
    """Where a note's Markdown file is, under the notes' folder; empty when it has none."""
    if not conn.execute("SELECT 1 FROM pragma_table_list('note_files')").fetchone():
        return ""
    row = conn.execute("SELECT path FROM note_files WHERE uid = ?", (uid,)).fetchone()
    return row[0] if row else ""


def image_rows(conn: sqlite3.Connection) -> list[dict]:
    """Every stored figure picture, base64 so the JSON backup carries them."""
    return [{"id": r[0], "mime": r[1], "data_b64": base64.b64encode(r[2]).decode("ascii")}
            for r in conn.execute("SELECT id, mime, data FROM notebook_images").fetchall()]


def ref_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """What each name in each note's Markdown points at (note_refs), so a restored note's links find the same targets even where
    two have the same name."""
    return [{"note_uid": r[0], "kind": r[1], "name": r[2], "target": r[3]}
            for r in conn.execute("SELECT note_uid, kind, name, target FROM note_refs ORDER BY note_uid, kind, name")]
