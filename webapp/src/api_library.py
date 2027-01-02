"""Library edits shared by the REST API and the MCP server: add or change an entry, its tracking and its ratings.

Feature document: docs/canon.md (20. API and MCP)

The steps follow the library window (routers/notebook.py's `_write_citation`): the same duplicate check, status dates,
rating scale and the copy into the Calibre library for books and manga. Files, covers and editions stay with the window.
Nothing here deletes an entry.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import api_service, clock, db
from .plugins.curotrack import media
from .api_write import EditError

EDITION_DETAILS = ("doi", "url", "publisher", "place", "edition", "isbn")
TEXT_FIELDS = ("title", "subtitle", "year", "container_title", "publisher", "place", "edition", "series", "volume", "issue", "pages",
               "doi", "isbn", "issn", "url", "accessed", "institution", "degree", "editors", "note", "summary")


def entry_types(conn: sqlite3.Connection) -> dict[str, str]:
    """Every type an entry can have, key to name: the built-in kinds, the reading types and the user's own kinds."""
    from .plugins.curotrack import media_db

    out = {k: v.name for k, v in media.BUILTIN.items()} | dict(media._READ_TYPES)
    for uid, row in media_db.media_kinds_by_uid(conn).items():
        out[media.CUSTOM_PREFIX + uid] = row["name"]
    return out


def _authors(value: Any) -> list[dict[str, str]]:
    """Authors as [{family, given}], from that shape or from plain names ("Kant, Immanuel" or "Immanuel Kant")."""
    out = []
    for a in value or []:
        if isinstance(a, dict):
            family, given = str(a.get("family") or "").strip(), str(a.get("given") or "").strip()
        else:
            name = str(a).strip()
            if "," in name:
                family, given = (p.strip() for p in name.split(",", 1))
            else:
                parts = name.rsplit(" ", 1)
                family, given = (parts[1], parts[0]) if len(parts) == 2 else (name, "")
        if family or given:
            out.append({"family": family, "given": given})
    return out


def save_entry(conn: sqlite3.Connection, *, entry: dict[str, Any], uid: str = "", allow_duplicate: bool = False) -> dict[str, Any]:
    """Adds a library entry, or changes the one with `uid` (fields left out keep their value)."""
    existing = db.get_citation_raw(conn, uid) if uid else None
    if uid and existing is None:
        raise EditError("not_found", f"No library entry with uid {uid}")
    types = entry_types(conn)
    row: dict[str, Any] = {"uid": uid} if uid else {}
    row["type"] = str(entry.get("type") or (existing or {}).get("type") or "book")
    if row["type"] not in types:
        raise EditError("invalid", f"type must be one of {', '.join(types)}")
    for name in TEXT_FIELDS:
        if name in entry:
            row[name] = str(entry[name] if entry[name] is not None else "")
    if not uid and not (row.get("title") or "").strip():
        raise EditError("invalid", "a new entry needs a title")
    if existing:
        row.setdefault("title", existing["title"])
        row.setdefault("year", existing["year"])
        row.setdefault("container_title", existing["container_title"])
        row["authors"] = existing["authors"]
    if "authors" in entry:
        row["authors"] = _authors(entry["authors"])
    if "keywords" in entry:
        row["keywords"] = [str(k) for k in entry["keywords"] or []]
    if not allow_duplicate:
        twin = db.find_duplicate(conn, row, uid)
        if twin:
            raise EditError("invalid", f'"{twin["title"]}" (uid {twin["uid"]}) is already in the library; pass allow_duplicate to keep both')
    saved = db.upsert_citation(conn, row)
    if existing and existing.get("type") != row["type"]:
        kind_set_by_hand(conn, saved)
    _to_editions(conn, saved, {k: row[k] for k in EDITION_DETAILS if k in entry and k in row})
    media_books_push(conn, saved)
    return {"uid": saved, "entry": api_service.get_citation(conn, saved)}


# The entries whose type a person changed (in the app, the API or the AI connector): a rule that sorts entries by their pages
# (articles.py) never lists them again (Curo 7, István 2027-01-02: "the distinction is firstly done manually").
KIND_BY_HAND = "entry_kind_by_hand"


def kinds_set_by_hand(conn: sqlite3.Connection) -> set[str]:
    try:
        got = json.loads(db.get_app_meta(conn, KIND_BY_HAND) or "[]")
    except ValueError:
        return set()
    return {str(u) for u in got} if isinstance(got, list) else set()


def kind_set_by_hand(conn: sqlite3.Connection, uid: str, by_hand: bool = True) -> None:
    held = kinds_set_by_hand(conn)
    now = held | {uid} if by_hand else held - {uid}
    if now != held:
        db.set_app_meta(conn, KIND_BY_HAND, json.dumps(sorted(now)))


def _to_editions(conn: sqlite3.Connection, uid: str, changed: dict[str, str]) -> None:
    """A detail an edition holds is the one shown for the entry (db.get_citation), so a change to it goes there too."""
    for name, value in changed.items():
        held = next((e for e in db.list_editions(conn, uid) if e[name]), None)
        if held:
            db.save_edition(conn, uid, {**held, name: value}, uid=held["uid"])


def set_tracking(conn: sqlite3.Connection, *, uid: str, status: str | None = None, progress: int | None = None,
                 progress_total: int | None = None, season: int | None = None, started_on: str | None = None,
                 finished_on: str | None = None, rating: float | str | None = None, criteria: dict[str, Any] | None = None,
                 rating_out_of: float | None = None, fill_dates: bool = True, automatic: bool = False) -> dict[str, Any]:
    """Status, progress, dates and ratings of one entry. Ratings are in the user's own scale; a criterion goes by name, and one
    not in Settings yet is added for the entry's type (or the type joins it), as the AI connector imports scores (2026-12-30).
    `fill_dates` False keeps a status picked without dates undated: an import must not invent history (the web's buttons fill today).
    `rating_out_of` reads rating and criteria on that scale (10 for AniList); a value above the scale's top is refused, never cut.
    The rating is the overall (plugins/curotrack/ratings.py): given while criteria or seasons could work it out, it stays as given
    until `automatic` brings their result back."""
    from .plugins.curotrack import media_db, ratings

    existing = db.get_citation_raw(conn, uid)
    if existing is None:
        raise EditError("not_found", f"No library entry with uid {uid}")
    scale = media_db.rating_scale(conn)
    row: dict[str, Any] = {"uid": uid}
    for name, value in (("progress", progress), ("progress_total", progress_total), ("season", season),
                        ("started_on", started_on), ("finished_on", finished_on)):
        if value is not None:
            row[name] = value
    for name in ("started_on", "finished_on"):
        if name in row:
            try:
                row[name] = media.track_date(row[name])
            except ValueError as e:
                raise EditError("invalid", f"{name}: {e}") from None
    given = _score(rating, scale, rating_out_of, "rating") if rating is not None else None
    if status is not None:
        normal = media.normal_status(status)
        if status and not normal:
            raise EditError("invalid", f"status must be one of {', '.join(media.STATUS_KEYS)}")
        row["status"] = normal
        if normal != (existing.get("status") or ""):
            follows = media.on_status_change({**existing, **row}, normal, clock.today().isoformat())
            if not fill_dates:
                follows = {k: v for k, v in follows.items() if k not in ("started_on", "finished_on")}
            row = {**follows, **row}
    picked = _criteria(conn, criteria or {}, existing.get("type") or "")
    db.upsert_citation(conn, {**existing, **row})
    if "progress" in row and media.BUILTIN.get(existing.get("type") or "", media.BUILTIN["book"]).verb == "read":
        # Pages and chapters read by hand count in the reading stats as the reader's do (an import's counts are not a day's reading).
        if fill_dates:
            media_db.log_progress(conn, uid, clock.today().isoformat(), int(existing.get("progress") or 0), int(row["progress"] or 0))
    if picked:
        media_db.set_citation_ratings(conn, uid, {c: _score(v, scale, rating_out_of, "criteria") for c, v in picked.items()})
    if rating is not None:
        ratings.give(conn, uid, given)
    elif automatic:
        ratings.back_to_automatic(conn, uid)
    elif picked:
        ratings.settle(conn, uid)
    _show_with_seasons(conn, uid, status if status is not None and "status" in row else None, fill_dates)
    media_books_push(conn, uid)
    return {"uid": uid, "entry": api_service.get_citation(conn, uid)}


def _show_with_seasons(conn: sqlite3.Connection, uid: str, status: str | None, fill_dates: bool = True) -> None:
    """A show that holds seasons (seasons.py): Finished picked for the show finishes its seasons (its rating is ratings.py's)."""
    from .plugins.curotrack import seasons

    if not seasons.rows(conn, uid, "season"):
        return
    if status:
        seasons.show_status_picked(conn, uid, media.normal_status(status), fill_dates=fill_dates)


def _score(value: Any, scale: str, out_of: Any, name: str) -> float | None:
    """A rating given through the API, stored 0 to 100; above the scale's top is refused (never cut down)."""
    try:
        return media.from_scale(value, scale, out_of=out_of, strict=True)
    except ValueError as e:
        raise EditError("invalid", f"{name}: {e}") from None


def _criteria(conn: sqlite3.Connection, values: dict[str, Any], type_key: str) -> dict[str, Any]:
    """Criterion uid to value. A name Settings has no criterion for gets one that applies to this type; a criterion kept for other
    types gets this one too, so its value shows on the entry."""
    from .plugins.curotrack import media_db

    if not isinstance(values, dict):
        raise EditError("invalid", "criteria is an object of criterion name to rating")
    out: dict[str, Any] = {}
    for name, value in values.items():
        name = str(name).strip()
        if not name:
            raise EditError("invalid", "a criterion needs a name")
        rows = {c["name"].lower(): c for c in media_db.list_rating_criteria(conn)}
        row = rows.get(name.lower())
        if row is None:
            uid = media_db.save_rating_criterion(conn, name, 1, [type_key] if type_key else [])
        else:
            uid = row["uid"]
            if row["kinds"] and type_key and type_key not in row["kinds"]:
                media_db.save_rating_criterion(conn, row["name"], row["weight"], [*row["kinds"], type_key], uid)
        out[uid] = value
    return out


def media_books_push(conn: sqlite3.Connection, uid: str) -> None:
    from .plugins.curotrack import media_books

    media_books.push(conn, uid)
