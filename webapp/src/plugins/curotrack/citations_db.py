"""Curotrack's library entries (citations): their kinds, authors, details, the citation style, deletion and year sorting.

Part of the db package; src/db/__init__.py re-exports every name. These were in db/notebook.py; they are Curotrack's
(table_owners, MG-3), so the Notebook reads them only through these functions.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from . import media
from ...db.core import get_app_meta, set_app_meta
from ...db.core import row_dict


# Close to CSL-JSON's own type vocabulary (the architecture doc's "worth
# designing columns close to CSL-JSON from the start" note) without
# adopting its full type list -- same "small, app-defined, not a DB enum
# or freeform text" treatment as `note_type`.
CITATION_TYPES = [
    ("book", "Book"),
    ("manga", "Manga"),
    ("comic", "Comic"),
    ("article-journal", "Journal article"),
    ("chapter", "Book chapter"),
    ("webpage", "Web page"),
    ("thesis", "Thesis"),
    ("report", "Report"),
    ("conference-paper", "Conference paper"),
    ("film", "Film"),
    ("tv", "TV series"),
    ("anime", "Anime"),
    ("game", "Game"),
    ("other", "Other"),
]


def _attach_citation_authors(row: dict[str, Any]) -> dict[str, Any]:
    """Parses `authors_json` into the list of {family, given} dicts every
    caller actually wants -- same "store JSON text, hand back a real list"
    contract the other JSON columns use."""
    try:
        row["authors"] = json.loads(row.pop("authors_json") or "[]")
    except (json.JSONDecodeError, TypeError):
        row["authors"] = []
    try:
        row["keywords"] = [str(k) for k in json.loads(row.pop("keywords_json", "[]") or "[]")]
    except (json.JSONDecodeError, TypeError):
        row["keywords"] = []
    try:
        row["genres"] = [str(k) for k in json.loads(row.pop("genres_json", "[]") or "[]")]
    except (json.JSONDecodeError, TypeError):
        row["genres"] = []
    return row


def format_citation_authors(authors: list[dict[str, Any]]) -> str:
    """"Family, G." per author, comma-joined -- the one place this
    rendering lives so the library table, the bibliography sidebar, and
    the bottom-of-document bibliography all show identical text for the
    same citation."""
    parts = []
    for a in authors:
        family = (a.get("family") or "").strip()
        given = (a.get("given") or "").strip()
        if family and given:
            parts.append(f"{family}, {given[0]}.")
        else:
            parts.append(family or given)
    return ", ".join(p for p in parts if p)


def format_citation_display(c: dict[str, Any]) -> str:
    """A single-line "Family, G. (Year). Title. Container." rendering,
    shared by the library table, the attach-picker's option labels, and
    the sidebar/bottom bibliography lists -- one formatting rule, not a
    copy living in each template. Missing pieces are simply omitted
    rather than left as empty punctuation (a citation mid-entry, with no
    year or container yet, still reads cleanly)."""
    bits = []
    authors = format_citation_authors(c.get("authors") or [])
    if authors:
        bits.append(authors)
    if c.get("year"):
        bits.append(f"({c['year']})")
    title = (c.get("title") or "").strip() or "Untitled"
    bits.append(f"{title}." if not title.endswith(".") else title)
    if c.get("container_title"):
        bits.append(f"{c['container_title']}.")
    return " ".join(bits)


def list_citations(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM citations ORDER BY title COLLATE NOCASE ASC").fetchall()
    return [_attach_citation_authors(row_dict(r)) for r in rows]


def find_citations_by_title(conn: sqlite3.Connection, q: str) -> list[dict[str, Any]]:
    """The entries whose title holds `q` (any case), A to Z, with only what a search row shows: uid, type, title, year. Reads no
    authors or details, so the search page stays fast on a library of thousands (QA-2)."""
    needle = (q or "").casefold()
    rows = conn.execute("SELECT uid, type, title, year FROM citations ORDER BY title COLLATE NOCASE ASC").fetchall()
    return [row_dict(r) for r in rows if needle in (r["title"] or "").casefold()]


def set_citation_genres(conn: sqlite3.Connection, uid: str, genres: list[str]) -> None:
    """An entry's broad genres (plack_genres), as checked by the caller."""
    conn.execute("UPDATE citations SET genres_json = ?, updated_at = ? WHERE uid = ?",
                 (json.dumps(list(genres), ensure_ascii=False), datetime.now(timezone.utc).isoformat(), uid))
    conn.commit()


def get_citation_raw(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    """The book exactly as stored, without the details read up from its editions."""
    row = conn.execute("SELECT * FROM citations WHERE uid = ?", (uid,)).fetchone()
    return _attach_citation_authors(row_dict(row)) if row else None


def get_citation(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    """The book with the details its editions hold (DOI, link, publisher, place, edition, ISBN) read from the first edition that has one."""
    row = conn.execute("SELECT * FROM citations WHERE uid = ?", (uid,)).fetchone()
    if not row:
        return None
    c = _attach_citation_authors(row_dict(row))
    editions = conn.execute("SELECT * FROM citation_editions WHERE citation_uid = ? ORDER BY year, created_at", (uid,)).fetchall()
    for field in ("doi", "url", "publisher", "place", "edition", "isbn"):
        c[field] = next((e[field] for e in editions if e[field]), "") or c[field]
    c["year"] = c["year"] or next((e["year"] for e in editions if e["year"]), "")
    c["edition_count"] = len(editions)  # Curotrack's entry page says how many editions there are, with no second query
    return c


CITATION_EXTRA_FIELDS = ("subtitle", "edition", "series", "volume", "issue", "pages", "publisher", "place", "isbn", "issn",
                         "accessed", "institution", "degree", "editors", "note", "space")
_CITATION_BASE_FIELDS = ("type", "title", "authors_json", "year", "container_title", "doi", "url")
CITATION_STATUSES = media.status_options("read")
_TRACKING_COUNTS = ("progress", "progress_total", "season", "repeats")
_TRACKING_TEXT = ("started_on", "finished_on", "summary")


def upsert_citation(conn: sqlite3.Connection, row: dict[str, Any]) -> str:
    """Creates or updates a citation. `authors` (a list of {family, given}) is stored as `authors_json`.

    A field missing from `row` keeps its stored value on update."""
    now = datetime.now(timezone.utc).isoformat()
    uid = row.get("uid") or str(uuid.uuid4())
    existing = conn.execute("SELECT * FROM citations WHERE uid = ?", (uid,)).fetchone()
    values = {
        "type": row.get("type") or "book", "title": row.get("title") or "",
        "authors_json": json.dumps(row.get("authors") or []), "year": row.get("year") or "",
        "container_title": row.get("container_title") or "",
    }
    for name in ("doi", "url"):
        values[name] = ((row[name] if name in row else (existing[name] if existing else "")) or "").strip()
    keywords = row["keywords"] if "keywords" in row else (json.loads(existing["keywords_json"]) if existing else [])
    values["keywords_json"] = json.dumps([k.strip() for k in keywords if k.strip()])
    status = row["status"] if "status" in row else (existing["status"] if existing else "")
    values["status"] = media.normal_status(status)
    for name in _TRACKING_COUNTS:
        values[name] = media.parse_count(row[name] if name in row else (existing[name] if existing else 0))
    for name in _TRACKING_TEXT:
        values[name] = ((row[name] if name in row else (existing[name] if existing else "")) or "").strip()
    score = row["score"] if "score" in row else (existing["score"] if existing else None)
    values["score"] = float(score) if isinstance(score, (int, float)) and 0 < score <= 100 else None
    for name in CITATION_EXTRA_FIELDS:
        values[name] = row[name] if name in row else (existing[name] if existing else "")
        values[name] = (values[name] or "").strip()
    if existing:
        sets = ", ".join(f"{k} = ?" for k in values) + ", updated_at = ?"
        conn.execute(f"UPDATE citations SET {sets} WHERE uid = ?", [*values.values(), now, uid])
    else:
        cols = ["uid", *values, "created_at", "updated_at"]
        conn.execute(
            f"INSERT INTO citations ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})",
            [uid, *values.values(), row.get("created_at") or now, now],
        )
    conn.commit()
    return uid


def get_citation_format(conn: sqlite3.Connection) -> str:
    from .citation_formats import DEFAULT_STYLE, STYLES

    value = get_app_meta(conn, "notebook_citation_format")
    return value if value in STYLES else DEFAULT_STYLE


def set_citation_format(conn: sqlite3.Connection, style: str) -> None:
    from .citation_formats import STYLES

    if style in STYLES:
        set_app_meta(conn, "notebook_citation_format", style)


def delete_citation(conn: sqlite3.Connection, uid: str) -> None:
    from .citation_library import delete_citation_editions
    from .media_db import delete_citation_media

    from ..curodemic import sources

    delete_citation_editions(conn, uid)
    delete_citation_media(conn, uid)
    conn.execute("DELETE FROM citations WHERE uid = ?", (uid,))
    conn.commit()
    sources.unlink_plack(conn, uid)  # a Curotrack entry goes; the sources notes cite stay in Sources (5.9.0)


def citation_author_key(author: dict[str, Any]) -> str:
    """"Family, Given" in full (not `format_citation_authors`' abbreviated
    "Family, G." display form) -- the value used both as a filter-dropdown
    option and as the thing a selected filter is matched against, so a
    picked option always matches exactly the citations it came from."""
    family = (author.get("family") or "").strip()
    given = (author.get("given") or "").strip()
    if family and given:
        return f"{family}, {given}"
    return family or given


def parse_citation_year(year: str) -> int | None:
    """None for blank/non-numeric years (free text -- nothing enforces a
        4-digit year) -- the one place both the Year-range filter and anything
        else that needs a real int out of this column should parse it, rather
        than each caller re-deriving its own check. 1850"), which the `except` below
        turns into the same None every other non-numeric year already got.
    """
    year = (year or "").strip()
    if not year:
        return None
    try:
        return int(year)
    except ValueError:
        return None


def citation_year_sort_key(year: str) -> tuple[int, Any]:
    """Numeric years (negative/BCE included) sort newest-first; blank/
    non-numeric years sort after all of them, alphabetically among
    themselves rather than erroring or crashing a plain string/int
    comparison. Negating a parsed int naturally orders -100 (100 BCE, more
    recent) before -500 (500 BCE) the same way it orders 2020 before
    1924 -- no separate BCE-aware branch needed."""
    parsed = parse_citation_year(year)
    if parsed is not None:
        return (0, -parsed)
    return (1, (year or "").strip().casefold())


def series_options(conn: sqlite3.Connection) -> list[str]:
    """Every series a work belongs to, for the Series dropdown."""
    return [r[0] for r in conn.execute("SELECT DISTINCT series FROM citations WHERE series != '' ORDER BY series COLLATE NOCASE")]
