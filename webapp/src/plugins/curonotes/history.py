"""Curonotes' part of the API history: one note with its fields, tags, space and the names its Markdown points at.

The snapshot and restore of api_history for notes; they register themselves in api_history.SNAPSHOTS and RESTORES, so the shell's
history never reads Curonotes' tables (MG-2).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ... import db
from ...api_history import RESTORES, SNAPSHOTS, _put_rows, _rows


def _note(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    doc = conn.execute("SELECT * FROM notebook_documents WHERE uid = ?", (uid,)).fetchone()
    if doc is None:
        return None
    return {"doc": dict(doc), "properties": _rows(conn, "SELECT * FROM notebook_properties WHERE notebook_uid = ? ORDER BY uid", (uid,)),
            "labels": _rows(conn, "SELECT * FROM object_labels WHERE object_type = 'notebook' AND object_id = ? ORDER BY label_name", (uid,)),
            "space": _rows(conn, "SELECT * FROM object_spaces WHERE object_type = 'notebook' AND object_id = ?", (uid,)),
            "refs": _rows(conn, "SELECT kind, name, target FROM note_refs WHERE note_uid = ? ORDER BY kind, name", (uid,))}


def _restore_note(conn: sqlite3.Connection, uid: str, snap: dict[str, Any] | None) -> None:
    if snap is None:
        db.delete_notebook_document(conn, uid)
        return
    from . import markdown_names as notebook_markdown_names

    doc = dict(snap["doc"])
    old_blocks = doc.pop("content_json", None)  # a change kept before notes became Markdown only (migration 182)
    if old_blocks is not None and not doc.get("content_md"):
        try:
            content = {"blocks": json.loads(old_blocks or "{}").get("blocks") or []}
        except (ValueError, AttributeError):
            content = {"blocks": []}
    else:
        names = notebook_markdown_names.from_db(conn).with_pins([(r["kind"], r["name"], r["target"]) for r in snap.get("refs", [])])
        content = {"blocks": db.markdown_blocks(conn, doc.get("content_md") or "", names)}
    snap = {**snap, "doc": doc}
    conn.execute("DELETE FROM notebook_properties WHERE notebook_uid = ?", (uid,))
    conn.execute("DELETE FROM object_labels WHERE object_type = 'notebook' AND object_id = ?", (uid,))
    conn.execute("DELETE FROM object_spaces WHERE object_type = 'notebook' AND object_id = ?", (uid,))
    _put_rows(conn, "notebook_documents", [snap["doc"]])
    _put_rows(conn, "notebook_properties", snap["properties"])
    _put_rows(conn, "object_labels", snap["labels"])
    _put_rows(conn, "object_spaces", snap.get("space", []))
    conn.commit()
    updated = snap["doc"]["updated_at"]
    db.set_notebook_document_content(conn, uid, content)
    conn.execute("UPDATE notebook_documents SET updated_at = ? WHERE uid = ?", (updated, uid))
    conn.commit()


SNAPSHOTS["note"] = _note
RESTORES["note"] = _restore_note
