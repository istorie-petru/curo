"""Many Tracker items in one call, with their tracking: the AI connector's plack_import (István 2026-12-30, after a 193-entry AniList
import took two calls per entry).

Each item is the details plack_save_item takes plus the tracking plack_set_tracking takes, together. An item whose url (an AniList,
TMDB... page) is already on an item, or that looks like one already in Tracker, changes that item instead of adding a second, so
running the same import twice adds nothing. Dates are never invented: a status given without dates stays undated. The whole call
is one change with one Undo (plack_undo), and the answer is counts and uids only, never the records.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ... import api_history, api_library, db
from ...api_write import EditError
from . import media, plack_care, plack_genres, seasons, seasons_links

MOST = 200  # items in one call
TRACKING = ("status", "progress", "progress_total", "season", "started_on", "finished_on", "rating", "criteria", "rating_out_of")
DETAILS = ("type", "title", "subtitle", "authors", "year", "container_title", "publisher", "place", "edition", "series", "volume", "issue",
           "pages", "doi", "isbn", "issn", "url", "note", "summary", "keywords")


def _by_url(conn: sqlite3.Connection, url: str) -> str:
    """The item that already names this page, on itself or on one of its editions; "" when none."""
    url = url.strip().rstrip("/")
    if not url:
        return ""
    row = conn.execute("SELECT uid FROM citations WHERE rtrim(url, '/') = ? UNION ALL "
                       "SELECT citation_uid FROM citation_editions WHERE rtrim(url, '/') = ? LIMIT 1", (url, url)).fetchone()
    return row[0] if row else ""


def _target(conn: sqlite3.Connection, entry: dict[str, Any]) -> str:
    """The item this one is already in Tracker as: the one naming its page (or holding it as a season), else one that looks the
    same; "" for a new one."""
    uid = _by_url(conn, str(entry.get("url") or "")) or seasons.by_url(conn, str(entry.get("url") or ""))[0]
    if not uid:
        twin = db.find_duplicate(conn, {**entry, "authors": api_library._authors(entry.get("authors")), "type": entry.get("type") or "book"}, "")
        uid = twin["uid"] if twin else ""
    return uid


def _entry(item: dict[str, Any]) -> dict[str, Any]:
    entry = {k: item[k] for k in DETAILS if k in item}
    if "notes" in item and "note" not in entry:
        entry["note"] = item["notes"]
    if not str(entry.get("title") or "").strip():
        raise EditError("invalid", "an item needs a title")
    status = item.get("status")
    if status and not media.normal_status(str(status)):
        raise EditError("invalid", f"status must be one of {', '.join(media.STATUS_KEYS)}")
    return entry


def _save(conn: sqlite3.Connection, item: dict[str, Any], entry: dict[str, Any], uid: str, own: set[str] | frozenset[str] = frozenset()) -> str:
    show, season = seasons.by_url(conn, str(entry.get("url") or ""))
    if show and season and (not uid or uid == show) and not item.get("seasons"):
        # An AniList season joined into its show (seasons.join): its tracking goes to that season. The show keeps its first season's
        # page as its own, so that row's "finished" must not land on the whole show and finish every season (audit 2026-12-31). An
        # item that brings its seasons is the show itself.
        seasons.save(conn, show, seasons.from_tracking(item), season, fill_dates=False)
        return show
    kept = bool(uid) and uid in own  # "Keep my own details" (audit 2026-12-31): an import, like a lookup, leaves them alone
    if not kept:
        uid = api_library.save_entry(conn, entry=entry, uid=uid, allow_duplicate=True)["uid"]
    tracking = {k: item[k] for k in TRACKING if k in item and item[k] is not None}
    if tracking:
        api_library.set_tracking(conn, uid=uid, fill_dates=False, **tracking)
    if item.get("seasons"):
        seasons.save_many(conn, uid, [{"rating_out_of": item["rating_out_of"], **s} if isinstance(s, dict) and item.get("rating_out_of") is not None else s
                                      for s in item["seasons"]])
    if "genres" in item and not kept:
        current = db.get_citation_raw(conn, uid) or {}
        db.set_citation_genres(conn, uid, plack_genres.clean(conn, [str(g) for g in item.get("genres") or []], keep=current.get("genres") or []))
    return uid


def run(conn: sqlite3.Connection, items: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise EditError("invalid", "Give at least one item: items as [{type, title, ..., status, progress, rating, ...}]")
    if len(items) > MOST:
        raise EditError("invalid", f"At most {MOST} items in one call")
    api_history.ensure_schema(conn)
    before: dict[str, Any] = {}
    done, failed = [], []
    added = updated = 0
    own = plack_care.own(conn)
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            failed.append({"index": i, "title": "", "why": "an item is an object"})
            continue
        title = str(item.get("title") or "")
        try:
            entry = _entry(item)
            uid = _target(conn, entry)
            if uid and uid not in before:
                before[uid] = api_history.SNAPSHOTS["library"](conn, uid)
            action = "updated" if uid else "added"
            uid = _save(conn, item, entry, uid, own)
        except (EditError, ValueError) as exc:
            failed.append({"index": i, "title": title, "why": str(exc)})
            continue
        before.setdefault(uid, None)  # added by this call: its Undo takes it away again
        added += action == "added"
        updated += action == "updated"
        done.append({"index": i, "uid": uid, "title": title, "action": action, **({"details_kept": True} if action == "updated" and uid in own else {})})
    uids = list(dict.fromkeys(d["uid"] for d in done))
    change_uid = api_history.record(conn, tool=plack_care.TOOL, summary=f"Imported {len(uids)} {'item' if len(uids) == 1 else 'items'}", kind="library_many",
                                    key=uids, before={u: before[u] for u in uids}, after=plack_care._many(conn, uids), source="plack") if uids else ""
    seasons_links.ask_soon(conn)  # AniList's links for the new anime, so Seasons to join finds their seasons by them
    return {"added": added, "updated": updated, "failed": failed, "items": done, "change_uid": change_uid}
