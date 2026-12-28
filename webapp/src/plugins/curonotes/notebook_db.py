"""Notebook documents, frontmatter fields, images and links. Entries and the sources a note cites are Curodemic's (db/entries.py).

Part of the db package; src/db/__init__.py re-exports every name.
"""

from __future__ import annotations
from ... import i18n

import base64
import hashlib
import html
import json
import random
import re
import sqlite3
import string
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from ...db.core import _HTML_TAG_RE, _WIKILINK_TARGET_RE, get_app_meta, set_app_meta
from ...db.labels import _attach_tags, _attach_tags_bulk, set_object_labels
from .note_body import _has_json_column, _markdown_and_refs, _save_note_refs, _store_body, markdown_blocks, note_names


def upsert_notebook_document(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    """Creates or updates a note. Its body is given as `blocks` (the editor's block list) and stored as Curo Markdown;
    without `blocks` the body is left as it is (a new note starts empty)."""
    data = dict(row)
    tags = data.pop("tags", None)
    properties = data.pop("properties", None)
    blocks = data.pop("blocks", None)
    data.pop("content_md", None)  # a whole row given back: its body is only changed through `blocks`
    cols = ["uid", "title", "document_type", "note_type", "is_template", "created_at", "updated_at"]
    content = None
    refs: list[tuple[str, str, str]] = []
    if blocks is not None:
        content = {"blocks": blocks}
        cols.append("content_md")
        data["content_md"], refs = _markdown_and_refs(conn, content)
        if _has_json_column(conn):
            cols.append("content_json")
            data["content_json"] = json.dumps(content)
    if "journal_week" in data:
        cols.append("journal_week")
        data["journal_week"] = data["journal_week"] or ""
    if "pinned" in data:
        cols.append("pinned")
        data["pinned"] = 1 if data["pinned"] else 0
    data["is_template"] = 1 if data.get("is_template") else 0
    if data["is_template"]:
        tags = []
    values = [data.get(c) for c in cols]
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "uid")
    conn.execute(
        f"INSERT INTO notebook_documents ({', '.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(uid) DO UPDATE SET {updates}",
        values,
    )
    if tags is not None:
        set_object_labels(conn, "notebook", data["uid"], tags)
    if properties is not None:
        set_notebook_properties(conn, data["uid"], properties)
    if content is not None:
        _save_note_refs(conn, data["uid"], refs)
        _rebuild_notebook_links(conn, data["uid"], content)
    conn.commit()
    if data.get("note_type"):
        ensure_notebook_note_type_option(conn, data["note_type"])


def _attach_notebook_properties(conn: sqlite3.Connection, d: dict[str, Any]) -> dict[str, Any]:
    d["properties"] = list_notebook_properties(conn, d["uid"])
    return d


def _attach_notebook_properties_bulk(conn: sqlite3.Connection, dicts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Batch form of `_attach_notebook_properties` -- one `IN (...)` query
    for the whole document list instead of one per row, same reasoning as
    `_attach_contact_phones_emails_bulk`. Mutates and returns `dicts` in
    place, same contract as `_attach_notebook_properties`."""
    if not dicts:
        return dicts
    ids = [d["uid"] for d in dicts]
    placeholders = ", ".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT * FROM notebook_properties WHERE notebook_uid IN ({placeholders}) "
        "ORDER BY position ASC, created_at ASC",
        ids,
    ).fetchall()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        grouped.setdefault(r["notebook_uid"], []).append(dict(r))
    for d in dicts:
        d["properties"] = grouped.get(d["uid"], [])
    return dicts


def get_notebook_document(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM notebook_documents WHERE uid = ?", (uid,)).fetchone()
    if row is None:
        return None
    return _attach_notebook_properties(conn, _attach_tags(conn, "notebook", dict(row)))


def list_notebook_documents(
    conn: sqlite3.Connection, label: str | None = None, scope: str = "notes"
) -> list[dict[str, Any]]:
    """All documents by default -- the "All documents" safety-net view for anything with no label at
        all. `label` narrows to one label's membership, for the Groups/Labels
        widget (Phase 3) -- note that's a different, narrower query than a
        label/group *page* actually needs (those already aggregate membership
        themselves via object_labels; this is just the plain per-label list).

        `scope` is "notes" (the default: templates stay out of every list),
        "templates" or "all" (backups).
    """
    if scope == "templates":  # templates are files (note_templates.py); what is listed is what the folder holds now
        from . import templates as note_templates

        note_templates.sync(conn)
    clauses: list[str] = []
    params: list[str] = []
    if scope == "notes":
        clauses.append("is_template = 0")
    elif scope == "templates":
        clauses.append("is_template = 1")
    if label:
        clauses.append(
            "uid IN (SELECT object_id FROM object_labels "
            "WHERE object_type = 'notebook' AND label_name = ?)"
        )
        params.append(label)
    query = "SELECT * FROM notebook_documents"
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY updated_at DESC"
    rows = conn.execute(query, params).fetchall()
    docs = _attach_tags_bulk(conn, "notebook", [dict(r) for r in rows])
    return _attach_notebook_properties_bulk(conn, docs)


def _folder_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every note (no templates) with just what folders need, so content is never loaded for a count. A note sits in one
    folder: its journal year, else its space, else Unfiled. Read once a request: the Notebook page asks four times."""
    from ...db.core import memo

    return memo(conn, ("folder rows",), lambda: _read_folder_rows(conn))


def _read_folder_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = [dict(r) for r in conn.execute(
        "SELECT uid, title, note_type, created_at, updated_at, journal_week, pinned FROM notebook_documents WHERE is_template = 0")]
    by_uid = {r["uid"]: r for r in rows}
    for uid, label in conn.execute("SELECT object_id, label_name FROM object_labels WHERE object_type = 'notebook' ORDER BY rowid"):
        row = by_uid.get(uid)
        if row is None:
            continue
        row.setdefault("tags", []).append(label)
    spaces = {uid: space for uid, space in conn.execute("SELECT object_id, space FROM object_spaces WHERE object_type = 'notebook'")}
    for row in rows:
        row.setdefault("tags", [])
        space = spaces.get(row["uid"])
        row["space"] = space
        if row["journal_week"]:
            row["folder"] = ("journal", row["journal_week"][:4])
        else:
            row["folder"] = ("space", space) if space else ("unfiled", "")
    _attach_tags_bulk(conn, "notebook", rows)
    return rows


def notebook_folder_of(conn: sqlite3.Connection, uid: str) -> tuple[str, str]:
    """The folder a note sits in as (kind, name); ("", "") for a template or a missing note."""
    row = next((r for r in _folder_rows(conn) if r["uid"] == uid), None)
    return row["folder"] if row else ("", "")


def list_notebook_subfolders(conn: sqlite3.Connection, space: str) -> list[dict[str, Any]]:
    """The sub-folders of a space folder: one per tag that its notes carry, with a count and the tag's own look."""
    counts: dict[str, dict[str, Any]] = {}
    for row in _folder_rows(conn):
        if row["folder"] != ("space", space):
            continue
        for item in row.get("tag_items") or []:
            if item.get("is_space"):
                continue
            entry = counts.setdefault(item["name"], {"name": item["name"], "color": item["color"], "icon": item["icon"], "count": 0})
            entry["count"] += 1
    return sorted(counts.values(), key=lambda e: e["name"].lower())


def get_journal_template(conn: sqlite3.Connection) -> str:
    """The uid of the template new journal entries start from, or an empty string."""
    from . import templates as note_templates

    uid = get_app_meta(conn, "notebook_journal_template") or ""
    if uid:
        note_templates.sync(conn)
    doc = get_notebook_document(conn, uid) if uid else None
    return uid if doc and doc["is_template"] else ""


def set_journal_template(conn: sqlite3.Connection, uid: str) -> None:
    set_app_meta(conn, "notebook_journal_template", uid or "")


def week_key(day) -> str:
    """The ISO year and week of a date, as `2026-42`."""
    year, week, _ = day.isocalendar()
    return f"{year}-{week:02d}"


def weeks_in_year(year: int) -> int:
    from datetime import date

    return date(year, 12, 28).isocalendar()[1]


def list_journal_years(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The years that have journal notes, newest first, with their note counts."""
    counts: dict[str, int] = {}
    for row in _folder_rows(conn):
        if row["folder"][0] == "journal":
            counts[row["folder"][1]] = counts.get(row["folder"][1], 0) + 1
    return [{"name": y, "count": c} for y, c in sorted(counts.items(), reverse=True)]


def journal_entry_for(conn: sqlite3.Connection, week: str) -> str | None:
    row = conn.execute("SELECT uid FROM notebook_documents WHERE journal_week = ? AND is_template = 0", (week,)).fetchone()
    return row["uid"] if row else None


def create_journal_entry(conn: sqlite3.Connection, week: str, template_uid: str = "") -> str:
    """A week's journal note: the existing one, or a new one that starts from the journal template."""
    existing = journal_entry_for(conn, week)
    if existing:
        return existing
    template = get_notebook_document(conn, template_uid) if template_uid else None
    blocks = (get_notebook_document_content(conn, template_uid) or {}).get("blocks", []) if template and template["is_template"] else []
    now = datetime.now(timezone.utc).isoformat()
    uid = str(uuid.uuid4())
    upsert_notebook_document(conn, {
        "uid": uid, "title": week, "blocks": blocks, "document_type": "full",
        "note_type": template["note_type"] if template else "", "created_at": now, "updated_at": now,
        "journal_week": week, "tags": [],
        "properties": [{"key": p["key"], "value": p["value"]} for p in template["properties"]] if template else [],
    })
    return uid


def journal_year_weeks(conn: sqlite3.Connection, year: str, current_week: str) -> list[dict[str, Any]]:
    """Every week of a year with the note written that week, if any, for the week strip."""
    notes = {r["journal_week"]: r["uid"] for r in conn.execute(
        "SELECT uid, journal_week FROM notebook_documents WHERE journal_week LIKE ? AND is_template = 0", (year + "-%",))}
    return [
        {"week": f"{year}-{n:02d}", "nr": n, "uid": notes.get(f"{year}-{n:02d}"), "is_current": f"{year}-{n:02d}" == current_week}
        for n in range(1, weeks_in_year(int(year)) + 1)
    ]


def set_notebook_pinned(conn: sqlite3.Connection, uid: str, pinned: bool) -> None:
    conn.execute("UPDATE notebook_documents SET pinned = ? WHERE uid = ? AND is_template = 0", (1 if pinned else 0, uid))
    conn.commit()


def list_pinned_notebook_documents(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The pinned notes, most recently edited first, with the same fields a folder row shows."""
    rows = sorted((r for r in _folder_rows(conn) if r["pinned"]), key=lambda r: r["updated_at"] or "", reverse=True)
    looks = notebook_note_type_looks(conn)
    for row in rows:
        content = conn.execute("SELECT content_md FROM notebook_documents WHERE uid = ?", (row["uid"],)).fetchone()
        row["subtitle"] = _first_line(content[0]) if content else ""
        look = looks.get(row["note_type"] or "", dict(NOTEBOOK_TYPE_LOOK_FALLBACK))
        row["type_icon"], row["type_color"] = look["icon"], look["color"]
    return rows


def get_folder_readme(conn: sqlite3.Connection, label_name: str) -> str:
    """The quick-thoughts readme saved for a label or project folder, or an empty string."""
    row = conn.execute("SELECT body FROM notebook_folder_readmes WHERE label_name = ?", (label_name,)).fetchone()
    return row["body"] if row else ""


def set_folder_readme(conn: sqlite3.Connection, label_name: str, body: str) -> None:
    """Saves a folder readme; an empty body removes the row."""
    body = (body or "").strip()
    if not body:
        conn.execute("DELETE FROM notebook_folder_readmes WHERE label_name = ?", (label_name,))
    else:
        conn.execute(
            "INSERT INTO notebook_folder_readmes (label_name, body, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(label_name) DO UPDATE SET body = excluded.body, updated_at = excluded.updated_at",
            (label_name, body, datetime.now(timezone.utc).isoformat()),
        )
    conn.commit()


_RECENT_OPENED_KEY = "notebook_recently_opened"
_RECENT_OPENED_KEPT = 12


def note_opened(conn: sqlite3.Connection, uid: str) -> None:
    """Remembers that a note was opened, for the Secretariat's two most recently opened notes."""
    uids = [u for u in recent_opened_note_uids(conn) if u != uid]
    set_app_meta(conn, _RECENT_OPENED_KEY, json.dumps([uid] + uids[:_RECENT_OPENED_KEPT - 1]))


def recent_opened_note_uids(conn: sqlite3.Connection) -> list[str]:
    """Uids of the notes opened lately, latest first."""
    try:
        uids = json.loads(get_app_meta(conn, _RECENT_OPENED_KEY) or "[]")
    except (json.JSONDecodeError, TypeError):
        return []
    return [u for u in uids if isinstance(u, str)]


def recent_notebook_documents(conn: sqlite3.Connection, limit: int = 5) -> list[dict[str, Any]]:
    """The most recently edited notes, for the home's Recent card."""
    rows = conn.execute("SELECT uid, title FROM notebook_documents WHERE is_template = 0 ORDER BY updated_at DESC LIMIT ?", (limit,))
    return [dict(r) for r in rows]


def list_notebook_folders(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    """The home's folders: one per space that holds notes, with Unfiled last. A note sits in exactly one folder."""
    from ...db.labels import get_group_style

    counts: dict[tuple[str, str], dict[str, Any]] = {}
    for row in _folder_rows(conn):
        if row["folder"][0] == "journal":
            continue
        entry = counts.setdefault(row["folder"], {"kind": row["folder"][0], "name": row["folder"][1], "count": 0, "last": ""})
        entry["count"] += 1
        entry["last"] = max(entry["last"], row["updated_at"] or "")
    out: dict[str, list[dict[str, Any]]] = {"spaces": []}
    for (kind, name), entry in counts.items():
        if kind == "space":
            style = get_group_style(conn, name)
            entry["color"], entry["icon"] = style["color"] or "gray", style["icon"] or "folder"
        else:
            entry["color"], entry["icon"] = "gray", "inbox"
        out["spaces"].append(entry)
    out["spaces"].sort(key=lambda e: (e["kind"] == "unfiled", e["name"].lower()))
    return out


def list_notebook_folder_documents(
    conn: sqlite3.Connection, kind: str, name: str, note_type: str = "", sort: str = "created", query: str = "",
    limit: int = 30, offset: int = 0, tag: str = "",
) -> tuple[list[dict[str, Any]], int]:
    """One page of a folder's notes and the total, filtered by tag (a sub-folder), type and a title search."""
    rows = [r for r in _folder_rows(conn) if r["folder"] == (kind, name if kind != "unfiled" else "")]
    if tag:
        rows = [r for r in rows if tag in {i["name"] for i in r.get("tag_items") or []}]
    if note_type:
        rows = [r for r in rows if r["note_type"] == note_type]
    if query:
        needle = query.lower()
        rows = [r for r in rows if needle in (r["title"] or "").lower()]
    if sort == "title":
        rows.sort(key=lambda r: (r["title"] or "").lower())
    elif kind == "journal":
        rows.sort(key=lambda r: r["journal_week"], reverse=True)
    elif sort == "updated":
        rows.sort(key=lambda r: r["updated_at"] or "", reverse=True)
    else:
        rows.sort(key=lambda r: r["created_at"] or "", reverse=True)
    total = len(rows)
    page = rows[offset: offset + limit]
    for row in page:
        content = conn.execute("SELECT content_md FROM notebook_documents WHERE uid = ?", (row["uid"],)).fetchone()
        row["subtitle"] = _first_line(content[0]) if content else ""
    return page, total


def _first_line(content_md: str, limit: int = 110) -> str:
    """The first line of a note's body text, for the list's subtitle: the first paragraph, quote or list item."""
    from . import markdown as notebook_markdown

    try:
        blocks = notebook_markdown.markdown_to_blocks(content_md or "")
    except Exception:  # noqa: BLE001 -- a list row never fails over one note's text
        return ""
    for block in blocks:
        data = block.get("data") or {}
        raw = ""
        if block.get("type") in ("paragraph", "quote"):
            raw = data.get("text") or ""
        elif block.get("type") == "list" and data.get("items"):
            first = data["items"][0]
            raw = first.get("content", "") if isinstance(first, dict) else str(first)
        text = html.unescape(_HTML_TAG_RE.sub("", raw)).strip()
        if text:
            return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
    return ""


def list_notebook_note_types_in_use(conn: sqlite3.Connection) -> list[str]:
    """The Type picker's suggestion list --
        same "in use" shape as `list_tag_names_in_use` for Labels, not a
        hardcoded starter list: whatever `note_type` values currently exist on
        at least one document, nothing more. A type naturally drops off this
        list the moment nothing uses it any more (the last document carrying
        it gets re-typed or deleted) -- there's no separate registry table to
        clean up, unlike labels' `label_config` (note_type has no config of
        its own, just this one free-text column), so "in use" and "known" are
        the same query. `ms_allow_new` on the properties modal's Type field is
        what lets a brand-new type be typed in the first place; this is just
        what gets suggested afterward.
    """
    rows = conn.execute(
        "SELECT DISTINCT note_type FROM notebook_documents WHERE TRIM(note_type) != '' ORDER BY note_type COLLATE NOCASE"
    ).fetchall()
    return [r["note_type"] for r in rows]


def delete_notebook_document(conn: sqlite3.Connection, uid: str) -> None:
    conn.execute("DELETE FROM notebook_documents WHERE uid = ?", (uid,))
    conn.execute("DELETE FROM object_labels WHERE object_type = 'notebook' AND object_id = ?", (uid,))
    conn.execute("DELETE FROM notebook_properties WHERE notebook_uid = ?", (uid,))
    from ..curodemic.entries_db import forget_note

    forget_note(conn, uid)
    conn.execute("DELETE FROM note_refs WHERE note_uid = ?", (uid,))
    conn.commit()


def list_notebook_properties(conn: sqlite3.Connection, notebook_uid: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM notebook_properties WHERE notebook_uid = ? ORDER BY position ASC, created_at ASC",
        (notebook_uid,),
    ).fetchall()
    return [dict(r) for r in rows]


def set_notebook_properties(conn: sqlite3.Connection, notebook_uid: str, items: list[dict[str, Any]]) -> None:
    """Rows with a blank key are dropped silently -- an empty row in the
    form is "no property here", not a property with no name -- same
    "blank value means absent" rule set_contact_phones uses for blank
    numbers."""
    conn.execute("DELETE FROM notebook_properties WHERE notebook_uid = ?", (notebook_uid,))
    now = datetime.now(timezone.utc).isoformat()
    position = 0
    for item in items:
        key = (item.get("key") or "").strip()
        if not key:
            continue
        conn.execute(
            "INSERT INTO notebook_properties (uid, notebook_uid, key, value, position, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), notebook_uid, key, (item.get("value") or "").strip(), position, now),
        )
        position += 1
    conn.commit()


def list_notebook_property_keys_in_use(conn: sqlite3.Connection) -> list[str]:
    """The property-key picker's suggestion list -- same "in use"
        shape as `list_notebook_note_types_in_use`/`list_tag_names_in_use`,
        across every document's properties, not scoped to one document: a key
        like "DOI" typed on one document should be pickable on another without
        retyping it. Distinct across the whole table (not just this
        document's own rows, which `list_notebook_properties` already
        covers), case-sensitive (keys are display labels like "DOI"/
        "Institution", not a normalized vocabulary the way note_type's
        canonical list is proposed to become).
    """
    rows = conn.execute(
        "SELECT DISTINCT key FROM notebook_properties WHERE TRIM(key) != '' ORDER BY key COLLATE NOCASE"
    ).fetchall()
    return [r["key"] for r in rows]


BUILTIN_NOTEBOOK_FIELD_UIDS: dict[str, str] = {
    "title": "builtin-title",
    "author": "builtin-author",
    "note_type": "builtin-note_type",
}

NOTEBOOK_TYPE_LOOK_FALLBACK = {"color": "gray", "icon": "file-text"}

# Field types the schema table offers (Settings > Notebook's Type picker).
# Only these two carry an option list -- NOTEBOOK_FIELD_OPTION_TYPES below.
NOTEBOOK_FIELD_TYPES = [
    ("text", "Text"),
    ("number", "Number"),
    ("date", "Date"),
    ("select", "Select"),
    ("multi-select", "Multi-select"),
    ("boolean", "Boolean"),
    ("url", "URL"),
]

NOTEBOOK_FIELD_OPTION_TYPES = frozenset({"select", "multi-select"})


def _attach_notebook_field_options(conn: sqlite3.Connection, field: dict[str, Any]) -> dict[str, Any]:
    field["options"] = (
        list_notebook_field_options(conn, field["uid"]) if field["type"] in NOTEBOOK_FIELD_OPTION_TYPES else []
    )
    return field


def list_notebook_field_config(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM notebook_field_config ORDER BY position ASC, created_at ASC"
    ).fetchall()
    return [_attach_notebook_field_options(conn, dict(r)) for r in rows]


def get_notebook_field_config(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM notebook_field_config WHERE uid = ?", (uid,)).fetchone()
    return _attach_notebook_field_options(conn, dict(row)) if row else None


def _next_notebook_field_position(conn: sqlite3.Connection) -> float:
    row = conn.execute("SELECT MAX(position) AS m FROM notebook_field_config").fetchone()
    return (row["m"] or 0) + 1


def upsert_notebook_field_config(conn: sqlite3.Connection, row: dict[str, Any]) -> str:
    """Create (no `uid`) or update (existing `uid`) one field definition --
        same single-call-site contract as upsert_label_config/upsert_holiday. A
        new field is appended after the last position; an existing field keeps
        its position unless the caller explicitly reorders it.

        `options`: same pop-then-
        write-the-child-rows shape as upsert_notebook_document's `tags`/
        `properties` -- absent means "leave the option list alone", present
        (even `[]`) replaces it via set_notebook_field_options.
    """
    data = dict(row)
    options = data.pop("options", None)
    uid = data.get("uid") or str(uuid.uuid4())
    existing = get_notebook_field_config(conn, uid) if data.get("uid") else None
    position = data.get("position")
    if position is None:
        position = existing["position"] if existing else _next_notebook_field_position(conn)
    created_at = data.get("created_at") or (existing["created_at"] if existing else datetime.now(timezone.utc).isoformat())
    builtin = data.get("builtin")
    if builtin is None:
        builtin = existing["builtin"] if existing else 0
    conn.execute(
        "INSERT INTO notebook_field_config (uid, key, label, type, default_value, position, builtin, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(uid) DO UPDATE SET key=excluded.key, label=excluded.label, type=excluded.type, "
        "default_value=excluded.default_value, position=excluded.position, builtin=excluded.builtin",
        (
            uid, data.get("key") or "", data.get("label") or data.get("key") or "",
            data.get("type") or "text", data.get("default_value"),
            position, 1 if builtin else 0, created_at,
        ),
    )
    conn.commit()
    if options is not None:
        set_notebook_field_options(conn, uid, options)
    return uid


def new_notebook_field_key(conn: sqlite3.Connection, label: str) -> str:
    """Stored name for a new field: the label's slug plus a short random id (`birth_date_k3x9`), unique among fields."""
    slug = re.sub(r"[^a-z0-9]+", "_", unicodedata.normalize("NFKD", label or "").encode("ascii", "ignore").decode().lower())
    slug = slug.strip("_")[:24].strip("_") or "field"
    taken = {r["key"].lower() for r in conn.execute("SELECT key FROM notebook_field_config")}
    while True:
        key = f"{slug}_{''.join(random.choices(string.ascii_lowercase + string.digits, k=4))}"
        if key not in taken:
            return key


def delete_notebook_field_config(conn: sqlite3.Connection, uid: str) -> None:
    field = conn.execute("SELECT key FROM notebook_field_config WHERE uid = ?", (uid,)).fetchone()
    if field is not None:
        conn.execute(
            "DELETE FROM notebook_properties WHERE LOWER(key) = LOWER(?) "
            "AND notebook_uid IN (SELECT uid FROM notebook_documents WHERE is_template = 1)",
            (field["key"],),
        )
    conn.execute("DELETE FROM notebook_field_config WHERE uid = ?", (uid,))
    conn.execute("DELETE FROM notebook_field_options WHERE field_uid = ?", (uid,))
    conn.commit()


def list_notebook_field_options(conn: sqlite3.Connection, field_uid: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM notebook_field_options WHERE field_uid = ? ORDER BY position ASC, created_at ASC",
        (field_uid,),
    ).fetchall()
    return [dict(r) for r in rows]


def set_notebook_field_options(conn: sqlite3.Connection, field_uid: str, items: list[dict[str, Any]]) -> None:
    """Rows with a blank value are dropped silently -- same "blank means
    absent" rule set_notebook_properties uses for a blank key."""
    conn.execute("DELETE FROM notebook_field_options WHERE field_uid = ?", (field_uid,))
    now = datetime.now(timezone.utc).isoformat()
    position = 0
    for item in items:
        value = (item.get("value") or "").strip()
        if not value:
            continue
        conn.execute(
            "INSERT INTO notebook_field_options (uid, field_uid, value, color, icon, position, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), field_uid, value, item.get("color") or None, item.get("icon") or None, position, now),
        )
        position += 1
    conn.commit()


_NOTEBOOK_BUILTIN_FIELDS_SEEDED_KEY = "notebook_builtin_fields_seeded_v1"


def seed_builtin_notebook_fields(conn: sqlite3.Connection) -> None:
    """title/author/note_type always appear in Settings > Notebook -- see notebook_field_config's own CREATE
        TABLE comment. Runs once (app_meta marker): re-running on
        every connect would otherwise replace note_type's option list (color/
        icon) with these defaults on every restart, silently discarding
        anything the user already repainted from Settings.
    """
    if get_app_meta(conn, _NOTEBOOK_BUILTIN_FIELDS_SEEDED_KEY):
        return
    upsert_notebook_field_config(conn, {
        "uid": BUILTIN_NOTEBOOK_FIELD_UIDS["title"], "key": "title", "label": "Title",
        "type": "text", "builtin": 1, "position": -3,
    })
    upsert_notebook_field_config(conn, {
        "uid": BUILTIN_NOTEBOOK_FIELD_UIDS["author"], "key": "author", "label": "Author",
        "type": "text", "builtin": 1, "position": -2,
    })
    upsert_notebook_field_config(conn, {
        "uid": BUILTIN_NOTEBOOK_FIELD_UIDS["note_type"], "key": "note_type", "label": "Type",
        "type": "select", "builtin": 1, "position": -1, "options": [],
    })
    set_app_meta(conn, _NOTEBOOK_BUILTIN_FIELDS_SEEDED_KEY, "1")


def ensure_notebook_note_type_option(conn: sqlite3.Connection, note_type: str) -> None:
    """A note_type typed for the first time (document_properties_modal's
        free-text "new type" path -- still possible, the "known inconsistency"
        its own comment flags) gets a real option row with a neutral fallback
        look, so it immediately shows up in Settings > Notebook ready to be
        repainted instead of silently having no editable color/icon anywhere.
        Called from upsert_notebook_document; a no-op once the value already
        has an option.
    """
    note_type = (note_type or "").strip()
    if not note_type:
        return
    field = get_notebook_field_config(conn, BUILTIN_NOTEBOOK_FIELD_UIDS["note_type"])
    if field is None or any(o["value"] == note_type for o in field["options"]):
        return
    now = datetime.now(timezone.utc).isoformat()
    position = max((o["position"] for o in field["options"]), default=-1) + 1
    conn.execute(
        "INSERT INTO notebook_field_options (uid, field_uid, value, color, icon, position, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            str(uuid.uuid4()), field["uid"], note_type,
            NOTEBOOK_TYPE_LOOK_FALLBACK["color"], NOTEBOOK_TYPE_LOOK_FALLBACK["icon"],
            position, now,
        ),
    )
    conn.commit()


def notebook_note_type_looks(conn: sqlite3.Connection) -> dict[str, dict[str, str]]:
    """Every note_type's current color/icon, keyed by value -- the one
    place routers/notebook.py reads to paint the Browse rail/rows (and,
    eventually, any other note_type badge) instead of a hardcoded Python
    dict, so a color/icon edited from Settings > Notebook takes effect
    everywhere note_type renders."""
    field = get_notebook_field_config(conn, BUILTIN_NOTEBOOK_FIELD_UIDS["note_type"])
    if field is None:
        return {}
    return {
        o["value"]: {"color": o["color"] or NOTEBOOK_TYPE_LOOK_FALLBACK["color"], "icon": o["icon"] or NOTEBOOK_TYPE_LOOK_FALLBACK["icon"]}
        for o in field["options"]
    }


def notebook_note_type_look(conn: sqlite3.Connection, note_type: str) -> dict[str, str]:
    """Single-value convenience wrapper around notebook_note_type_looks --
    the fallback look for a blank/unknown note_type (a document with no
    Type picked yet, or a race with ensure_notebook_note_type_option)."""
    return notebook_note_type_looks(conn).get(note_type, dict(NOTEBOOK_TYPE_LOOK_FALLBACK))


def get_notebook_document_content(conn: sqlite3.Connection, uid: str, names=None) -> dict[str, Any] | None:
    """The note's body as the editor's block list, read from its Markdown: {"blocks": [...]}. None only when the note does not
    exist. Links, mentions and citations find what they pointed at when the note was saved (`note_refs`), even after a rename;
    citation notes are written again from the library. `names` (notebook_markdown_names.from_db) saves reading every name when
    many notes are read at once."""
    if _has_json_column(conn):  # before migration 182 the blocks are still the note (an earlier migration reading it)
        old = conn.execute("SELECT content_json FROM notebook_documents WHERE uid = ?", (uid,)).fetchone()
        if old is None:
            return None
        try:
            return {"blocks": json.loads(old[0] or "{}").get("blocks") or []}
        except (ValueError, AttributeError):
            return {"blocks": []}
    row = conn.execute("SELECT content_md FROM notebook_documents WHERE uid = ?", (uid,)).fetchone()
    if row is None:
        return None
    return {"blocks": markdown_blocks(conn, row["content_md"] or "", note_names(conn, uid, names))}



# ---- Figure pictures: stored once by content hash, referenced from notes by URL ----
IMAGE_URL_PREFIX = "/notebook/images/"
_IMAGE_ID_RE = re.compile(r"^[0-9a-f]{64}$")
_DATA_URL_RE = re.compile(r"^data:(image/(?:jpeg|png|gif|webp));base64,(.*)$", re.DOTALL)


def store_notebook_image(conn: sqlite3.Connection, data: bytes, mime: str) -> str:
    """Saves a picture (idempotent: the id is the SHA-256 of its bytes) and returns the id."""
    image_id = hashlib.sha256(data).hexdigest()
    conn.execute(
        "INSERT OR IGNORE INTO notebook_images (id, mime, data, created_at) VALUES (?, ?, ?, ?)",
        (image_id, mime, data, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()
    return image_id


def get_notebook_image(conn: sqlite3.Connection, image_id: str) -> dict[str, Any] | None:
    if not _IMAGE_ID_RE.match(image_id or ""):
        return None
    row = conn.execute("SELECT id, mime, data FROM notebook_images WHERE id = ?", (image_id,)).fetchone()
    return dict(row) if row else None


def _image_blocks(content: dict[str, Any]):
    for block in content.get("blocks", []) or []:
        if isinstance(block, dict) and block.get("type") == "image" and isinstance(block.get("data"), dict):
            yield block["data"]


def externalize_content_images(conn: sqlite3.Connection, content: dict[str, Any]) -> bool:
    """Moves every embedded picture of a content dict into the image store, in place. Returns whether anything changed."""
    changed = False
    for data in _image_blocks(content):
        entries = data.get("images") if isinstance(data.get("images"), list) else []
        legacy = isinstance(data.get("url"), str) and data["url"].startswith("data:")
        if legacy:  # a figure saved by the old image block
            entries = [{"src": data.pop("url"), "alt": data.get("caption", "")}]
            data["images"] = entries
            changed = True
        for entry in entries:
            match = _DATA_URL_RE.match(entry.get("src", "")) if isinstance(entry, dict) else None
            if match:
                try:
                    raw = base64.b64decode(match.group(2), validate=False)
                except ValueError:
                    continue
                entry["src"] = IMAGE_URL_PREFIX + store_notebook_image(conn, raw, match.group(1))
                changed = True
    return changed


def inline_content_images(conn: sqlite3.Connection, content: dict[str, Any]) -> dict[str, Any]:
    """A copy of the content with stored pictures turned back into data URLs, for export."""
    content = json.loads(json.dumps(content))
    for data in _image_blocks(content):
        for entry in data.get("images") or []:
            src = entry.get("src", "") if isinstance(entry, dict) else ""
            if src.startswith(IMAGE_URL_PREFIX):
                image = get_notebook_image(conn, src[len(IMAGE_URL_PREFIX):])
                if image:
                    entry["src"] = f"data:{image['mime']};base64,{base64.b64encode(image['data']).decode('ascii')}"
    return content


def _rebuild_notebook_image_refs(conn: sqlite3.Connection, uid: str, content: dict[str, Any]) -> None:
    used = {
        entry["src"][len(IMAGE_URL_PREFIX):]
        for data in _image_blocks(content) for entry in data.get("images") or []
        if isinstance(entry, dict) and str(entry.get("src", "")).startswith(IMAGE_URL_PREFIX)
    }
    conn.execute("DELETE FROM notebook_image_refs WHERE doc_uid = ?", (uid,))
    conn.executemany("INSERT OR IGNORE INTO notebook_image_refs (doc_uid, image_id) VALUES (?, ?)", [(uid, i) for i in used])
    # A picture nobody uses any more goes, unless it was uploaded in the last day and its note is still unsaved.
    cutoff = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    conn.execute(
        "DELETE FROM notebook_images WHERE created_at < ? AND id NOT IN (SELECT image_id FROM notebook_image_refs)", (cutoff,)
    )


def migrate_document_images(conn: sqlite3.Connection, uid: str) -> None:
    """Moves a note's embedded pictures into the store the first time it is opened after the update."""
    row = conn.execute("SELECT content_md, updated_at FROM notebook_documents WHERE uid = ?", (uid,)).fetchone()
    if row is None or "data:image" not in (row["content_md"] or ""):
        return
    content = get_notebook_document_content(conn, uid)
    if content is not None and externalize_content_images(conn, content):
        _store_body(conn, uid, content, row["updated_at"])
        _rebuild_notebook_image_refs(conn, uid, content)
        conn.commit()


def content_markdown(conn: sqlite3.Connection, content: dict[str, Any] | str) -> str:
    """The note body as Curo Markdown, the one form a note is stored in (canon.md, Curo Markdown)."""
    if isinstance(content, str):
        try:
            content = json.loads(content or "{}")
        except ValueError:
            return ""
    return _markdown_and_refs(conn, content or {})[0]


def set_notebook_document_content(conn: sqlite3.Connection, uid: str, content: dict[str, Any]) -> bool:
    externalize_content_images(conn, content)
    changed = _store_body(conn, uid, content, datetime.now(timezone.utc).isoformat())
    if changed > 0:
        from ..curodemic.entries_db import _rebuild_notebook_bibliography_from_footnotes, _rebuild_notebook_glossary_terms

        _rebuild_notebook_links(conn, uid, content)
        _rebuild_notebook_glossary_terms(conn, uid, content)
        _rebuild_notebook_bibliography_from_footnotes(conn, uid, content)
        _rebuild_notebook_image_refs(conn, uid, content)
    conn.commit()
    return changed > 0


def _extract_wikilink_target_uids(content: dict[str, Any]) -> list[str]:
    """Every target uid currently linked from `content`'s own markers,
    document order, de-duped on first appearance -- see
    `_WIKILINK_TARGET_RE`'s own comment for why this is a flat regex pass
    rather than a block-structure walk."""
    text = json.dumps(content)
    seen: list[str] = []
    for m in _WIKILINK_TARGET_RE.finditer(text):
        uid = m.group(1)
        if uid and uid not in seen:
            seen.append(uid)
    return seen


def set_notebook_links(conn: sqlite3.Connection, source_uid: str, target_uids: list[str]) -> None:
    """Whole-list replace, same "delete everything, re-insert" convention
    as set_notebook_citations/set_notebook_glossary_terms -- the only
    caller is `_rebuild_notebook_links` below, never a route directly."""
    conn.execute("DELETE FROM notebook_links WHERE source_uid = ?", (source_uid,))
    now = datetime.now(timezone.utc).isoformat()
    for target_uid in target_uids:
        if target_uid == source_uid:
            continue  # a document can't link to itself
        conn.execute(
            "INSERT OR IGNORE INTO notebook_links (source_uid, target_uid, created_at) VALUES (?, ?, ?)",
            (source_uid, target_uid, now),
        )
    conn.commit()


def _rebuild_notebook_links(conn: sqlite3.Connection, uid: str, content: dict[str, Any]) -> None:
    set_notebook_links(conn, uid, _extract_wikilink_target_uids(content))


def list_notebook_backlinks(conn: sqlite3.Connection, uid: str) -> list[dict[str, Any]]:
    """Other documents whose content currently links TO this one -- the
    Relationships sidebar tab's "Linked from" section
    (roadmap-mvp-to-full-product-checklist's "Backlink/outbound-link
    queries powering the relationships sidebar section"). Server-rendered
    on page load only (no live client-side update the way Outline/
    Footnotes get) -- unlike this document's own outbound links, another
    document's content isn't loaded into this page's DOM for a client-side
    walk to ever find."""
    rows = conn.execute(
        "SELECT d.* FROM notebook_documents d JOIN notebook_links l ON l.source_uid = d.uid "
        "WHERE l.target_uid = ? AND d.is_template = 0 ORDER BY d.updated_at DESC",
        (uid,),
    ).fetchall()
    docs = [dict(r) for r in rows]
    type_looks = notebook_note_type_looks(conn)
    for d in docs:
        look = type_looks.get(d.get("note_type") or "", dict(NOTEBOOK_TYPE_LOOK_FALLBACK))
        d["type_icon"] = look["icon"]
        d["type_color"] = look["color"]
    return docs


def search_notebook_documents(
    conn: sqlite3.Connection, q: str = "", exclude_uid: str | None = None, limit: int = 20, rank_for: str | None = None
) -> list[dict[str, Any]]:
    """The wikilink inline tool's own search/pick autocomplete (static/
    notebook/notebook_wikilinks.js, GET /notebook/search) -- resolves a
    link to a real target uid at creation time (roadmap: "not fuzzy
    title-text matching at render time"), so this is only ever called from
    that one picker, never used to re-resolve an existing link later. Plain
    substring match on title, most-recently-updated first when `q` is
    blank (so opening the picker with nothing typed yet still shows
    something useful instead of an empty list). Each result carries its
    note_type's color/icon (notebook_note_type_looks) so the picker's
    dropdown and the inline marker it creates can both render the same
    look with no second lookup."""
    q = (q or "").strip().lower()
    rows = conn.execute(
        "SELECT uid, title, note_type FROM notebook_documents WHERE is_template = 0 ORDER BY updated_at DESC"
    ).fetchall()
    docs = [dict(r) for r in rows]
    if exclude_uid:
        docs = [d for d in docs if d["uid"] != exclude_uid]
    if q:
        docs = [d for d in docs if q in (d["title"] or "").lower()]
    if rank_for:
        # Recommended order: same project (a shared project label) first, then a shared label, then A-Z.
        labels = {
            r["label_name"]
            for r in conn.execute("SELECT label_name FROM object_labels WHERE object_type = 'notebook' AND object_id = ?", (rank_for,))
        }
        projects = {
            r["name"] for r in conn.execute("SELECT name FROM label_config WHERE is_project = 1")
        } & labels
        doc_labels: dict[str, set[str]] = {}
        for r in conn.execute("SELECT object_id, label_name FROM object_labels WHERE object_type = 'notebook'"):
            doc_labels.setdefault(r["object_id"], set()).add(r["label_name"])

        def tier(d: dict[str, Any]) -> int:
            mine = doc_labels.get(d["uid"], set())
            if mine & projects:
                return 0
            return 1 if mine & labels else 2

        docs.sort(key=lambda d: (tier(d), (d["title"] or "").lower()))
    type_looks = notebook_note_type_looks(conn)
    for d in docs:
        look = type_looks.get(d.get("note_type") or "", dict(NOTEBOOK_TYPE_LOOK_FALLBACK))
        d["color"] = look["color"]
        d["icon"] = look["icon"]
    return docs[:limit]


def search_link_targets(
    conn: sqlite3.Connection, q: str = "", exclude_uid: str | None = None, kinds: str = "all", limit: int = 40
) -> list[dict[str, Any]]:
    """What the link picker offers: entries first, then notes in the same project, the same label, and all others.

    Each result has a `group` heading, a `kind` (entry or doc), a subtitle and its icon and color. Within a
    group the order is A to Z. `kinds="doc"` leaves entries out."""
    q = (q or "").strip().lower()
    items: list[dict[str, Any]] = []
    if kinds != "doc":
        from ..curodemic.entries_db import entry_kind_looks, list_glossary_terms

        looks = entry_kind_looks(conn)
        for e in list_glossary_terms(conn):
            if q and not any(q in n.lower() for n in [e["term"], *e["aliases"]]):
                continue
            look = looks.get(e["kind"], {"icon": "tag", "color": "teal"})
            items.append({"kind": "entry", "uid": e["uid"], "title": e["term"], "subtitle": e["kind"],
                          "icon": look["icon"], "color": look["color"], "group": i18n.N_("Entries")})
    rows = [r for r in _folder_rows(conn) if r["uid"] != exclude_uid and (not q or q in (r["title"] or "").lower())]
    mine = next((r for r in _folder_rows(conn) if r["uid"] == exclude_uid), None)
    my_tags = set(mine["tags"]) if mine else set()
    my_space = mine["space"] if mine else None
    looks = notebook_note_type_looks(conn)
    docs = []
    for r in rows:
        tags = set(r["tags"])
        group = "Same tag" if tags & my_tags else "Same space" if my_space and r["space"] == my_space else "Notes"
        look = looks.get(r["note_type"] or "", dict(NOTEBOOK_TYPE_LOOK_FALLBACK))
        folder = r["folder"][1]
        docs.append({"kind": "doc", "uid": r["uid"], "title": r["title"] or "Untitled", "subtitle": folder or r["note_type"] or "",
                     "note_type": r["note_type"] or "", "icon": look["icon"], "color": look["color"], "group": group})
    order = {"Same tag": 0, "Same space": 1, "Notes": 2}
    docs.sort(key=lambda d: (order[d["group"]], d["title"].lower()))
    return (items + docs)[:limit]


def list_notebook_content_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """uid, title and Markdown of every note (templates excluded), by title, for find and replace."""
    rows = conn.execute("SELECT uid, title, content_md FROM notebook_documents WHERE is_template = 0 ORDER BY title COLLATE NOCASE")
    return [dict(r) for r in rows]


def notebook_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every note (no templates) with its space, tags and folder, for the explorer."""
    return _folder_rows(conn)


def set_notebook_title(conn: sqlite3.Connection, uid: str, title: str) -> None:
    from ..curotrack.media_db import _now

    conn.execute("UPDATE notebook_documents SET title = ?, updated_at = ? WHERE uid = ?", (title.strip(), _now(), uid))
    conn.commit()


def list_templates_using_field(conn: sqlite3.Connection, key: str) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(
        "SELECT d.uid, d.title FROM notebook_documents d JOIN notebook_properties p ON p.notebook_uid = d.uid "
        "WHERE d.is_template = 1 AND LOWER(p.key) = LOWER(?) GROUP BY d.uid ORDER BY d.title COLLATE NOCASE",
        (key,),
    )]
