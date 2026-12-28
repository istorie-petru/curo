"""Highlights and notes kept on the text of a book in the reader, by section. They are Curodemic's (István 2026-12-25: Curodemic owns
highlights, citing and sources).

A reader (Curoread on the web, the phone apps through /api/v1) always highlights, whether Curodemic is on or not: a highlight is the
reader's own mark on the page. What makes one study material (the book's highlights note, "send to note", citing, the Highlights
page) is shown only while Curodemic's citation system is on (book_highlight_notes.py, routers/notebook_highlights.py). Plugins decide
what is visible: highlights made while it is off are all there when it comes back.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from ..curotrack import interface as curotrack_interface

MAX_QUOTE = 2000
COLORS = ("yellow", "orange", "green", "blue", "pink")


def add(conn: sqlite3.Connection, citation_uid: str, section: int, quote: str, note: str = "", cfi: str = "", color: str = "yellow", uid: str = "") -> str | None:
    """Adds a highlight; with a `uid` made by the caller, sending the same one again changes nothing."""
    quote = " ".join((quote or "").split())[:MAX_QUOTE]
    if not quote:
        return None
    uid = uid[:64] or str(uuid.uuid4())
    conn.execute("INSERT OR IGNORE INTO book_annotations (uid, citation_uid, section, quote, note, cfi, color, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (uid, citation_uid, section, quote, (note or "").strip()[:2000], (cfi or "")[:2000], color if color in COLORS else "yellow",
                  datetime.now(timezone.utc).isoformat()))
    conn.commit()
    return uid


def listing(conn: sqlite3.Connection, citation_uid: str, section: int | None = None) -> list[dict[str, Any]]:
    sql, args = "SELECT * FROM book_annotations WHERE citation_uid = ?", [citation_uid]
    if section is not None:
        sql, args = sql + " AND section = ?", [*args, section]
    return [dict(r) for r in conn.execute(sql + " ORDER BY section, created_at", args)]


def get(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM book_annotations WHERE uid = ?", (uid,)).fetchone()
    return dict(row) if row else None


def remove(conn: sqlite3.Connection, citation_uid: str, uid: str) -> None:
    conn.execute("DELETE FROM book_annotations WHERE uid = ? AND citation_uid = ?", (uid, citation_uid))
    conn.commit()


def count(conn: sqlite3.Connection, citation_uid: str) -> int:
    return conn.execute("SELECT count(*) FROM book_annotations WHERE citation_uid = ?", (citation_uid,)).fetchone()[0]


def update(conn: sqlite3.Connection, citation_uid: str, uid: str, note: str | None = None, color: str | None = None) -> None:
    """Changes the note or the colour of a highlight; what is not given stays."""
    if note is not None:
        conn.execute("UPDATE book_annotations SET note = ? WHERE uid = ? AND citation_uid = ?", (note.strip()[:2000], uid, citation_uid))
    if color in COLORS:
        conn.execute("UPDATE book_annotations SET color = ? WHERE uid = ? AND citation_uid = ?", (color, uid, citation_uid))
    conn.commit()


def exists(conn: sqlite3.Connection, citation_uid: str, uid: str) -> bool:
    """True when this book has this highlight."""
    return conn.execute("SELECT 1 FROM book_annotations WHERE uid = ? AND citation_uid = ?", (uid, citation_uid)).fetchone() is not None


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    """How many highlights each book has, by the book's uid."""
    return {r[0]: r[1] for r in conn.execute("SELECT citation_uid, count(*) FROM book_annotations GROUP BY citation_uid")}


def books_with_highlights(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The books that have highlights, with how many, for the picker's book filter."""
    titles = curotrack_interface.titles(conn, counts(conn))  # the titles are Curotrack's (MG-3)
    rows = [{"uid": uid, "title": titles[uid], "n": n} for uid, n in counts(conn).items() if uid in titles]
    return sorted(rows, key=lambda r: (_nocase(r["title"]), r["uid"]))


def search(conn: sqlite3.Connection, q: str = "", books: list[str] | None = None, colors: list[str] | None = None, only_notes: bool = False,
           limit: int = 100) -> dict[str, Any]:
    """Highlights across the library, newest first: {"items": [...], "total": n}. `q` matches the quote, the note and the book's title."""
    titles = curotrack_interface.titles(conn)  # a highlight shows only while its book is in Curotrack, as the join it replaces
    where, args = ["a.citation_uid IN (SELECT value FROM json_each(?))"], [json.dumps(sorted(titles))]
    for word in (q or "").split():
        named = sorted(uid for uid, title in titles.items() if _nocase(word) in _nocase(title))  # LIKE folds ASCII letters only
        where.append("(a.quote LIKE ? OR a.note LIKE ? OR a.citation_uid IN (SELECT value FROM json_each(?)))")
        args += [f"%{word}%", f"%{word}%", json.dumps(named)]
    if books:
        where.append(f"a.citation_uid IN ({', '.join('?' for _ in books)})")
        args += list(books)
    if colors:
        where.append(f"a.color IN ({', '.join('?' for _ in colors)})")
        args += list(colors)
    if only_notes:
        where.append("a.note != ''")
    base = f"FROM book_annotations a WHERE {' AND '.join(where)}"
    total = conn.execute(f"SELECT count(*) {base}", args).fetchone()[0]
    rows = conn.execute(f"SELECT a.uid, a.citation_uid, a.quote, a.note, a.color, a.section, a.cfi, a.created_at {base} ORDER BY a.created_at DESC LIMIT ?",
                        [*args, max(1, min(limit, 500))]).fetchall()
    return {"items": [{**dict(r), "title": titles[r["citation_uid"]]} for r in rows], "total": total}


_ASCII_FOLD = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _nocase(text: str) -> str:
    """What SQLite's NOCASE and LIKE fold: ASCII letters only."""
    return (text or "").translate(_ASCII_FOLD)
