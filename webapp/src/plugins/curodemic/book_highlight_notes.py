"""A note per book made from its highlights: Curodemic's "send to note".

While Curodemic's citation system is on, the first highlight in a book makes the note "Highlights: <title>" (unless the book is
opted out); every later highlight is added at its end as a quote with the book's citation. The note is the reader's own: it is
never rewritten, and deleting text in it leaves the highlight in the book. Only `remove_quote` takes a highlight's quote out.

While it is off, a reader still highlights (book_annotations.py) but nothing goes into a note (István 2026-12-25: highlighting in the
readers stays possible, sending to a note only with Curodemic on). A highlight made then can be sent later, one by one (`send`),
from the reader or from Curodemic's Highlights page.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from ... import api_write, db, modules
from . import book_annotations, citation_handles, sources
from ...log import get_logger

logger = get_logger(__name__)

SOURCE = "highlights"


def _handle(conn: sqlite3.Connection, citation_uid: str) -> str:
    return citation_handles.handle_for(conn, citation_uid) or citation_handles.ensure(conn, citation_uid)


def note_uid(conn: sqlite3.Connection, citation_uid: str) -> str:
    """The book's highlight note, or "" when it has none or it was deleted."""
    row = conn.execute("SELECT notebook_uid FROM book_highlight_notes WHERE citation_uid = ?", (citation_uid,)).fetchone()
    if row and db.get_notebook_document(conn, row[0]) is not None:
        return row[0]
    return ""


def curodemic_on() -> bool:
    """Whether Curodemic's citation system (sources, citations and highlights) is on, the only time a highlight goes into a note."""
    return modules.is_enabled("citations")


def enabled(conn: sqlite3.Connection, citation_uid: str) -> bool:
    return conn.execute("SELECT 1 FROM book_highlight_optout WHERE citation_uid = ?", (citation_uid,)).fetchone() is None


def set_enabled(conn: sqlite3.Connection, citation_uid: str, on: bool) -> None:
    if on:
        conn.execute("DELETE FROM book_highlight_optout WHERE citation_uid = ?", (citation_uid,))
    else:
        conn.execute("INSERT OR IGNORE INTO book_highlight_optout (citation_uid) VALUES (?)", (citation_uid,))
    conn.commit()


def _markdown(conn: sqlite3.Connection, citation_uid: str, quote: str, note: str) -> str:
    text = " ".join(quote.split())
    body = f"> {text}[^1]\n\n[^1]: [@{_handle(conn, citation_uid)}]"
    return body + (f"\n\n{note.strip()}" if note.strip() else "")


def _ensure_note(conn: sqlite3.Connection, citation_uid: str) -> str:
    uid = note_uid(conn, citation_uid)
    if uid:
        return uid
    c = db.get_citation_raw(conn, citation_uid)
    made = api_write.create_note(conn, title=f"Highlights: {(c or {}).get('title') or 'Untitled'}", source=SOURCE)
    conn.execute("INSERT OR REPLACE INTO book_highlight_notes (citation_uid, notebook_uid) VALUES (?, ?)", (citation_uid, made["uid"]))
    conn.commit()
    return made["uid"]


def _body(conn: sqlite3.Connection, uid: str) -> str:
    from ..curonotes.edits import _body_end

    text = api_write.note_markdown(conn, db.get_notebook_document_content(conn, uid) or {})
    return text[:_body_end(text)].rstrip()


_MARKER = re.compile(r"\\\[\\\^[^\]\s]+\\\]")  # an escaped endnote marker in a re.escape()d text


def _pattern(added: str) -> re.Pattern:
    """The added Markdown as a pattern in which any endnote number matches: other edits renumber endnotes."""
    return re.compile(_MARKER.sub(lambda _m: r"\[\^[^\]\s]+\]", re.escape(added)))


def add_highlight(conn: sqlite3.Connection, citation_uid: str, annotation_uid: str, quote: str, note: str = "") -> str:
    """A new highlight, at the end of the book's note while Curodemic is on and the book is not opted out; returns the note's uid, or ""
    when it did not go in. While Curodemic is on, the book becomes a source first if it is none yet (István 2026-12-26: a highlight
    makes its source and shows attached to it), whether or not its highlights go into a note."""
    if not annotation_uid or not curodemic_on():
        return ""
    source_for(conn, citation_uid)
    if not enabled(conn, citation_uid):
        return ""
    return _append(conn, citation_uid, annotation_uid, quote, note)


def source_for(conn: sqlite3.Connection, citation_uid: str, write: bool = True) -> str:
    """The ref of the book's source, made from its Curotrack entry when it has none; "" when the book is not in Curotrack."""
    try:
        return sources.from_plack(conn, citation_uid, write=write) or ""
    except (sqlite3.Error, sources.SourceError, OSError):  # a highlight is never lost to its source: the page makes it later
        logger.exception("Could not make the source of a highlighted book")
        return ""


def ensure_sources(conn: sqlite3.Connection) -> int:
    """Makes a source for every highlighted book that has none (highlighted while Curodemic was off, or brought in by an import);
    returns how many were made. sources.bib is written once at the end."""
    have = sources.linked(conn)
    made = 0
    for book in book_annotations.books_with_highlights(conn):
        if book["uid"] not in have and source_for(conn, book["uid"], write=False):
            made += 1
    if made:
        sources.write_file(conn)
    return made


def send(conn: sqlite3.Connection, annotation_uid: str) -> str:
    """Sends one highlight to its book's note now (asked for, so it goes in even when the book is opted out of the automatic ones).
    Returns the note's uid; one already there is not added twice. Raises LookupError for a highlight that does not exist and
    PermissionError while Curodemic is off."""
    if not curodemic_on():
        raise PermissionError("Curodemic is off")
    h = book_annotations.get(conn, annotation_uid)
    if h is None:
        raise LookupError(annotation_uid)
    return _append(conn, h["citation_uid"], annotation_uid, h["quote"], h["note"])


def _in_note(conn: sqlite3.Connection, annotation_uid: str) -> str:
    """The note this highlight was added to, if that note still exists."""
    row = conn.execute("SELECT notebook_uid FROM book_highlight_blocks WHERE annotation_uid = ?", (annotation_uid,)).fetchone()
    return row[0] if row and db.get_notebook_document(conn, row[0]) is not None else ""


def _append(conn: sqlite3.Connection, citation_uid: str, annotation_uid: str, quote: str, note: str) -> str:
    """Adds the highlight at the end of the book's note (made first if needed) and remembers the Markdown it added. A highlight
    already in the note (a phone sending the same one again) is left as it is."""
    there = _in_note(conn, annotation_uid)
    if there:
        return there
    uid = _ensure_note(conn, citation_uid)
    doc = db.get_notebook_document(conn, uid)
    before = _body(conn, uid)
    api_write.edit_note(conn, uid, doc.get("updated_at") or "", [{"op": "append", "markdown": _markdown(conn, citation_uid, quote, note)}], source=SOURCE,
                        summary="Highlight added")
    after = _body(conn, uid)
    added = after[len(before):].strip("\n") if after.startswith(before) else ""
    conn.execute("INSERT OR REPLACE INTO book_highlight_blocks (annotation_uid, notebook_uid, block_ids) VALUES (?, ?, ?)",
                 (annotation_uid, uid, json.dumps({"markdown": added})))
    conn.commit()
    return uid


def remove_quote(conn: sqlite3.Connection, annotation_uid: str) -> bool:
    """Takes the highlight's quote out of the note, if it is still there as it was added. The highlight itself stays."""
    row = conn.execute("SELECT notebook_uid, block_ids FROM book_highlight_blocks WHERE annotation_uid = ?", (annotation_uid,)).fetchone()
    if not row:
        return False
    conn.execute("DELETE FROM book_highlight_blocks WHERE annotation_uid = ?", (annotation_uid,))
    conn.commit()
    try:
        added = json.loads(row[1]).get("markdown", "")
    except (ValueError, AttributeError):  # a highlight remembered by block ids, before notes were Markdown
        added = ""
    doc = db.get_notebook_document(conn, row[0])
    if not added or doc is None:
        return False
    found = _pattern(added).search(_body(conn, row[0]))
    if not found:
        return False
    try:
        api_write.edit_note(conn, row[0], doc.get("updated_at") or "", [{"op": "delete", "find": found.group(0)}], source=SOURCE,
                            summary="Highlight removed with its quote")
    except api_write.EditError:
        return False
    return True


def sent(conn: sqlite3.Connection, uids: list[str]) -> set[str]:
    """Which of these highlights are in their book's highlights note."""
    if not uids:
        return set()
    rows = conn.execute("SELECT annotation_uid FROM book_highlight_blocks WHERE annotation_uid IN (SELECT value FROM json_each(?))", (json.dumps(uids),))
    return {r[0] for r in rows}


def marked(conn: sqlite3.Connection, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The highlights, each with `in_note`: whether it is in its book's highlights note (the reader and the Highlights page show it)."""
    there = sent(conn, [h["uid"] for h in items])
    for h in items:
        h["in_note"] = h["uid"] in there
    return items


def info(conn: sqlite3.Connection, citation_uid: str) -> dict[str, Any]:
    """The book's highlights note for the reader: its uid ("" before the first one), whether highlights go into it, and whether
    Curodemic is on at all (off: the reader shows no note, no switch and no "send to note")."""
    uid = note_uid(conn, citation_uid)
    return {"note_uid": uid, "enabled": enabled(conn, citation_uid), "curodemic": curodemic_on()}
