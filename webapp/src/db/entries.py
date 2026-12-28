"""Curodemic's entries (terms, people, places and every other kind), their sections and references, the entries a note
mentions, and the sources a note cites: the citation system's own tables (MG-2).

Part of the db package; src/db/__init__.py re-exports every name. The note itself is the Notebook's (db/notebook.py).
"""

from __future__ import annotations
from .. import i18n

import html
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from .core import _HTML_TAG_RE, _collect_block_text
from .citations import format_citation_display, get_citation
from ..plugins.curonotes.notebook_db import get_notebook_document, get_notebook_document_content


def forget_note(conn: sqlite3.Connection, uid: str) -> None:
    """A deleted note's place in the entries: what it referenced and what it chose to leave out."""
    conn.execute("DELETE FROM glossary_term_references WHERE ref_type = 'notebook' AND ref_uid = ?", (uid,))
    conn.execute("DELETE FROM notebook_glossary_excluded_terms WHERE notebook_uid = ?", (uid,))


def entries_of_notes(conn: sqlite3.Connection, uids: list[str]) -> list[dict[str, str]]:
    """The entries attached to any of these notes, alphabetical, with their definitions (a document's glossary)."""
    if not uids:
        return []
    rows = conn.execute("SELECT DISTINCT t.term, t.definition FROM notebook_glossary_terms g JOIN glossary_terms t ON t.uid = g.term_uid "
                        "WHERE g.notebook_uid IN (" + ",".join("?" * len(uids)) + ") ORDER BY t.term COLLATE NOCASE", uids).fetchall()
    return [{"term": r["term"], "definition": r["definition"] or ""} for r in rows]


def list_document_entry_names(conn: sqlite3.Connection, notebook_uid: str) -> list[dict[str, Any]]:
    """The entries attached to a note with every name that links them in its text, for the dotted links."""
    rows = conn.execute(
        "SELECT t.uid, t.term, t.kind, t.aliases_json, k.match_mode FROM notebook_glossary_terms g JOIN glossary_terms t ON t.uid = g.term_uid "
        "LEFT JOIN entry_kinds k ON k.name = t.kind WHERE g.notebook_uid = ?", (notebook_uid,)).fetchall()
    out = []
    for r in rows:
        try:
            aliases = json.loads(r["aliases_json"] or "[]")
        except (json.JSONDecodeError, TypeError):
            aliases = []
        names = [n for n in [r["term"], *aliases] if str(n).strip()]
        if r["match_mode"] == "abbreviation":
            names += [v for n in names for v in name_abbreviations(str(n).strip())]
        out.append({"uid": r["uid"], "kind": r["kind"], "names": names})
    return out


def detach_notebook_glossary_term(conn: sqlite3.Connection, notebook_uid: str, term_uid: str) -> None:
    """Stops linking one entry in one note; it stays off through the exclusion list."""
    remaining = [r["term_uid"] for r in conn.execute(
        "SELECT term_uid FROM notebook_glossary_terms WHERE notebook_uid = ? ORDER BY position", (notebook_uid,)) if r["term_uid"] != term_uid]
    set_notebook_glossary_terms(conn, notebook_uid, remaining)




def list_notebook_citations(conn: sqlite3.Connection, notebook_uid: str) -> list[dict[str, Any]]:
    """This document's sources in the document's own order (Notebook Sources, 5.9.0). `ref` is the picker value: the source's
    uid, or `uid@edition`."""
    from .. import sources

    rows = conn.execute(
        "SELECT citation_uid, edition_uid FROM notebook_citations WHERE notebook_uid = ? ORDER BY position ASC, created_at ASC",
        (notebook_uid,),
    ).fetchall()
    out = []
    for r in rows:
        c = sources.lookup(conn, sources.ref_of(r[0], r[1] or ""))
        if c:
            out.append(c)
    return out


def set_notebook_citations(conn: sqlite3.Connection, notebook_uid: str, citation_uids: list[str]) -> None:
    """Replaces a document's whole attached-citation list in the given order; `uid@edition` cites that edition."""
    from .. import sources

    now = datetime.now(timezone.utc).isoformat()
    refs = [sources.from_plack(conn, ref) or ref for ref in dict.fromkeys(citation_uids)]  # an owned book cited here becomes a source
    conn.execute("DELETE FROM notebook_citations WHERE notebook_uid = ?", (notebook_uid,))
    seen = set()
    for position, ref in enumerate(dict.fromkeys(refs)):
        citation_uid, _, edition_uid = ref.partition("@")
        if citation_uid in seen:
            continue
        seen.add(citation_uid)
        conn.execute(
            "INSERT INTO notebook_citations (notebook_uid, citation_uid, edition_uid, position, created_at) VALUES (?, ?, ?, ?, ?)",
            (notebook_uid, citation_uid, edition_uid, position, now),
        )
    conn.commit()


def attach_notebook_citation(conn: sqlite3.Connection, notebook_uid: str, citation_uid: str, position: float = 0, created_at: str | None = None,
                             edition_uid: str = "") -> None:
    """Idempotent single-row attach -- used by export.py's backup restore,
    where notebook_citations rows are restored independently of (and after)
    both the document and citation pools, unlike set_notebook_citations'
    whole-list-replace shape which would need every row collected first."""
    conn.execute(
        "INSERT OR REPLACE INTO notebook_citations (notebook_uid, citation_uid, edition_uid, position, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (notebook_uid, citation_uid, edition_uid or "", position, created_at or datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


def add_notebook_citation_if_missing(conn: sqlite3.Connection, notebook_uid: str, citation_uid: str) -> None:
    """Appends one citation to a document's bibliography only if it isn't
    already attached -- never reorders or touches existing rows, unlike
    set_notebook_citations' whole-list replace. The footnote auto-add pass
    (roadmap item J's "bibliography auto-add", _rebuild_notebook_bibliography_
    from_footnotes below) is the only caller; the reverse direction (removing
    a citation from the bibliography) is deliberately never driven by this,
    per that roadmap item's own text."""
    existing = conn.execute(
        "SELECT 1 FROM notebook_citations WHERE notebook_uid = ? AND citation_uid = ?",
        (notebook_uid, citation_uid),
    ).fetchone()
    if existing:
        return
    max_position = conn.execute(
        "SELECT MAX(position) FROM notebook_citations WHERE notebook_uid = ?", (notebook_uid,)
    ).fetchone()[0]
    next_position = (max_position + 1) if max_position is not None else 0
    conn.execute(
        "INSERT INTO notebook_citations (notebook_uid, citation_uid, position, created_at) VALUES (?, ?, ?, ?)",
        (notebook_uid, citation_uid, next_position, datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


# Matches a footnote marker's `data-footnote-data` attribute inside
# the block list's own JSON-serialized text (static/notebook/
# notebook_footnotes.js stamps this onto each `.cdx-footnote-ref` span via
# `setAttribute("data-footnote-data", JSON.stringify(data))` -- the browser
# HTML-entity-escapes the JSON's own quotes to `&quot;` when it lands in
# `innerHTML`, so the captured group is valid JSON after `html.unescape`).
# Same "flat regex over the whole serialized dict" approach as
# `_WIKILINK_TARGET_RE` above, for the same reason: this looks for one very
# specific attribute pattern, not prose text, so it doesn't need to know
# which block type the marker ended up inside.
_FOOTNOTE_DATA_RE = re.compile(r'data-footnote-data=\\?"([^"\\]*)\\?"')


def _extract_footnote_citation_uids(content: dict[str, Any]) -> list[str]:
    """Every citation uid referenced by any footnote/endnote marker in
    `content` -- single-citation kinds (page_citation/ibidem/opere_citato/
    confer/passim) store `{citation: {uid, ...}, page}`, apud stores
    `{citations: {original: {...}, secondary: {...}}, page}` (two sources,
    both counted); Custom note markers carry no `data-footnote-data` at all
    and are silently skipped. Document order, de-duped on first appearance."""
    text = json.dumps(content)
    seen: list[str] = []

    def _add(citation: Any) -> None:
        if isinstance(citation, dict):
            uid = citation.get("uid")
            if uid and uid not in seen:
                seen.append(uid)

    for m in _FOOTNOTE_DATA_RE.finditer(text):
        try:
            data = json.loads(html.unescape(m.group(1)))
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(data, dict):
            continue
        _add(data.get("citation"))
        citations = data.get("citations")
        if isinstance(citations, dict):
            _add(citations.get("original"))
            _add(citations.get("secondary"))
    return seen


def _rebuild_notebook_bibliography_from_footnotes(conn: sqlite3.Connection, uid: str, content: dict[str, Any]) -> None:
    """Auto-add pass run on every content save (roadmap item J, session 9c)
    -- mirrors `_rebuild_notebook_links`'s "recomputed on every save" shape,
    but append-only (`add_notebook_citation_if_missing`), never removing a
    citation the user attached directly without a footnote ever referencing
    it, per that item's own text."""
    from .. import citation_handles

    for citation_uid in _extract_footnote_citation_uids(content):
        add_notebook_citation_if_missing(conn, uid, citation_uid)
        citation_handles.ensure(conn, citation_uid)  # a source gets its handle the first time it is cited




ENTRY_KIND_DEFAULT = "Term"


def _entry_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["aliases"] = [str(x) for x in json.loads(d.pop("aliases_json", "[]") or "[]") if str(x).strip()]
    except (json.JSONDecodeError, TypeError):
        d["aliases"] = []
    d["kind"] = d.get("kind") or ENTRY_KIND_DEFAULT
    d["subject"] = d.get("subject") or ""
    return d


def list_glossary_terms(conn: sqlite3.Connection, q: str = "", kind: str = "", subject: str = "") -> list[dict[str, Any]]:
    """Entries, alphabetical by name. `q` is a case-insensitive match on name, alternate names or text; `kind` and `subject` narrow to one."""
    rows = conn.execute("SELECT * FROM glossary_terms ORDER BY term COLLATE NOCASE ASC").fetchall()
    terms = [_entry_row(r) for r in rows]
    if kind:
        terms = [t for t in terms if t["kind"] == kind]
    if subject:
        terms = [t for t in terms if t["subject"].casefold() == subject.casefold()]
    q = (q or "").strip().casefold()
    if q:
        terms = [
            t for t in terms
            if q in t["term"].casefold() or q in t["definition"].casefold() or any(q in a.casefold() for a in t["aliases"])
        ]
    return terms


def get_glossary_term(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM glossary_terms WHERE uid = ?", (uid,)).fetchone()
    return _entry_row(row) if row else None


def upsert_glossary_term(conn: sqlite3.Connection, row: dict[str, Any]) -> str:
    """Creates or updates an entry. `kind`, `aliases` and `wiki_uid` are only written when given."""
    now = datetime.now(timezone.utc).isoformat()
    uid = row.get("uid") or str(uuid.uuid4())
    existing = conn.execute("SELECT uid FROM glossary_terms WHERE uid = ?", (uid,)).fetchone()
    if existing:
        conn.execute(
            "UPDATE glossary_terms SET term = ?, definition = ?, updated_at = ? WHERE uid = ?",
            (row.get("term") or "", row.get("definition") or "", now, uid),
        )
    else:
        conn.execute(
            "INSERT INTO glossary_terms (uid, term, definition, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (uid, row.get("term") or "", row.get("definition") or "", row.get("created_at") or now, now),
        )
    if row.get("kind") is not None:
        kind = (row["kind"] or "").strip() or ENTRY_KIND_DEFAULT
        ensure_entry_kind(conn, kind)
        conn.execute("UPDATE glossary_terms SET kind = ? WHERE uid = ?", (kind, uid))
    if row.get("subject") is not None:
        subject = ensure_entry_subject(conn, row["subject"])
        conn.execute("UPDATE glossary_terms SET subject = ? WHERE uid = ?", (subject, uid))
    if row.get("aliases") is not None:
        aliases = [a.strip() for a in row["aliases"] if a and a.strip()]
        conn.execute("UPDATE glossary_terms SET aliases_json = ? WHERE uid = ?", (json.dumps(aliases), uid))
    if row.get("wiki_uid") is not None:
        conn.execute("UPDATE glossary_terms SET wiki_uid = ? WHERE uid = ?", (row["wiki_uid"] or "", uid))
    conn.commit()
    return uid


# Common kinds start with a fitting icon and color; any other kind gets the plain tag, and all can be changed.
_KIND_STARTER_LOOKS = {
    "person": ("user", "blue"), "people": ("users", "blue"), "place": ("map-pin", "green"), "event": ("calendar", "orange"),
    "organization": ("building", "violet"), "institution": ("building", "violet"), "concept": ("lightbulb", "amber"),
    "war": ("flag", "red"), "period": ("clock", "sand"), "country": ("flag", "sky"), "city": ("map-pin", "green"),
}


def ensure_entry_kind(conn: sqlite3.Connection, name: str) -> None:
    """A kind typed for the first time gets a default look the user can change later."""
    name = (name or "").strip()
    if not name:
        return
    if conn.execute("SELECT 1 FROM entry_kinds WHERE name = ?", (name,)).fetchone():
        return
    position = (conn.execute("SELECT COALESCE(MAX(position), 0) FROM entry_kinds").fetchone()[0] or 0) + 1
    icon, color = _KIND_STARTER_LOOKS.get(name.lower(), ("tag", "teal"))
    conn.execute("INSERT INTO entry_kinds (name, icon, color, position) VALUES (?, ?, ?, ?)", (name, icon, color, position))
    conn.commit()


def ensure_entry_subject(conn: sqlite3.Connection, name: str) -> str:
    """The stored spelling of a subject, creating it when new; an empty name means no subject."""
    name = (name or "").strip()
    if not name:
        return ""
    row = conn.execute("SELECT name FROM entry_subjects WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
    if row:
        return row["name"]
    conn.execute("INSERT INTO entry_subjects (name, color) VALUES (?, ?)", (name, "teal"))
    conn.commit()
    return name


def list_entry_subjects(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every subject with its colour and how many entries are filed under it, alphabetical."""
    rows = conn.execute(
        "SELECT s.name, s.color, (SELECT COUNT(*) FROM glossary_terms t WHERE t.subject = s.name) AS used "
        "FROM entry_subjects s ORDER BY s.name COLLATE NOCASE").fetchall()
    return [dict(r) for r in rows]


def save_entry_subject(conn: sqlite3.Connection, original: str, name: str, color: str) -> dict[str, str] | None:
    """Creates a subject (`original` empty) or updates one, renaming it on its entries when the name changes.

    Returns {"field", "message"} when the input is refused."""
    name = (name or "").strip()
    if not name:
        return {"field": "name", "message": "A subject needs a name"}
    if any(s["name"].lower() == name.lower() and s["name"] != original for s in list_entry_subjects(conn)):
        return {"field": "name", "message": "A subject with this name already exists"}
    if original and conn.execute("SELECT 1 FROM entry_subjects WHERE name = ?", (original,)).fetchone():
        conn.execute("UPDATE entry_subjects SET name = ?, color = ? WHERE name = ?", (name, color or "teal", original))
        conn.execute("UPDATE glossary_terms SET subject = ? WHERE subject = ?", (name, original))
    else:
        conn.execute("INSERT INTO entry_subjects (name, color) VALUES (?, ?)", (name, color or "teal"))
    conn.commit()
    return None


def delete_entry_subject(conn: sqlite3.Connection, name: str) -> dict[str, str] | None:
    """Deletes a subject nobody uses; a subject with entries stays until they are moved."""
    used = conn.execute("SELECT COUNT(*) FROM glossary_terms WHERE subject = ?", (name,)).fetchone()[0]
    if used:
        return {"field": "name", "message": f"{used} entr{'ies use' if used != 1 else 'y uses'} this subject, change them first"}
    conn.execute("DELETE FROM entry_subjects WHERE name = ?", (name,))
    conn.commit()
    return None


def list_entry_kinds(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Every kind with its look and its fields (names only, in order)."""
    ensure_entry_kind(conn, ENTRY_KIND_DEFAULT)
    rows = conn.execute("SELECT * FROM entry_kinds ORDER BY position, name COLLATE NOCASE").fetchall()
    fields: dict[str, list[str]] = {}
    for r in conn.execute("SELECT kind, name FROM entry_kind_fields ORDER BY position, rowid"):
        fields.setdefault(r["kind"], []).append(r["name"])
    return [{**dict(r), "fields": fields.get(r["name"], [])} for r in rows]


MATCH_MODES = {"exact": "Exact", "relative": i18n.N_("Relative"), "abbreviation": "Allow abbreviations"}
DEFAULT_MATCH_MODE = "relative"


def save_entry_kind(
    conn: sqlite3.Connection, original: str, name: str, icon: str, color: str, keep_fields: list[str], new_fields: list[str],
    match_mode: str | None = None,
) -> dict[str, str] | None:
    """Creates a kind (`original` empty) or updates one, renaming it everywhere when its name changes.

    Existing field names never change: only the ones in `keep_fields` stay, and `new_fields` are added.
    Returns {"field", "message"} when the input is refused."""
    name = (name or "").strip()
    if not name:
        return {"field": "name", "message": "A type needs a name"}
    if match_mode is not None and match_mode not in MATCH_MODES:
        return {"field": "match_mode", "message": "Pick exact, relative or allow abbreviations"}
    if original == ENTRY_KIND_DEFAULT and name != ENTRY_KIND_DEFAULT:
        return {"field": "name", "message": f"{ENTRY_KIND_DEFAULT} is the default type and keeps its name"}
    taken = {k["name"].lower() for k in list_entry_kinds(conn) if k["name"] != original}
    if name.lower() in taken:
        return {"field": "name", "message": "A type with this name already exists"}
    existing = [k for k in list_entry_kinds(conn) if k["name"] == original]
    current_fields = existing[0]["fields"] if existing else []
    kept = [f for f in current_fields if f in set(keep_fields or [])]
    added: list[str] = []
    for f in new_fields or []:
        f = (f or "").strip()
        if f and f.lower() not in {x.lower() for x in kept + added}:
            added.append(f)
    if original and existing:
        if original != name:
            conn.execute("UPDATE entry_kinds SET name = ? WHERE name = ?", (name, original))
            conn.execute("UPDATE glossary_terms SET kind = ? WHERE kind = ?", (name, original))
            conn.execute("UPDATE entry_kind_fields SET kind = ? WHERE kind = ?", (name, original))
        conn.execute("UPDATE entry_kinds SET icon = ?, color = ?, match_mode = COALESCE(?, match_mode) WHERE name = ?", (icon or "tag", color or "teal", match_mode, name))
        conn.execute("DELETE FROM entry_kind_fields WHERE kind = ?", (name,))
    else:
        position = (conn.execute("SELECT COALESCE(MAX(position), 0) FROM entry_kinds").fetchone()[0] or 0) + 1
        conn.execute("INSERT INTO entry_kinds (name, icon, color, position, match_mode) VALUES (?, ?, ?, ?, ?)",
                     (name, icon or "tag", color or "teal", position, match_mode or DEFAULT_MATCH_MODE))
    for position, field in enumerate(kept + added):
        conn.execute("INSERT INTO entry_kind_fields (kind, name, position) VALUES (?, ?, ?)", (name, field, position))
    conn.commit()
    return None


def delete_entry_kind(conn: sqlite3.Connection, name: str) -> dict[str, str] | None:
    """Deletes a kind nobody uses; the default kind and kinds with entries stay."""
    if name == ENTRY_KIND_DEFAULT:
        return {"field": "name", "message": f"{ENTRY_KIND_DEFAULT} is the default type and cannot be deleted"}
    used = conn.execute("SELECT COUNT(*) FROM glossary_terms WHERE kind = ?", (name,)).fetchone()[0]
    if used:
        return {"field": "name", "message": f"{used} entr{'ies use' if used != 1 else 'y uses'} this type, change them first"}
    conn.execute("DELETE FROM entry_kinds WHERE name = ?", (name,))
    conn.execute("DELETE FROM entry_kind_fields WHERE kind = ?", (name,))
    conn.commit()
    return None


def set_entry_kind_look(conn: sqlite3.Connection, name: str, icon: str, color: str) -> None:
    ensure_entry_kind(conn, name)
    conn.execute("UPDATE entry_kinds SET icon = ?, color = ? WHERE name = ?", (icon or "tag", color or "teal", name))
    conn.commit()


def entry_kind_fields(conn: sqlite3.Connection, kind: str) -> list[str]:
    return next((k["fields"] for k in list_entry_kinds(conn) if k["name"] == kind), [])


def entry_field_values(conn: sqlite3.Connection, term_uid: str, kind: str) -> dict[str, str]:
    """What an entry holds for each of its kind's fields (stored as titled text boxes named like the field)."""
    stored = {s["title"]: s["body"] for s in list_glossary_sections(conn, term_uid)}
    return {name: stored.get(name, "") for name in entry_kind_fields(conn, kind)}


def entry_custom_sections(conn: sqlite3.Connection, term_uid: str, kind: str) -> list[dict[str, Any]]:
    """The titled text boxes of an entry that are not one of its kind's fields."""
    names = set(entry_kind_fields(conn, kind))
    return [s for s in list_glossary_sections(conn, term_uid) if s["title"] not in names]


def entry_kind_looks(conn: sqlite3.Connection) -> dict[str, dict[str, str]]:
    return {k["name"]: {"icon": k["icon"], "color": k["color"]} for k in list_entry_kinds(conn)}


def list_entry_mentions(conn: sqlite3.Connection, term_uid: str) -> list[dict[str, Any]]:
    """The notes an entry is attached to, newest edit first."""
    from ..plugins.curonotes import interface as notes_interface

    uids = [r[0] for r in conn.execute("SELECT notebook_uid FROM notebook_glossary_terms WHERE term_uid = ?", (term_uid,))]
    return [{k: n[k] for k in ("uid", "title", "note_type")} for n in notes_interface.notes(conn, uids, newest_first=True)]


def list_entries_citing(conn: sqlite3.Connection, citation_uid: str) -> list[dict[str, Any]]:
    """The entries that list a citation as a reference, with their page span."""
    rows = conn.execute(
        "SELECT * FROM (SELECT t.uid, t.term, r.page_start, r.page_end FROM glossary_term_references r JOIN glossary_terms t ON t.uid = r.term_uid "
        "WHERE r.ref_type = 'citation' AND r.ref_uid = ? "
        "UNION ALL SELECT t.uid, t.term, s.page_start, s.page_end FROM glossary_section_refs s JOIN glossary_terms t ON t.uid = s.term_uid "
        "WHERE s.citation_uid = ?) ORDER BY term COLLATE NOCASE",
        (citation_uid, citation_uid),
    ).fetchall()
    return [{**dict(r), "pages": format_page_range(r["page_start"], r["page_end"])} for r in rows]


def list_notes_citing(conn: sqlite3.Connection, citation_uid: str) -> list[dict[str, Any]]:
    """The notes whose bibliography holds a citation, A to Z."""
    from ..plugins.curonotes import interface as notes_interface

    uids = [r[0] for r in conn.execute("SELECT notebook_uid FROM notebook_citations WHERE citation_uid = ?", (citation_uid,))]
    return [{"uid": n["uid"], "title": n["title"]} for n in notes_interface.notes(conn, uids)]


def list_glossary_sections(conn: sqlite3.Connection, term_uid: str) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM glossary_term_sections WHERE term_uid = ? ORDER BY position, rowid", (term_uid,)).fetchall()
    return [dict(r) for r in rows]


def set_glossary_sections(conn: sqlite3.Connection, term_uid: str, sections: list[tuple[str, str]]) -> None:
    """Replaces a term's extra text blocks with (title, body) pairs, in order; a block with neither is dropped."""
    conn.execute("DELETE FROM glossary_term_sections WHERE term_uid = ?", (term_uid,))
    position = 0
    for title, body in sections:
        title, body = (title or "").strip(), (body or "").strip()
        if not title and not body:
            continue
        position += 1
        conn.execute(
            "INSERT INTO glossary_term_sections (uid, term_uid, title, body, position) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), term_uid, title, body, position),
        )
    conn.commit()


def restore_glossary_section(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO glossary_term_sections (uid, term_uid, title, body, position) VALUES (?, ?, ?, ?, ?)",
        (row["uid"], row["term_uid"], row.get("title") or "", row.get("body") or "", row.get("position") or 0),
    )
    conn.commit()


def set_glossary_section_refs(conn: sqlite3.Connection, term_uid: str, refs: dict[str, tuple[str, str, str]]) -> None:
    """Replaces an entry's per-section references: {section_key: (citation_uid, page_start, page_end)}."""
    conn.execute("DELETE FROM glossary_section_refs WHERE term_uid = ?", (term_uid,))
    for key, (citation_uid, start, end) in refs.items():
        if citation_uid:
            conn.execute(
                "INSERT OR REPLACE INTO glossary_section_refs (term_uid, section_key, citation_uid, page_start, page_end) VALUES (?, ?, ?, ?, ?)",
                (term_uid, key, citation_uid, (start or "").strip(), (end or "").strip()),
            )
    conn.commit()


def set_glossary_section_ref(conn: sqlite3.Connection, term_uid: str, key: str, citation_uid: str, start: str = "", end: str = "") -> None:
    """One reference, added or replaced; used when a backup is restored."""
    conn.execute(
        "INSERT OR REPLACE INTO glossary_section_refs (term_uid, section_key, citation_uid, page_start, page_end) VALUES (?, ?, ?, ?, ?)",
        (term_uid, key, citation_uid, start or "", end or ""),
    )
    conn.commit()


def list_glossary_section_refs(conn: sqlite3.Connection, term_uid: str) -> dict[str, dict[str, Any]]:
    """The entry's per-section references by section key, with the citation's display name and the page text.
    A reference to a deleted citation is left out."""
    out = {}
    for r in conn.execute("SELECT section_key, citation_uid, page_start, page_end FROM glossary_section_refs WHERE term_uid = ?", (term_uid,)).fetchall():
        c = get_citation(conn, r["citation_uid"])
        if c is None:
            continue
        out[r["section_key"]] = {
            "ref_uid": r["citation_uid"], "name": format_citation_display(c), "page_start": r["page_start"], "page_end": r["page_end"],
            "pages": format_page_range(r["page_start"], r["page_end"]), "is_web": (c.get("type") or "") == "webpage",
        }
    return out


def delete_glossary_term(conn: sqlite3.Connection, uid: str) -> None:
    conn.execute("DELETE FROM glossary_section_refs WHERE term_uid = ?", (uid,))
    conn.execute("DELETE FROM glossary_terms WHERE uid = ?", (uid,))
    conn.execute("DELETE FROM notebook_glossary_terms WHERE term_uid = ?", (uid,))
    conn.execute("DELETE FROM glossary_term_references WHERE term_uid = ?", (uid,))
    conn.execute("DELETE FROM glossary_term_sections WHERE term_uid = ?", (uid,))
    conn.execute("DELETE FROM notebook_glossary_excluded_terms WHERE term_uid = ?", (uid,))
    conn.commit()


def list_notebook_glossary_terms(conn: sqlite3.Connection, notebook_uid: str) -> list[dict[str, Any]]:
    """This document's attached terms, in the document's own order -- the
    one query the sidebar Glossary tab uses. Same shape as
    list_notebook_citations, plus `auto` (item H, session 7) so a caller
    can tell an auto-detected attachment apart from a manually-picked one
    without a second query."""
    rows = conn.execute(
        "SELECT g.*, ng.auto AS auto FROM glossary_terms g JOIN notebook_glossary_terms ng ON ng.term_uid = g.uid "
        "WHERE ng.notebook_uid = ? ORDER BY ng.position ASC, ng.created_at ASC",
        (notebook_uid,),
    ).fetchall()
    return [dict(r) for r in rows]


def group_entries_by_kind(conn: sqlite3.Connection, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Entries grouped under their kind, in the kinds' own order, each group with its icon and color."""
    out = []
    for kind in list_entry_kinds(conn):
        members = [e for e in entries if (e.get("kind") or ENTRY_KIND_DEFAULT) == kind["name"]]
        if members:
            out.append({"kind": kind["name"], "icon": kind["icon"], "color": kind["color"], "entries": members})
    return out


def group_entries_by_kind_and_subject(conn: sqlite3.Connection, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Entries grouped by kind and then by subject: Person Archeology, Person Ancient Greece, then the persons with no subject."""
    colors = {s["name"]: s["color"] for s in list_entry_subjects(conn)}
    out = []
    for kind in list_entry_kinds(conn):
        members = [e for e in entries if (e.get("kind") or ENTRY_KIND_DEFAULT) == kind["name"]]
        names = sorted({e["subject"] for e in members if e.get("subject")}, key=str.casefold) + [""]
        for subject in names:
            group = [e for e in members if (e.get("subject") or "") == subject]
            if group:
                out.append({"kind": kind["name"], "icon": kind["icon"], "color": kind["color"], "subject": subject,
                            "subject_color": colors.get(subject, "teal"), "entries": group})
    return out


def set_notebook_glossary_terms(conn: sqlite3.Connection, notebook_uid: str, term_uids: list[str]) -> None:
    """Replaces a document's whole *manually*-attached term list -- same
    "delete, then re-insert in the given order" convention as
    set_notebook_citations, extended for item H (session 7, auto-detect)
    to manage the two tables that convention introduced. Every term_uid
    submitted here always lands as a manual (auto=0) row, whether it was
    previously absent, already manual, or auto-attached -- the attach
    modal checkbox always wins over whatever the text scan decided. Any
    term that was attached before this call (manually or automatically)
    but is missing from the new list is removed and recorded in
    notebook_glossary_excluded_terms, so the next content save's
    auto-detect pass (_rebuild_notebook_glossary_terms) doesn't silently
    re-add a match the user just removed -- the roadmap's "manually remove
    an auto-applied one to override a false positive" rule. A term_uid
    that IS in the new list has any existing exclusion cleared, since
    attaching it again is the user reversing that override."""
    now = datetime.now(timezone.utc).isoformat()
    new_uids = list(dict.fromkeys(term_uids))
    previously_attached = {
        row["term_uid"]
        for row in conn.execute(
            "SELECT term_uid FROM notebook_glossary_terms WHERE notebook_uid = ?", (notebook_uid,)
        ).fetchall()
    }
    conn.execute("DELETE FROM notebook_glossary_terms WHERE notebook_uid = ?", (notebook_uid,))
    for position, term_uid in enumerate(new_uids):
        conn.execute(
            "INSERT INTO notebook_glossary_terms (notebook_uid, term_uid, position, created_at, auto) "
            "VALUES (?, ?, ?, ?, 0)",
            (notebook_uid, term_uid, position, now),
        )
        conn.execute(
            "DELETE FROM notebook_glossary_excluded_terms WHERE notebook_uid = ? AND term_uid = ?",
            (notebook_uid, term_uid),
        )
    for term_uid in previously_attached - set(new_uids):
        conn.execute(
            "INSERT OR REPLACE INTO notebook_glossary_excluded_terms (notebook_uid, term_uid, created_at) "
            "VALUES (?, ?, ?)",
            (notebook_uid, term_uid, now),
        )
    conn.commit()


def attach_notebook_glossary_term(
    conn: sqlite3.Connection, notebook_uid: str, term_uid: str, position: float = 0,
    created_at: str | None = None, auto: int = 0,
) -> None:
    """Idempotent single-row attach -- used by export.py's backup restore,
    same shape as attach_notebook_citation. `auto` defaults to 0 (manual)
    for any caller that predates item H (session 7); a backup payload
    written since then carries the real stored value."""
    conn.execute(
        "INSERT OR REPLACE INTO notebook_glossary_terms (notebook_uid, term_uid, position, created_at, auto) "
        "VALUES (?, ?, ?, ?, ?)",
        (notebook_uid, term_uid, position, created_at or datetime.now(timezone.utc).isoformat(), int(auto)),
    )
    conn.commit()


def attach_notebook_glossary_excluded_term(
    conn: sqlite3.Connection, notebook_uid: str, term_uid: str, created_at: str | None = None
) -> None:
    """Idempotent single-row attach for the auto-detect override table
    (roadmap item H, session 7) -- used by export.py's backup restore,
    same shape as attach_notebook_glossary_term."""
    conn.execute(
        "INSERT OR REPLACE INTO notebook_glossary_excluded_terms (notebook_uid, term_uid, created_at) "
        "VALUES (?, ?, ?)",
        (notebook_uid, term_uid, created_at or datetime.now(timezone.utc).isoformat()),
    )
    conn.commit()


_NOTEBOOK_TEXT_SKIP_BLOCK_TYPES = {"code"}


def _extract_notebook_plain_text(content: dict[str, Any]) -> str:
    """Flattens a note's blocks into one lowercase plain-text blob
    for glossary term-occurrence scanning (`_rebuild_notebook_glossary_
    terms` below). Unlike `_extract_wikilink_target_uids`'s flat regex over
    the *whole* serialized dict (safe there because it only looks for one
    very specific attribute pattern), term matching needs real prose text,
    not structural JSON noise -- a block's own `"type": "paragraph"` value
    could coincidentally equal a real glossary term, so this walks each
    block's `data` payload only, never its `type` field. Code blocks are
    skipped outright (source code text shouldn't trigger a glossary
    match). Inline HTML tags (bold/italic/wikilink spans Editor.js embeds
    directly in `text` fields) are stripped to a space rather than deleted
    outright, so a tag boundary can't accidentally fuse two separate words
    into one token."""
    parts: list[str] = []
    for block in content.get("blocks", []) or []:
        if not isinstance(block, dict) or block.get("type") in _NOTEBOOK_TEXT_SKIP_BLOCK_TYPES:
            continue
        _collect_block_text(block.get("data", {}), parts)
    text = _HTML_TAG_RE.sub(" ", " ".join(parts))
    return text.lower()


def _detect_glossary_term_uids(conn: sqlite3.Connection, content: dict[str, Any]) -> list[str]:
    """Every glossary term whose own text literally appears (case-
    insensitive, whole-word) in `content`'s plain text -- the scan
    `_rebuild_notebook_glossary_terms` below acts on."""
    text = _extract_notebook_plain_text(content)
    if not text.strip():
        return []
    # Looking names up in the set of the note's words is about 45 times faster than one regular expression per
    # entry; only names with spaces or punctuation fall back to a phrase search, and only when every word of
    # the name is in the note at all.
    text = text.lower()
    words = set(re.findall(r"\w+", text))
    detected = []
    modes = {r["name"]: r["match_mode"] for r in conn.execute("SELECT name, match_mode FROM entry_kinds")}
    for row in conn.execute("SELECT uid, term, kind, aliases_json FROM glossary_terms").fetchall():
        mode = modes.get(row["kind"]) or DEFAULT_MATCH_MODE
        try:
            aliases = json.loads(row["aliases_json"] or "[]")
        except (json.JSONDecodeError, TypeError):
            aliases = []
        names = [(row["term"] or "").strip().lower()] + [str(a).strip().lower() for a in aliases]
        if mode == "abbreviation":
            names += [v.lower() for n in names for v in name_abbreviations(n)]
        for n in names:
            if not n:
                continue
            tokens = re.findall(r"\w+", n)
            if not tokens:
                continue
            if mode == "exact":
                if (n in words) if re.fullmatch(r"\w+", n) else re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text):
                    detected.append(row["uid"])
                    break
            elif re.fullmatch(r"\w+", n):
                if any(n + ending in words for ending in _INFLECTIONS):
                    detected.append(row["uid"])
                    break
            elif all(t in words or any(t + e in words for e in _INFLECTIONS) for t in tokens) and re.search(_INFLECTED_PHRASE.format(re.escape(n)), text):
                detected.append(row["uid"])
                break
    return detected


def name_abbreviations(name: str) -> list[str]:
    """The ways a person's name is shortened: every given name may become its initial (A. L. Lincoln, A.L. Lincoln, A L Lincoln, A.L.Lincoln);
    the last word is the surname and always stays whole. A name of one word has none."""
    words = name.split()
    if len(words) < 2:
        return []
    *given, surname = words
    out: list[str] = []
    for mask in range(1, 2 ** len(given)):
        parts = [(w[0], True) if mask >> i & 1 else (w, False) for i, w in enumerate(given) if w]
        for dot in (".", ""):
            for sep in (" ", ""):
                for last_sep in (" ", ""):
                    if last_sep == "" and dot == "":
                        continue
                    text = ""
                    for i, (w, short) in enumerate(parts):
                        text += w + (dot if short else "")
                        if i < len(parts) - 1:
                            text += sep if short and parts[i + 1][1] else " "
                    out.append(text + last_sep + surname)
    if len(given) > 1:  # the first initial alone, the other given names dropped
        out += [f"{given[0][0]}{dot}{sep}{surname}" for dot, sep in ((".", " "), (".", ""), ("", " "))]
    return sorted(set(out), key=lambda v: (-len(v), v))


# A name matches a word that starts with it and ends with an ordinary inflection (magazin: magazine, magazinul, magazinelor), never a longer
# word built on it (magazinare) or one that merely contains it (inmagazinat), so no entry needs a list of its forms.
_INFLECTIONS = ("", "e", "i", "a", "ă", "s", "es", "ed", "ing", "ul", "le", "ii", "ei", "ile", "ele", "lor", "uri", "ului", "ilor", "elor", "urile", "urilor")
_INFLECTED_PHRASE = r"\b{}(?:" + "|".join(e for e in _INFLECTIONS if e) + r")?\b"


def autofill_notebook_glossary_terms(conn: sqlite3.Connection, notebook_uid: str) -> dict[str, Any]:
    """The sidebar's Auto-fill button: attaches every glossary term found in the saved document.

    Unlike the pass on each save, an explicit Auto-fill also brings back terms the user removed
    earlier (and clears their exclusion), since pressing it asks for the full list. Returns the
    names added and how many of those were restored."""
    content = get_notebook_document_content(conn, notebook_uid)
    if content is None:
        return {"added": [], "restored": 0}
    attached = {
        row["term_uid"]
        for row in conn.execute("SELECT term_uid FROM notebook_glossary_terms WHERE notebook_uid = ?", (notebook_uid,))
    }
    excluded = {
        row["term_uid"]
        for row in conn.execute("SELECT term_uid FROM notebook_glossary_excluded_terms WHERE notebook_uid = ?", (notebook_uid,))
    }
    names = {row["uid"]: row["term"] for row in conn.execute("SELECT uid, term FROM glossary_terms")}
    now = datetime.now(timezone.utc).isoformat()
    row = conn.execute("SELECT MAX(position) AS mx FROM notebook_glossary_terms WHERE notebook_uid = ?", (notebook_uid,)).fetchone()
    position = (row["mx"] if row and row["mx"] is not None else -1) + 1
    added, restored = [], 0
    for term_uid in _detect_glossary_term_uids(conn, content):
        if term_uid in attached:
            continue
        conn.execute(
            "INSERT INTO notebook_glossary_terms (notebook_uid, term_uid, position, created_at, auto) VALUES (?, ?, ?, ?, 1)",
            (notebook_uid, term_uid, position, now),
        )
        conn.execute("DELETE FROM notebook_glossary_excluded_terms WHERE notebook_uid = ? AND term_uid = ?", (notebook_uid, term_uid))
        position += 1
        restored += term_uid in excluded
        added.append(names.get(term_uid, ""))
    conn.commit()
    return {"added": added, "restored": restored}


def _rebuild_notebook_glossary_terms(conn: sqlite3.Connection, notebook_uid: str, content: dict[str, Any]) -> None:
    """Auto-attach/auto-remove pass run on every content save (roadmap item
    H, session 7) -- mirrors `_rebuild_notebook_links`'s own "recomputed on
    every save" shape, but layered onto `notebook_glossary_terms` itself
    rather than a brand-new table, since a manually-attached row (the
    existing attach modal, item F's "existing surface, not a new one"
    rule) has to live in the same join table. The `auto` column is what
    makes that safe: this function only ever inserts or deletes rows where
    auto=1, never touching a manually-attached (auto=0) row, and
    `notebook_glossary_excluded_terms` (written only by
    `set_notebook_glossary_terms`, the attach modal's own save path) is
    checked here so a term the user explicitly removed to override a
    false-positive match doesn't get silently re-attached by the very next
    save."""
    detected = set(_detect_glossary_term_uids(conn, content))
    existing = {
        row["term_uid"]: row["auto"]
        for row in conn.execute(
            "SELECT term_uid, auto FROM notebook_glossary_terms WHERE notebook_uid = ?", (notebook_uid,)
        ).fetchall()
    }
    excluded = {
        row["term_uid"]
        for row in conn.execute(
            "SELECT term_uid FROM notebook_glossary_excluded_terms WHERE notebook_uid = ?", (notebook_uid,)
        ).fetchall()
    }
    now = datetime.now(timezone.utc).isoformat()
    for term_uid, auto in existing.items():
        if auto and term_uid not in detected:
            conn.execute(
                "DELETE FROM notebook_glossary_terms WHERE notebook_uid = ? AND term_uid = ?",
                (notebook_uid, term_uid),
            )
    position_row = conn.execute(
        "SELECT MAX(position) AS mx FROM notebook_glossary_terms WHERE notebook_uid = ?", (notebook_uid,)
    ).fetchone()
    next_position = (position_row["mx"] if position_row and position_row["mx"] is not None else -1) + 1
    for term_uid in sorted(detected):
        if term_uid in existing or term_uid in excluded:
            continue
        conn.execute(
            "INSERT INTO notebook_glossary_terms (notebook_uid, term_uid, position, created_at, auto) "
            "VALUES (?, ?, ?, ?, 1)",
            (notebook_uid, term_uid, next_position, now),
        )
        next_position += 1
    conn.commit()


GLOSSARY_REFERENCE_TYPES = ("notebook", "citation")


def list_glossary_term_references(conn: sqlite3.Connection, term_uid: str) -> list[dict[str, Any]]:
    """This term's reference list, in its own order. Each row carries
    `ref_type`/`ref_uid` plus a resolved `name` (the referenced document's
    title or the referenced citation's formatted display string) so a
    caller never has to join back out to notebook_documents/citations
    itself -- a reference to a since-deleted document/citation is silently
    dropped from the result (nothing to resolve a name from, and nothing
    useful to link to), rather than rendering a broken entry."""
    rows = conn.execute(
        "SELECT ref_type, ref_uid, position, created_at, page_start, page_end FROM glossary_term_references "
        "WHERE term_uid = ? ORDER BY position ASC, created_at ASC",
        (term_uid,),
    ).fetchall()
    out = []
    for r in rows:
        row = dict(r)
        if row["ref_type"] == "notebook":
            doc = get_notebook_document(conn, row["ref_uid"])
            if doc is None:
                continue
            row["name"] = doc["title"]
        elif row["ref_type"] == "citation":
            c = get_citation(conn, row["ref_uid"])
            if c is None:
                continue
            row["name"] = format_citation_display(c)
            row["pages"] = format_page_range(row["page_start"], row["page_end"])
            row["is_web"] = (c.get("type") or "") == "webpage"
        else:
            continue
        out.append(row)
    return out


def format_page_range(start: str, end: str) -> str:
    """"pp. 12-20", "p. 12" or "" -- the entry reference's page span as shown."""
    start, end = (start or "").strip(), (end or "").strip()
    if start.lower().startswith(("http://", "https://")):
        return start  # a web page reference keeps its address where a page number would go
    if start and end and start != end:
        return f"pp. {start}\u2013{end}"
    return f"p. {start or end}" if start or end else ""


def set_glossary_term_references(conn: sqlite3.Connection, term_uid: str, refs: list[tuple[str, ...]]) -> None:
    """Replaces a term's whole reference list -- same "delete, then
    re-insert in the given order" convention as set_notebook_citations.
    `refs` is a list of (ref_type, ref_uid) pairs, already deduplicated by
    the caller's own key choice (a (type, uid) pair, not just uid -- a
    notebook uid and a citation uid are different uuid4 spaces, so
    deduping on uid alone could never actually collide, but keeping the
    pair as the identity is still the honest key for what PRIMARY KEY
    (term_uid, ref_type, ref_uid) actually enforces)."""
    now = datetime.now(timezone.utc).isoformat()
    conn.execute("DELETE FROM glossary_term_references WHERE term_uid = ?", (term_uid,))
    seen = set()
    for position, (ref_type, ref_uid, *pages) in enumerate(refs):
        if ref_type not in GLOSSARY_REFERENCE_TYPES or (ref_type, ref_uid) in seen:
            continue
        seen.add((ref_type, ref_uid))
        start, end = (pages + ["", ""])[:2]
        conn.execute(
            "INSERT INTO glossary_term_references (term_uid, ref_type, ref_uid, position, created_at, page_start, page_end) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (term_uid, ref_type, ref_uid, position, now, (start or "").strip(), (end or "").strip()),
        )
    conn.commit()


def attach_glossary_term_reference(conn: sqlite3.Connection, term_uid: str, ref_type: str, ref_uid: str, position: float = 0, created_at: str | None = None, page_start: str = "", page_end: str = "") -> None:
    """Idempotent single-row attach -- used by export.py's backup restore,
    same shape as attach_notebook_citation/attach_notebook_glossary_term."""
    conn.execute(
        "INSERT OR REPLACE INTO glossary_term_references (term_uid, ref_type, ref_uid, position, created_at, page_start, page_end) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (term_uid, ref_type, ref_uid, position, created_at or datetime.now(timezone.utc).isoformat(), page_start or "", page_end or ""),
    )
    conn.commit()


# ---- What the rest of Curo asks of the entries (MG-2: never their tables) ----

def all_sections(conn: sqlite3.Connection) -> dict[str, list[dict[str, str]]]:
    """Every entry's sections in order, by entry uid: {uid: [{title, text}]}."""
    out: dict[str, list[dict[str, str]]] = {}
    for r in conn.execute("SELECT term_uid, title, body FROM glossary_term_sections ORDER BY position"):
        out.setdefault(r["term_uid"], []).append({"title": r["title"], "text": r["body"]})
    return out


def notes_citing_source(conn: sqlite3.Connection, citation_uid: str) -> list[str]:
    """The uids of the notes that cite a library source."""
    return [r[0] for r in conn.execute("SELECT notebook_uid FROM notebook_citations WHERE citation_uid = ?", (citation_uid,))]


def source_usage(conn: sqlite3.Connection, citation_uid: str) -> tuple[int, int]:
    """How many notes cite a library source, and how many entries name it among their references."""
    notes = conn.execute("SELECT count(*) FROM notebook_citations WHERE citation_uid = ?", (citation_uid,)).fetchone()[0]
    entries = conn.execute("SELECT count(*) FROM glossary_term_references WHERE ref_type = 'citation' AND ref_uid = ?", (citation_uid,)).fetchone()[0]
    return notes, entries


def entry_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM glossary_terms").fetchone()[0]


def entry_names(conn: sqlite3.Connection, uids: list[str] | None = None) -> dict[str, str]:
    """{uid: name} of every entry, or of those asked."""
    if uids is None:
        return {r[0]: r[1] for r in conn.execute("SELECT uid, term FROM glossary_terms")}
    if not uids:
        return {}
    return {r[0]: r[1] for r in conn.execute("SELECT uid, term FROM glossary_terms WHERE uid IN (SELECT value FROM json_each(?))", (json.dumps(uids),))}


def renamed_entry_names(conn: sqlite3.Connection, refs: list[tuple[str, str]]) -> set[tuple[str, str]]:
    """Of (entry uid, name written) pairs, those whose entry is called something else now."""
    names = entry_names(conn, sorted({uid for uid, _ in refs}))
    return {(uid, name) for uid, name in refs if uid in names and names[uid] != name}


def mentions(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Every (entry uid, note uid) pair: which notes each entry is attached to."""
    return [(r[0], r[1]) for r in conn.execute("SELECT term_uid, notebook_uid FROM notebook_glossary_terms")]


# ---- Backup rows (data_exchange) ----

def notebook_citation_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Flat join rows (notebook_uid, citation_uid, position, created_at) --
    same "separate flat export key, not nested under one owning parent"
    treatment as object_labels above, since a citation can be attached to
    many documents (not a one-document-owns-it relationship like
    properties/tags)."""
    rows = conn.execute(
        "SELECT notebook_uid, citation_uid, edition_uid, position, created_at FROM notebook_citations"
    ).fetchall()
    return [dict(r) for r in rows]


def notebook_glossary_term_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Flat join rows, same "separate flat export key" treatment as
        _export_notebook_citations above. `auto` (roadmap item H,
        session 7) round-trips too, so a restored document doesn't lose the
        manual-vs-auto-detected distinction on its attached terms.
    """
    rows = conn.execute(
        "SELECT notebook_uid, term_uid, position, created_at, auto FROM notebook_glossary_terms"
    ).fetchall()
    return [dict(r) for r in rows]


def notebook_glossary_excluded_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Flat rows for the auto-detect override table (roadmap item H,
    session 7) -- same "separate flat export key" treatment as the other
    glossary join tables. Without this, a restore would lose every
    "manually removed this false-positive match" override, and the next
    content save's auto-detect pass would silently re-attach it."""
    rows = conn.execute(
        "SELECT notebook_uid, term_uid, created_at FROM notebook_glossary_excluded_terms"
    ).fetchall()
    return [dict(r) for r in rows]


def glossary_reference_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Flat join rows (term_uid, ref_type, ref_uid, position, created_at) --
        same "separate flat export key" treatment as the two functions above. Raw table rows, not
        db.list_glossary_term_references' resolved-name shape -- a backup
        should round-trip the actual stored reference, not a name that was
        only ever a read-time convenience.
    """
    rows = conn.execute(
        "SELECT term_uid, ref_type, ref_uid, position, created_at, page_start, page_end FROM glossary_term_references"
    ).fetchall()
    return [dict(r) for r in rows]


def glossary_section_ref_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute("SELECT term_uid, section_key, citation_uid, page_start, page_end FROM glossary_section_refs")]


def glossary_section_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute("SELECT uid, term_uid, title, body, position FROM glossary_term_sections")]
