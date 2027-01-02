"""Films and episodes in the Videos folder, joined to the Library entries that track them, for phone apps (Curotrack).

A film file belongs to the film entry with the same title (and the same year when both have one); an episode belongs to the
series or anime entry named like its show. Finishing a film marks its entry finished; finishing an episode moves the
series' progress on to that episode, without ever moving it back.

Feature document: docs/canon.md (7. Library, reader and Plack)
"""

from __future__ import annotations

import sqlite3
from typing import Any

from ... import api_library
from . import seasons, video
from ...db.core import row_dict

SCREEN = ("film", "tv", "anime")


def _key(text: str) -> str:
    return " ".join("".join(ch if ch.isalnum() else " " for ch in (text or "").casefold()).split())


def _entries(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [row_dict(r) for r in conn.execute("SELECT uid, type, title, year, status, progress, progress_total, season FROM citations "
                                          "WHERE type IN (?, ?, ?)", SCREEN)]


def index_of(entries: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """The entries by what a video is matched on: ("show", name) for series and anime, ("film", title) for films. Made once per
    listing, so matching every video is one lookup each, not a walk over every entry (TR-1: 5,000 entries x 900 films took 6 s)."""
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for e in entries:
        side = "show" if e["type"] in ("tv", "anime") else "film" if e["type"] == "film" else ""
        if side:
            out.setdefault((side, _key(e["title"])), []).append(e)
    return out


def _match(item: dict[str, Any], index: dict[tuple[str, str], list[dict[str, Any]]]) -> str:
    if item.get("kind") == "episode":
        found = index.get(("show", _key(item.get("show") or "")), [])
    else:
        found = index.get(("film", _key(item.get("title") or "")), [])
        year = str(item.get("year") or "")[:4]
        if year and len(found) > 1:
            found = [e for e in found if str(e.get("year") or "")[:4] == year] or found
    return found[0]["uid"] if len(found) == 1 else ""


def entry_for(item: dict[str, Any], entries: list[dict[str, Any]]) -> str:
    """The uid of the Library entry a video belongs to, or ""."""
    return _match(item, index_of(entries))


def listing(conn: sqlite3.Connection, entry: str = "") -> list[dict[str, Any]]:
    """Every video with the uid of its entry; only those of one entry when `entry` is given."""
    index = index_of(_entries(conn))
    out = []
    for item in video.listing(conn):
        item = {**item, "entry": _match(item, index)}
        if not entry or item["entry"] == entry:
            out.append(item)
    return out


def one(conn: sqlite3.Connection, video_id: int) -> dict[str, Any]:
    item = next((v for v in listing(conn) if v["id"] == video_id), None)
    if item is None:
        raise KeyError(video_id)
    return item


def _mark_entry(conn: sqlite3.Connection, item: dict[str, Any]) -> None:
    uid = item.get("entry")
    if not uid:
        return
    entry = next((e for e in _entries(conn) if e["uid"] == uid), None)
    if entry is None:
        return
    if item["kind"] != "episode":
        if entry.get("status") != "finished":
            api_library.set_tracking(conn, uid=uid, status="finished")
        return
    season, episode = int(item.get("season") or 0), int(item.get("episode") or 0)
    if seasons.rows(conn, uid, "season"):  # a show tracked by season: the file's season moves on, and the show follows it
        seasons.episode_watched(conn, uid, season or 1, episode)
        return
    current = int(entry.get("season") or 0)
    if season < current or (season == current and episode <= int(entry.get("progress") or 0)):
        return  # never moves back
    total = int(entry.get("progress_total") or 0)
    status = "finished" if total and episode >= total else "current"
    api_library.set_tracking(conn, uid=uid, season=season or None, progress=episode,
                             status=None if status == entry.get("status") else status)


def save_place(conn: sqlite3.Connection, video_id: int, position: float, duration: float) -> dict[str, Any]:
    """Keeps where playback stopped; a video played to its end counts as watched and moves its entry on."""
    before = one(conn, video_id)
    video.save_place(conn, video_id, position, duration)
    after = one(conn, video_id)
    if after["watched"] and not before["watched"]:
        _mark_entry(conn, after)
    return one(conn, video_id)


def set_watched(conn: sqlite3.Connection, video_id: int, watched: bool) -> dict[str, Any]:
    video.set_watched(conn, video_id, watched)
    after = one(conn, video_id)
    if watched:
        _mark_entry(conn, after)
    return after
