"""Podcasts in Curocast: the shows followed, their episodes, how far each was heard, the audio and the show's picture.

A podcast is a feed whose items carry audio (feed_parse); feeds.py follows and fetches it like any feed and keeps its items, here
called episodes. This module adds what listening needs (István 2026-12-26, gap 4 of the Curo 6 pitch: "Podcasts, or drop that
promise"):

- The audio plays through Curo (`stream`): the page's rules allow media from Curo only, the podcast host never sees the browser,
  and a Range asked by the player is passed on so seeking works. Every address, redirects included, must be public.
- The place in an episode is kept in seconds; an episode counts as heard when it ended or less than 30 seconds (or 5%) were left.
- The show's picture is kept once in Curocast's own folder, plugins/curocast/covers/<source uid>.webp.
- Curotrack lists the shows followed (D8, István 2026-12-25 23:21: "Curotrack lists followed shows; episodes stay in Curocast"):
  following a podcast adds (or takes up again) a Curotrack entry of kind Podcast, In progress, whose progress counts the episodes
  heard out of those kept; unfollowing marks it Dropped. The episodes themselves never go to Curotrack.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from . import feeds
from ... import link_preview
from ...log import get_logger

logger = get_logger(__name__)
FOLDER = ("plugins", "curocast", "covers")
STATES = ("new", "all", "progress", "saved", "heard")
HEARD_SHARE = 0.75  # an episode heard past three quarters is read (István 2026-12-26)
COVER_BYTES = 5 * 1024 * 1024


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


# ---- Shows ----

def _show(row: sqlite3.Row) -> dict[str, Any]:
    return {"uid": row["uid"], "title": row["title"], "author": row["author"], "about": row["about"], "url": row["url"], "site_url": row["site_url"],
            "keyword": row["keyword"], "has_image": bool(row["image_url"] or row["own_picture"]), "track_uid": row["track_uid"], "failures": row["failures"],
            "last_error": row["last_error"], "episodes": row["episodes"] or 0, "new": row["new"] or 0, "heard": row["heard"] or 0,
            "latest": row["latest"] or "", "pinned": bool(row["pinned"]), "own_picture": bool(row["own_picture"])}


_SHOWS = ("SELECT s.*, COUNT(i.uid) AS episodes, COALESCE(SUM(i.is_read = 0 AND i.seen = 0), 0) AS new, COALESCE(SUM(i.played = 1), 0) AS heard, "
          "MAX(i.published) AS latest FROM feed_sources s LEFT JOIN feed_items i ON i.source_uid = s.uid "
          "WHERE s.deleted_at = '' AND s.kind = 'podcast'")


def shows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The podcasts followed, the one with the newest episode first."""
    return [_show(r) for r in conn.execute(_SHOWS + " GROUP BY s.uid ORDER BY latest DESC, LOWER(s.title)").fetchall()]


def show(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    row = conn.execute(_SHOWS + " AND s.uid = ? GROUP BY s.uid", (uid,)).fetchone()
    if row is None or row["uid"] is None:
        raise feeds.FeedsError("not_found", f"No podcast with uid {uid}")
    return _show(row)


# ---- Episodes ----

def _episode(row: sqlite3.Row) -> dict[str, Any]:
    return {"uid": row["uid"], "show": row["source_uid"], "show_title": row["show_title"], "title": row["title"], "link": row["link"],
            "published": row["published"], "summary": row["summary"], "audio_type": row["audio_type"], "audio_bytes": row["audio_bytes"],
            "duration": row["duration"], "position": row["position"], "played": bool(row["played"]), "new": not row["is_read"] and not row["seen"],
            "read": bool(row["is_read"]),
            "starred": bool(row["starred"]), "heard_at": row["heard_at"], "has_audio": bool(row["audio_url"])}


_EPISODES = ("SELECT i.*, s.title AS show_title FROM feed_items i JOIN feed_sources s ON s.uid = i.source_uid "
             "WHERE s.deleted_at = '' AND s.kind = 'podcast'")


def episodes(conn: sqlite3.Connection, *, show: str = "", state: str = "all", q: str = "", before: str = "", limit: int = 40) -> dict[str, Any]:
    """Newest first (`progress`: the last heard first). `state`: new, all, progress (started, not heard), saved or heard.
    `before` is the `published|uid` of the last episode of the previous page, as feeds.list_items."""
    if state not in STATES:
        raise feeds.FeedsError("invalid", f"state is one of {', '.join(STATES)}")
    where, args = [], []
    if show:
        where.append("i.source_uid = ?"); args.append(show)
    where.append({"new": "i.is_read = 0", "all": "1", "progress": "i.position > 0 AND i.played = 0", "saved": "i.starred = 1", "heard": "i.played = 1"}[state])
    for word in q.lower().split():
        where.append("(LOWER(i.title) LIKE ? OR LOWER(i.summary) LIKE ? OR LOWER(s.title) LIKE ?)"); args += [f"%{word}%"] * 3
    if state == "progress":
        order = "i.heard_at DESC, i.uid DESC"
        before = ""  # a short list, one page
    else:
        order = "i.published DESC, i.uid DESC"
    if before:
        moment, _, last = before.partition("|")
        where.append("(i.published < ? OR (i.published = ? AND i.uid < ?))"); args += [moment, moment, last]
    rows = conn.execute(f"{_EPISODES} AND {' AND '.join(where)} ORDER BY {order} LIMIT ?", (*args, limit + 1)).fetchall()  # noqa: S608 (this module's own clauses)
    page = rows[:limit]
    more = len(rows) > limit and state != "progress"
    return {"items": [_episode(r) for r in page], "next": f"{page[-1]['published']}|{page[-1]['uid']}" if more else ""}


def episode(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    row = conn.execute(f"{_EPISODES} AND i.uid = ?", (uid,)).fetchone()  # noqa: S608
    if row is None:
        raise feeds.FeedsError("not_found", f"No episode with uid {uid}")
    return _episode(row)


def last_heard(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The episode heard most recently and not finished: what the player offers when the page opens."""
    found = episodes(conn, state="progress", limit=1)["items"]
    return found[0] if found else None


def _heard(position: int, duration: int) -> bool:
    return duration > 0 and position >= duration * HEARD_SHARE


def set_place(conn: sqlite3.Connection, uid: str, fields: dict[str, Any]) -> dict[str, Any]:
    """The player's report: {"position": seconds, "duration": seconds the audio really lasts (optional), "ended": true at the end}.
    Playing an episode makes it seen (quiet, still not read); past three quarters, or at its end, it is heard and read. The place
    stays where it is until the very end, which starts it at 0 next time."""
    current = episode(conn, uid)
    position, duration = fields.get("position", 0), fields.get("duration", 0)
    for name, value in (("position", position), ("duration", duration)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or value > 86400 * 2:
            raise feeds.FeedsError("invalid", f"{name} is a number of seconds")
    duration = int(duration) or current["duration"]
    position = int(position)
    ended = bool(fields.get("ended"))
    heard = ended or _heard(position, duration)
    conn.execute("UPDATE feed_items SET position = ?, duration = ?, played = CASE WHEN ? THEN 1 ELSE played END, "
                 "is_read = CASE WHEN ? THEN 1 ELSE is_read END, seen = 1, heard_at = ? WHERE uid = ?",
                 (0 if ended else position, duration, int(heard), int(heard), _now(), uid))
    conn.commit()
    if heard and not current["played"]:
        sync_track(conn, current["show"])
    return episode(conn, uid)


def mark(conn: sqlite3.Connection, uid: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Heard or not (`played`: read or not, the place goes back to the start), new or not (`new`: false only quiets it, true makes it
    call for attention again), saved or not (`starred`)."""
    current = episode(conn, uid)
    for key in ("played", "new", "starred"):
        if key in fields and not isinstance(fields[key], bool):
            raise feeds.FeedsError("invalid", f"{key} is true or false")
    if "played" in fields:
        conn.execute("UPDATE feed_items SET played = ?, position = 0, is_read = ? WHERE uid = ?", (int(fields["played"]), int(fields["played"]), uid))
    if fields.get("new") is True:
        conn.execute("UPDATE feed_items SET seen = 0, is_read = 0, played = 0 WHERE uid = ?", (uid,))
    elif fields.get("new") is False:
        conn.execute("UPDATE feed_items SET seen = 1 WHERE uid = ?", (uid,))
    if "starred" in fields:
        conn.execute("UPDATE feed_items SET starred = ? WHERE uid = ?", (int(fields["starred"]), uid))
    conn.commit()
    if "played" in fields and fields["played"] != current["played"]:
        sync_track(conn, current["show"])
    return episode(conn, uid)


def mark_show_seen(conn: sqlite3.Connection, show: str = "") -> dict[str, int]:
    """No episode stays new, of one show or of every podcast: they go quiet (seen), not heard; heard is by hand or by listening."""
    where, args = ["is_read = 0", "seen = 0"], []
    if show:
        where.append("source_uid = ?"); args.append(show)
    else:
        where.append("source_uid IN (SELECT uid FROM feed_sources WHERE kind = 'podcast')")
    done = conn.execute(f"UPDATE feed_items SET seen = 1 WHERE {' AND '.join(where)}", args)  # noqa: S608 (this function's own clauses)
    conn.commit()
    return {"marked": done.rowcount}


# ---- The audio ----

AUDIO_HEADERS = {"User-Agent": "Curo-Podcasts/1.0 (+self-hosted player)", "Accept": "audio/*, */*;q=0.5"}
_PASSED = ("content-type", "content-length", "content-range", "accept-ranges", "last-modified", "etag")


class Stream:
    """An episode's audio as it comes from its host: status, the headers worth passing on and the body in chunks. Close it."""

    def __init__(self, client: httpx.Client, response: httpx.Response, audio_type: str = ""):
        self._client, self._response = client, response
        self.status = response.status_code
        self.headers = {k.lower(): v for k, v in response.headers.items() if k.lower() in _PASSED}
        # Hosts that call the file application/octet-stream: the feed's type, so it is sent untouched (response_gzip) and plays.
        if not self.headers.get("content-type", "").lower().startswith("audio/"):
            self.headers["content-type"] = audio_type if audio_type.startswith("audio/") else "audio/mpeg"

    def chunks(self) -> Iterator[bytes]:
        try:
            yield from self._response.iter_bytes(64 * 1024)
        finally:
            self.close()

    def close(self) -> None:
        self._response.close()
        self._client.close()


def stream(conn: sqlite3.Connection, uid: str, range_header: str = "") -> Stream:
    """Opens the audio of an episode, passing on the player's Range. FeedsError: not_found, invalid (a private address or too many
    redirects) or unreachable (the host did not answer or refused)."""
    row = conn.execute("SELECT audio_url, audio_type FROM feed_items WHERE uid = ?", (uid,)).fetchone()
    if row is None or not row["audio_url"]:
        raise feeds.FeedsError("not_found", f"No episode with uid {uid}")
    url = row["audio_url"]
    headers = {**AUDIO_HEADERS, **({"Range": range_header} if range_header.startswith("bytes=") else {})}
    client = httpx.Client(timeout=httpx.Timeout(30.0, connect=8.0), follow_redirects=False)
    try:
        for _ in range(8):  # podcast hosts often hop through a tracker or two before the file
            if not link_preview.public(url):
                raise feeds.FeedsError("invalid", "That address is not a public web address")
            response = client.send(client.build_request("GET", url, headers=headers), stream=True)
            if response.is_redirect:
                response.close()
                url = urljoin(url, response.headers.get("location", ""))
                continue
            if response.status_code not in (200, 206):
                response.close()
                raise feeds.FeedsError("unreachable", f"The podcast's host answered {response.status_code}")
            return Stream(client, response, row["audio_type"])
        raise feeds.FeedsError("invalid", "Too many redirects")
    except httpx.HTTPError as exc:
        client.close()
        logger.warning("No audio from %s: %s", urlparse(url).hostname, type(exc).__name__)
        raise feeds.FeedsError("unreachable", "The podcast's host did not answer") from None
    except feeds.FeedsError:
        client.close()
        raise


# ---- The show's picture ----

def _folder(conn: sqlite3.Connection) -> Path:
    row = conn.execute("PRAGMA database_list").fetchone()
    from ... import config

    base = Path(row[2]).parent if row and row[2] else config.default_db_path().parent
    return base.joinpath(*FOLDER)


def cover_path(conn: sqlite3.Connection, uid: str) -> Path | None:
    """A feed's or podcast's picture: the one picked in its Details first, else the one its feed names (podcasts)."""
    for name in (f"{uid}.own.webp", f"{uid}.webp"):
        path = _folder(conn) / name
        if path.is_file():
            return path
    return None


def set_picture(conn: sqlite3.Connection, uid: str, data: bytes) -> dict[str, Any]:
    """A picture of its own for a feed or podcast (its Details): kept beside the fetched covers, it wins over them and a fetch never replaces it."""
    from ... import image_convert  # the shell's: a plugin reaches no other plugin's inside (L1, tests/test_plugin_imports.py)

    feeds.get_source(conn, uid)
    if not data or len(data) > COVER_BYTES:
        raise feeds.FeedsError("invalid", "Choose a picture up to 5 MB")
    webp = image_convert.to_webp(data, max_dimension=600)
    if not webp:
        raise feeds.FeedsError("invalid", "This file is not a picture")
    folder = _folder(conn)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{uid}.own.webp").write_bytes(webp)
    conn.execute("UPDATE feed_sources SET own_picture = 1 WHERE uid = ?", (uid,))
    conn.commit()
    return feeds.get_source(conn, uid)


def drop_picture(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    """Back to the feed's own picture (a podcast's cover) or the letter."""
    feeds.get_source(conn, uid)
    (_folder(conn) / f"{uid}.own.webp").unlink(missing_ok=True)
    conn.execute("UPDATE feed_sources SET own_picture = 0 WHERE uid = ?", (uid,))
    conn.commit()
    return feeds.get_source(conn, uid)


def _fetch_cover(conn: sqlite3.Connection, uid: str, url: str, get: feeds.Getter | None = None) -> bytes | None:
    from ... import image_convert  # the shell's: a plugin reaches no other plugin's inside (L1, tests/test_plugin_imports.py)

    try:
        status, body, _, _ = (get or feeds.http_get)(url, {"Accept": "image/*"})
    except (feeds.FeedsError, httpx.HTTPError) as exc:
        logger.warning("No picture for podcast %s: %s", uid, type(exc).__name__)
        return None
    if status != 200 or not body or len(body) > COVER_BYTES:
        return None
    data = image_convert.to_webp(body, max_dimension=600)
    if data:
        folder = _folder(conn)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{uid}.webp").write_bytes(data)
    return data


# ---- Curotrack ----

def _track_entry(conn: sqlite3.Connection, source: sqlite3.Row) -> str:
    """The Curotrack entry that lists this show: the one it had, else a Podcast entry of the same name (followed before), else a new one."""
    from ... import api_library, db

    if source["track_uid"] and db.get_citation_raw(conn, source["track_uid"]) is not None:
        return source["track_uid"]
    row = {"type": "podcast", "title": source["title"], "authors": [{"family": source["author"], "given": ""}] if source["author"] else []}
    twin = db.find_duplicate(conn, row)
    if twin and (db.get_citation_raw(conn, twin["uid"]) or {}).get("type") == "podcast":
        uid = twin["uid"]
    else:
        entry = {**row, "url": source["url"], "summary": source["about"]}
        uid = api_library.save_entry(conn, entry=entry, allow_duplicate=True)["uid"]
    conn.execute("UPDATE feed_sources SET track_uid = ? WHERE uid = ?", (uid, source["uid"]))
    conn.commit()
    return uid


def followed(conn: sqlite3.Connection, uid: str, get: feeds.Getter | None = None) -> None:
    """After a podcast was followed or fetched: its picture kept once, its Curotrack entry there and In progress, the counts current.
    Never fails the follow: what goes wrong is logged."""
    from ... import api_library, db

    source = conn.execute("SELECT * FROM feed_sources WHERE uid = ? AND deleted_at = ''", (uid,)).fetchone()
    if source is None:
        return
    data = None
    if source["image_url"] and cover_path(conn, uid) is None:
        data = _fetch_cover(conn, uid, source["image_url"], get)
    try:
        fresh = not source["track_uid"] or db.get_citation_raw(conn, source["track_uid"]) is None
        track = _track_entry(conn, source)
        entry = db.get_citation_raw(conn, track) or {}
        if fresh and entry.get("status") in ("", None, "planned", "dropped", "paused"):
            api_library.set_tracking(conn, uid=track, status="current")
        if (fresh or data) and not (entry.get("cover_custom") or entry.get("cover_fetched")):
            picture = data or (cover_path(conn, uid).read_bytes() if cover_path(conn, uid) else None)
            if picture:
                db.set_cover(conn, track, picture, "fetched")
        sync_track(conn, uid)
    except Exception:  # Curotrack's list is a courtesy; the podcast stays followed
        logger.exception("Podcast %s could not be listed in Tracker", uid)


def sync_track(conn: sqlite3.Connection, uid: str) -> None:
    """Curotrack's progress for the show: episodes heard out of those Curocast keeps."""
    from ... import db

    row = conn.execute("SELECT s.track_uid, COUNT(i.uid), COALESCE(SUM(i.played = 1), 0) FROM feed_sources s LEFT JOIN feed_items i ON i.source_uid = s.uid "
                       "WHERE s.uid = ? GROUP BY s.uid", (uid,)).fetchone()
    if row is None or not row[0] or db.get_citation_raw(conn, row[0]) is None:
        return
    db.set_tracking(conn, row[0], {"progress": row[2], "progress_total": row[1]})


def unfollowed(conn: sqlite3.Connection, source: dict[str, Any]) -> None:
    """A podcast no longer followed stays in Curotrack, marked Dropped if it was In progress (data is never taken away)."""
    from ... import api_library, db

    entry = db.get_citation_raw(conn, source["track_uid"]) if source.get("track_uid") else None
    if entry and entry.get("status") == "current":
        try:
            api_library.set_tracking(conn, uid=entry["uid"], status="dropped")
        except Exception:
            logger.exception("Podcast %s could not be marked dropped in Tracker", source["uid"])
