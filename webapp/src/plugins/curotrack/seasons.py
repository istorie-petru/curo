"""Seasons of a series or an anime (István 2026-12-31: "per season grading and per season watch status").

A show (type tv or anime) may hold seasons, each with its own status, episodes watched of how many, rating and dates. While it
holds any, the show's own line is worked out from them (`rollup`): the episodes add up, the status says Watching while a season is
in progress and Finished when every one is, the dates run from the first start to the last finish, and the rating is the mean of
the rated seasons, unless the show's rating was set by hand (track_shows.score_by_hand). A show without seasons tracks as before.

AniList keeps each season as an entry of its own, so an import brings Haikyu!! as six entries: `join` makes them one show, each
entry a season of it (István picked this on 2026-12-31), and `suggestions` finds the entries that look like seasons of one show by
AniList's links (seasons_links.py), or else by titles that read as a later season ("Haikyu!!", "Haikyu!! 2nd Season", ...).
"""

from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from ... import api_history, clock, db
from ...api_write import EditError
from . import media, media_db

SHOW_TYPES = ("tv", "anime")
KINDS = ("season", "film")


def is_film(entry: dict[str, Any]) -> bool:
    """A film of a show: an entry of type film, or a series' or an anime's entry with one episode (AniList's movies)."""
    return (entry.get("type") or "") == "film" or ((entry.get("type") or "") in SHOW_TYPES and (entry.get("progress_total") or 0) == 1)
SKIP_PREFIX = "seasons:"  # a suggestion skipped in Library care, by its show's uid
_RANK = {"current": 5, "paused": 4, "planned": 3, "dropped": 2, "finished": 1}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def label(season: dict[str, Any]) -> str:
    """What a season is called: its own name ("To the Top", "Cour 2"), else "Season N"."""
    if (season.get("kind") or "season") == "film":
        return (season.get("name") or "").strip() or "Film"
    return (season.get("name") or "").strip() or f"Season {season.get('number') or 1}"


def _seasons_only(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [s for s in found if (s.get("kind") or "season") == "season"]


def rows(conn: sqlite3.Connection, uid: str, kind: str | None = None) -> list[dict[str, Any]]:
    """A show's rows, seasons by number, then its films oldest first; `kind` keeps one kind."""
    found = [dict(r) for r in conn.execute("SELECT * FROM track_seasons WHERE citation_uid = ? ORDER BY number, created_at", (uid,))]
    found = _seasons_only(found) + sorted((s for s in found if s.get("kind") == "film"), key=lambda s: ((s["year"] or "9999")[:4], s["created_at"]))
    return [s for s in found if kind is None or (s.get("kind") or "season") == kind]


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    """How many seasons each show holds, for the library's cards."""
    return {r[0]: r[1] for r in conn.execute("SELECT citation_uid, count(*) FROM track_seasons WHERE kind = 'season' GROUP BY citation_uid")}


def shown(conn: sqlite3.Connection, uid: str) -> list[dict[str, Any]]:
    """The seasons as the API gives them, the rating in the user's own scale."""
    scale = media_db.rating_scale(conn)
    return [{"uid": s["uid"], "kind": s.get("kind") or "season", "number": s["number"], "name": s["name"], "label": label(s), "episodes": s["episodes"], "progress": s["progress"],
             "status": s["status"], "rating": media.to_scale(s["score"], scale), "started_on": s["started_on"], "finished_on": s["finished_on"],
             "year": s["year"], "url": s["url"]} for s in rows(conn, uid)]


def _on(seasons: list[dict[str, Any]]) -> dict[str, Any]:
    return next((s for s in seasons if s["status"] == "current"), None) or next((s for s in seasons if s["status"] not in ("finished", "dropped")), None) or seasons[-1]


def now_all(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    """For the library's cards: per show tracked by season, the season it is on and how many it has."""
    held: dict[str, list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT * FROM track_seasons WHERE kind = 'season' ORDER BY citation_uid, number, created_at"):
        held.setdefault(r["citation_uid"], []).append(dict(r))
    out = {}
    for uid, seasons in held.items():
        on = _on(seasons)
        out[uid] = {"count": len(seasons), "number": on["number"], "label": label(on), "progress": on["progress"], "episodes": on["episodes"]}
    return out


def brief_all(conn: sqlite3.Connection) -> dict[str, list[dict[str, Any]]]:
    """For the library: per show, its seasons then its films, with what Home counts and lists (each season and film counts as one
    on the Home cards, as it did before a join; their dates make the Activity; audit 2026-12-31)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for r in conn.execute("SELECT * FROM track_seasons ORDER BY citation_uid, kind = 'film', number, year, created_at"):
        s = dict(r)
        out.setdefault(s["citation_uid"], []).append({"kind": s.get("kind") or "season", "label": label(s), "status": s["status"] or "",
                                                       "progress": s["progress"], "episodes": s["episodes"], "score": s["score"],
                                                       "started_on": s["started_on"] or "", "finished_on": s["finished_on"] or ""})
    return out


def by_hand(conn: sqlite3.Connection, uid: str) -> bool:
    row = conn.execute("SELECT score_by_hand FROM track_shows WHERE citation_uid = ?", (uid,)).fetchone()
    return bool(row and row[0])


def set_by_hand(conn: sqlite3.Connection, uid: str, on: bool) -> None:
    conn.execute("INSERT INTO track_shows (citation_uid, score_by_hand) VALUES (?, ?) ON CONFLICT(citation_uid) DO UPDATE SET score_by_hand = excluded.score_by_hand",
                 (uid, 1 if on else 0))


def _show(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    show = db.get_citation_raw(conn, uid)
    if show is None:
        raise EditError("not_found", f"No Tracker entry with uid {uid}")
    if (show.get("type") or "") not in SHOW_TYPES:
        raise EditError("invalid", "Only a series or an anime has seasons")
    return show


def _count(value: Any, name: str) -> int:
    try:
        n = int(str(value).strip() or 0)
    except ValueError:
        raise EditError("invalid", f"{name} must be a whole number") from None
    if n < 0:
        raise EditError("invalid", f"{name} cannot be below 0")
    return n


FIELDS = ("kind", "number", "name", "episodes", "progress", "status", "rating", "rating_out_of", "started_on", "finished_on", "year", "url")


def save(conn: sqlite3.Connection, uid: str, body: dict[str, Any], season_uid: str | None = None, *, fill_dates: bool = True) -> dict[str, Any]:
    """Adds a season to the show (the next number unless one is given), or a film (kind film: number 0, one episode), or changes the
    one with `season_uid`. A status picked brings its dates as the show's does (Finished fills the episodes and today), unless
    `fill_dates` is False: an import invents no history."""
    unknown = [k for k in body if k not in FIELDS]
    if unknown:
        raise EditError("invalid", f"unknown fields: {', '.join(unknown)}")
    _show(conn, uid)
    old: dict[str, Any] = {}
    if season_uid:
        found = conn.execute("SELECT * FROM track_seasons WHERE uid = ? AND citation_uid = ?", (season_uid, uid)).fetchone()
        if found is None:
            raise EditError("not_found", "No such season")
        old = dict(found)
    if body.get("progress") is not None and body.get("status") is None and old:
        body = {**body, **_status_for_count(old, body)}  # a count moves the status as the entry's does (audit 2026-12-31)
    row: dict[str, Any] = {}
    if body.get("kind") is not None:
        if body["kind"] not in KINDS:
            raise EditError("invalid", "kind is season or film")
        row["kind"] = body["kind"]
    film = row.get("kind", old.get("kind") or "season") == "film"
    if film and not old:
        row.setdefault("number", 0)
        row.setdefault("episodes", 1)
    for name in ("number", "episodes", "progress"):
        if body.get(name) is not None:
            row[name] = _count(body[name], name)
    for name in ("name", "year", "url"):
        if body.get(name) is not None:
            row[name] = str(body[name]).strip()[:200]
    for name in ("started_on", "finished_on"):
        if body.get(name) is not None:
            try:
                row[name] = media.track_date(body[name])
            except ValueError as e:
                raise EditError("invalid", f"{name}: {e}") from None
    if body.get("rating") is not None:
        try:  # above the scale's top is refused, never cut down (audit 2026-12-31)
            row["score"] = media.from_scale(body["rating"], media_db.rating_scale(conn), out_of=body.get("rating_out_of"), strict=True)
        except ValueError as e:
            raise EditError("invalid", f"rating: {e}") from None
    if body.get("status") is not None:
        status = media.normal_status(str(body["status"]))
        if body["status"] and not status:
            raise EditError("invalid", f"status must be one of {', '.join(media.STATUS_KEYS)}")
        row["status"] = status
        if status != (old.get("status") or ""):
            merged = {**old, **row, "progress_total": row.get("episodes", old.get("episodes") or 0)}
            follows = media.on_status_change(merged, status, clock.today().isoformat())
            if not fill_dates:
                follows = {k: v for k, v in follows.items() if k not in ("started_on", "finished_on")}
            row = {**{k: v for k, v in follows.items() if k != "progress"}, **row}
            if "progress" in follows and "progress" not in body:
                row["progress"] = follows["progress"]
    episodes = row.get("episodes", old.get("episodes") or 0)
    if episodes and row.get("progress", old.get("progress") or 0) > episodes:
        row["progress"] = episodes
    now = _now()
    if old:
        if row:
            conn.execute(f"UPDATE track_seasons SET {', '.join(f'{k} = ?' for k in row)}, updated_at = ? WHERE uid = ?", [*row.values(), now, season_uid])
    else:
        if "number" not in row:
            row["number"] = (conn.execute("SELECT coalesce(max(number), 0) FROM track_seasons WHERE citation_uid = ? AND kind = 'season'", (uid,)).fetchone()[0] or 0) + 1
        season_uid = str(body.get("uid") or "") or uuid.uuid4().hex
        row = {"uid": season_uid, "citation_uid": uid, **row, "created_at": now, "updated_at": now}
        conn.execute(f"INSERT INTO track_seasons ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
    rollup(conn, uid)
    return {"uid": season_uid, "seasons": shown(conn, uid)}


def _status_for_count(old: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """The last episode watched finishes the season; a first one, on a season not started, starts it."""
    done = _count(body["progress"], "progress")
    episodes = _count(body["episodes"], "episodes") if body.get("episodes") is not None else (old.get("episodes") or 0)
    if episodes and done >= episodes and old.get("status") != "finished":
        return {"status": "finished"}
    if done > 0 and (old.get("status") or "") in ("", "planned") and not (episodes and done >= episodes):
        return {"status": "current"}
    return {}


def remove(conn: sqlite3.Connection, uid: str, season_uid: str) -> dict[str, Any]:
    """Takes one season off the show (asked from the web only; the AI connector deletes nothing). The seasons after it move up a
    number, so they read 1 to n again, and the show keeps the line the seasons now give it. `change` brings it back as it was
    (Library care's Undo, offered on the toast instead of a question; audit 2026-12-31)."""
    from . import plack_care

    show = _show(conn, uid)
    found = conn.execute("SELECT * FROM track_seasons WHERE uid = ? AND citation_uid = ?", (season_uid, uid)).fetchone()
    if found is None:
        raise EditError("not_found", "No such season")
    api_history.ensure_schema(conn)
    before = plack_care._many(conn, [uid])
    conn.execute("DELETE FROM track_seasons WHERE uid = ?", (season_uid,))
    renumber(conn, uid)
    rollup(conn, uid)
    change = api_history.record(conn, tool=plack_care.TOOL, summary=f"Removed {label(dict(found))} from {show.get('title') or ''}",
                                kind="library_many", key=[uid], before=before, after=plack_care._many(conn, [uid]), source="plack")
    return {"uid": season_uid, "seasons": shown(conn, uid), "change": change}


def renumber(conn: sqlite3.Connection, uid: str) -> None:
    """The show's seasons numbered 1 to n in their order; films keep 0. A season named only by its number reads its new one."""
    held = conn.execute("SELECT uid, number FROM track_seasons WHERE citation_uid = ? AND kind = 'season' ORDER BY number, created_at", (uid,)).fetchall()
    for n, (s_uid, number) in enumerate(held, start=1):
        if number != n:
            conn.execute("UPDATE track_seasons SET number = ?, updated_at = ? WHERE uid = ?", (n, _now(), s_uid))


def _status(statuses: list[str]) -> str:
    """The show's status from its seasons' statuses, first season to last: Watching while one is; On hold while one is; else the
    furthest season reached decides: Finished there with a later one still to see is Watching (between seasons, István
    2026-12-31), Finished with none left is Finished, Dropped there is Dropped (audit 2026-12-31: Season 1 dropped and Season 2 only
    planned read Watching). All planned is Planned."""
    known = [s for s in statuses if s]
    if not known:
        return ""
    if "current" in known:
        return "current"
    if "paused" in known:
        return "paused"
    reached = [i for i, s in enumerate(statuses) if s in ("finished", "dropped")]
    if not reached:
        return "planned"
    last = reached[-1]
    if statuses[last] == "dropped":
        return "dropped"
    return "current" if any(s == "planned" for s in statuses[last + 1:]) else "finished"


def rollup(conn: sqlite3.Connection, uid: str) -> None:
    """The show's status, episodes, current season, dates and (unless set by hand) rating, worked out from its seasons (its films
    keep their own)."""
    seasons = rows(conn, uid, "season")
    if not seasons:
        conn.commit()
        return
    status = _status([s["status"] for s in seasons])
    started = sorted(d for d in (s["started_on"] for s in seasons) if d)
    finished = sorted(d for d in (s["finished_on"] for s in seasons) if d)
    on = _on(seasons)
    fields: dict[str, Any] = {"status": status, "progress": sum(s["progress"] for s in seasons),
                              "progress_total": sum(s["episodes"] for s in seasons) if all(s["episodes"] for s in seasons) else 0,
                              "season": on["number"], "started_on": started[0] if started else "",
                              "finished_on": finished[-1] if finished and status == "finished" else ""}
    rated = [s["score"] for s in seasons if s["score"] is not None]
    if rated and not by_hand(conn, uid):
        fields["score"] = round(sum(rated) / len(rated), 2)
    media_db.set_tracking(conn, uid, fields)  # commits


def episode_watched(conn: sqlite3.Connection, uid: str, number: int, episode: int) -> None:
    """An episode file of the show played to its end (video_library): its season (by number, made when the show lacks it) counts
    it watched, never moving back; Watching, or Finished at its last episode."""
    found = next((s for s in rows(conn, uid, "season") if s["number"] == number), None)
    if found is None:
        save(conn, uid, {"number": number, "progress": episode, "status": "current"})
        return
    if episode <= found["progress"]:
        return
    done = bool(found["episodes"]) and episode >= found["episodes"]
    body: dict[str, Any] = {"progress": episode}
    if found["status"] not in ("finished", "dropped"):
        body["status"] = "finished" if done else "current"
    save(conn, uid, body, found["uid"])


def show_status_picked(conn: sqlite3.Connection, uid: str, status: str, *, fill_dates: bool = True) -> None:
    """The show's status picked by hand while it holds seasons: Finished finishes every season not finished or dropped (with its
    episodes, and today unless `fill_dates` is False: the connector invents no history); any other status stands for the show until a
    season changes."""
    if status != "finished":
        return
    for s in rows(conn, uid, "season"):
        if s["status"] not in ("finished", "dropped"):
            save(conn, uid, {"status": "finished"}, s["uid"], fill_dates=fill_dates)


def by_url(conn: sqlite3.Connection, url: str) -> tuple[str, str]:
    """The show and season that came from this page (an AniList season joined into its show); ("", "") when none."""
    url = (url or "").strip().rstrip("/")
    if not url:
        return "", ""
    row = conn.execute("SELECT citation_uid, uid FROM track_seasons WHERE rtrim(url, '/') = ? LIMIT 1", (url,)).fetchone()
    return (row[0], row[1]) if row else ("", "")


def from_tracking(item: dict[str, Any]) -> dict[str, Any]:
    """An entry's tracking (plack_import's item) as a season's: progress_total is its episodes."""
    out = {k: item[k] for k in ("status", "progress", "started_on", "finished_on", "rating", "rating_out_of") if item.get(k) is not None}
    if item.get("progress_total") is not None:
        out["episodes"] = item["progress_total"]
    return out


def save_many(conn: sqlite3.Connection, uid: str, items: list[dict[str, Any]], *, fill_dates: bool = False) -> int:
    """Seasons given with a show (plack_import): each matched by its number, else by its page, else added."""
    if not isinstance(items, list):
        raise EditError("invalid", "seasons is a list of {number, name, episodes, progress, status, rating, started_on, finished_on}")
    have = rows(conn, uid)
    done = 0
    for item in items:
        if not isinstance(item, dict):
            raise EditError("invalid", "a season is an object")
        body = {k: item[k] for k in FIELDS if item.get(k) is not None}
        same = next((s for s in have if body.get("number") and s["number"] == _count(body["number"], "number")), None) \
            or next((s for s in have if body.get("url") and s["url"].rstrip("/") == str(body["url"]).strip().rstrip("/")), None)
        save(conn, uid, body, same["uid"] if same else None, fill_dates=fill_dates)
        have = rows(conn, uid)
        done += 1
    return done


# ---- AniList's season entries made one show

def _anilist_id(url: str) -> int:
    m = re.search(r"anilist\.co/anime/(\d+)", url or "")
    return int(m.group(1)) if m else 10**9


def _order(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Oldest first: by year, then AniList's number (later seasons get later numbers), then the shorter title."""
    return sorted(entries, key=lambda c: (str(c.get("year") or "9999")[:4], _anilist_id(c.get("url") or ""), len(c.get("title") or "")))


_PLAIN_SEASON = re.compile(r"^(?:(?:season|s)\s*(\d+)|(\d+)(?:st|nd|rd|th)?\s*season|(\d+))$", re.I)


def season_name(show_title: str, title: str, number: int) -> str:
    """A joined entry's name as a season: what its title says past the show's ("To the Top Part 2"); none when that only says its
    number ("2nd Season", "Season 2", "2"), so it reads "Season N"."""
    rest = title
    if title.casefold().startswith(show_title.casefold()):
        rest = title[len(show_title):]
    rest = rest.strip(" :-–—·,.")
    if not rest:
        return ""
    plain = _PLAIN_SEASON.match(rest)
    if plain and int(next(g for g in plain.groups() if g)) == number:
        return ""
    return rest[:200]


def film_name(show_title: str, title: str) -> str:
    """A film's name in its show: its title past the show's ("Haikyu!! The Dumpster Battle" in Haikyu!! reads "The Dumpster
    Battle"), else its whole title."""
    t, s = title.strip(), show_title.strip()
    if s and t.casefold().startswith(s.casefold()):
        rest = t[len(s):].lstrip(" :-–—").strip()
        if rest:
            return rest
    return t


def _as_seasons(entry: dict[str, Any], own: list[dict[str, Any]], show_title: str, start: int) -> list[dict[str, Any]]:
    """What one entry brings to the show: its own seasons (and films) when it holds some, else itself as one season, or as a film."""
    if own:
        return [{k: s.get(k) or ("season" if k == "kind" else s.get(k)) for k in ("kind", "name", "episodes", "progress", "status", "score",
                                                                                 "started_on", "finished_on", "year", "url")} for s in own]
    if is_film(entry):
        return [{"kind": "film", "name": film_name(show_title, entry.get("title") or ""), "episodes": 1, "progress": entry.get("progress") or 0,
                 "status": entry.get("status") or "", "score": entry.get("score"), "started_on": entry.get("started_on") or "",
                 "finished_on": entry.get("finished_on") or "", "year": str(entry.get("year") or ""), "url": entry.get("url") or ""}]
    return [{"kind": "season", "name": season_name(show_title, entry.get("title") or "", start), "episodes": entry.get("progress_total") or 0,
             "progress": entry.get("progress") or 0, "status": entry.get("status") or "", "score": entry.get("score"),
             "started_on": entry.get("started_on") or "", "finished_on": entry.get("finished_on") or "",
             "year": str(entry.get("year") or ""), "url": entry.get("url") or ""}]


def join(conn: sqlite3.Connection, show_uid: str, others: list[str]) -> dict[str, Any]:
    """Makes the entries `others` seasons of the show `show_uid`, oldest first, the show itself among them when it holds no seasons
    yet; a film (is_film) becomes one of the show's films. Each brings its status, episodes, rating and dates; then the others go as merged doubles do (Library care): their
    collections, notes citing them and any cover or detail the show lacks come along, and the entries are deleted. One Undo (Library
    care) puts the entries back with their tracking, details and covers, and the show as it was; collections and notes stay on the show."""
    from . import plack_care

    show = _show(conn, show_uid)
    others = [u for u in dict.fromkeys(str(u) for u in others) if u and u != show_uid]
    if not others:
        raise EditError("invalid", "Pick at least one other entry to join")
    entries = []
    for u in others:
        c = db.get_citation_raw(conn, u)
        if c is None:
            raise EditError("not_found", f"No Tracker entry with uid {u}")
        if (c.get("type") or "") not in SHOW_TYPES and not is_film(c):
            raise EditError("invalid", f"{c.get('title') or u} is not a series, an anime or a film")
        entries.append(c)
    keys = [show_uid, *others]
    api_history.ensure_schema(conn)
    before = plack_care._many(conn, keys)
    # The joined entries' cover files stay for an Undo: the show takes the first one when it has none, and the rows forget theirs
    # before the merge deletes the entries (which would delete the files).
    if not (show.get("cover_custom") or show.get("cover_fetched")):
        for c in entries:
            path = media_db.cover_path(conn, c["uid"])
            if path is not None:
                db.set_cover(conn, show_uid, path.read_bytes(), "custom" if c.get("cover_custom") else "fetched")
                break
    conn.execute("UPDATE citations SET cover_fetched = '', cover_custom = '' WHERE uid IN (%s)" % ",".join("?" * len(others)), others)
    held = {c["uid"]: rows(conn, c["uid"]) for c in [show, *entries]}
    had = held[show_uid]
    title = show.get("title") or ""
    made: list[dict[str, Any]] = []
    for c in ordered(conn, entries if had else [show, *entries]):
        made.extend(_as_seasons(c, held[c["uid"]], title, len(_seasons_only(had)) + len(_seasons_only(made)) + 1))
    now = _now()
    number = max([s["number"] for s in _seasons_only(had)] or [0])
    if not had:
        conn.execute("DELETE FROM track_seasons WHERE citation_uid = ?", (show_uid,))
    for s in made:
        film = s["kind"] == "film"
        if not film:
            number += 1
        conn.execute("INSERT INTO track_seasons (uid, citation_uid, kind, number, name, episodes, progress, status, score, started_on, finished_on, year, "
                     "url, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (uuid.uuid4().hex, show_uid, s["kind"], 0 if film else number, s["name"], s["episodes"], s["progress"], s["status"], s["score"],
                      s["started_on"], s["finished_on"], s["year"], s["url"], now, now))
    conn.execute("DELETE FROM track_seasons WHERE citation_uid IN (%s)" % ",".join("?" * len(others)), others)
    conn.commit()
    merged = plack_care.merge_doubles(conn, show_uid, others)
    rollup(conn, show_uid)
    n = len(others)
    change = api_history.record(conn, tool=plack_care.TOOL, summary=f"Joined {n} {'entry' if n == 1 else 'entries'} into {title}",
                                kind="library_many", key=keys, before=before, after=plack_care._many(conn, keys), source="plack")
    return {"uid": show_uid, "joined": n, "binned": merged["binned"], "seasons": shown(conn, show_uid), "change": change}


_MARKER = re.compile(r"^(?:(?:season|s|part|cour|series)\s*\d+(?:\s*part\s*\d+)?|\d+(?:st|nd|rd|th)?(?:\s*(?:season|part|cour|series))?"
                     r"|(?:ii|iii|iv|v|vi|vii|viii|ix|x)|final\s+season|the\s+final\s+season)\b.*$", re.I)
_FILM_WORDS = re.compile(r"\b(?:movie|film|gekijouban|gekijōban)\b", re.I)


def _bounded(base: str, title: str) -> bool:
    """`title` starts with `base` and goes on past a space, a colon, a dash or straight into a number ("Rotten2")."""
    b, t = base.casefold(), title.casefold()
    if len(b) < 3 or len(t) <= len(b) or not t.startswith(b):
        return False
    return t[len(b)] in " :-–—" or t[len(b)].isdigit()


def continues(base: str, title: str, film: bool = False) -> bool:
    """`title` reads as a later season of the show `base` (or, with `film`, as one of its films) by its words alone: what follows
    the show's title is a season mark ("2nd Season", "Season 2", "Part 2", "II", "2"), or a subtitle set off by a colon or a dash
    ("Attack on Titan: The Final Season"), or for a film the word Movie or Film. "Lost in Space", "House of Gucci" and "Friends with
    Benefits" only share the start of a title (audit 2026-12-31)."""
    if not _bounded(base, title):
        return False
    rest = title[len(base):]
    if rest[:1].isdigit():
        return not film
    if rest.lstrip()[:1] in (":", "-", "–", "—"):
        return True
    rest = rest.strip(" :-–—·,.")
    if film:
        return bool(_FILM_WORDS.search(rest))
    return bool(_MARKER.match(rest))


def suggestions(conn: sqlite3.Connection, entries: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Shows whose seasons came in as entries of their own, one group per show: its first entry the show, then its later seasons and
    its films. An anime AniList has answered about is grouped by AniList's links alone (its SEQUEL and PREQUEL seasons; a film by
    any link to the show), in AniList's order; the rest only when their titles read as a later season or a film of a show
    (`continues`). Skipped groups stay hidden."""
    from . import plack_care, seasons_links

    if entries is None:
        entries = [dict(r) for r in conn.execute("SELECT uid, type, title, year, url, status, progress, progress_total FROM citations "
                                                 "WHERE type IN ('tv', 'anime', 'film')")]
    named = [c for c in entries if (c.get("title") or "").strip()]
    by_uid = {c["uid"]: c for c in named}
    films = {c["uid"] for c in named if is_film(c)}
    # 1. AniList's links: the entries joined by them, each group one show, in AniList's order
    groups: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    grouped: set[str] = set()
    for members in seasons_links.groups(conn, set(by_uid), films):
        groups.append((by_uid[members[0]], [by_uid[u] for u in members[1:]]))
        grouped.update(members)
    answered = seasons_links.answered(conn)
    # 2. By title, for what AniList has not answered about
    loose = [c for c in named if c["uid"] not in grouped and c["uid"] not in answered]
    shows = [c for c in loose if (c.get("type") or "") in SHOW_TYPES and c["uid"] not in films]
    shows.sort(key=lambda c: (len(c["title"]), c["title"].casefold()))
    root: dict[str, str] = {}
    for i, c in enumerate(shows):
        base = next((b for b in shows[:i] if b["type"] == c["type"] and continues(b["title"], c["title"])), None)
        if base is not None:
            root[c["uid"]] = root.get(base["uid"], base["uid"])
    titled: dict[str, list[dict[str, Any]]] = {}
    for u, r in root.items():
        titled.setdefault(r, []).append(by_uid[u])
    heads = {g[0]["uid"]: g for g in groups}  # a film AniList does not know (TMDB) may still be one of a linked show's
    bases = [c for c in shows if c["uid"] not in root] + [g[0] for g in groups]
    for f in (c for c in loose if c["uid"] in films):  # a film goes to the longest show title it reads as a film of
        base = max((b for b in bases if continues(b["title"], f["title"], film=True)), key=lambda b: len(b["title"]), default=None)
        if base is None:
            continue
        if base["uid"] in heads:
            rest = heads[base["uid"]][1]
            rest.append(f)
            rest.sort(key=lambda c: (c["uid"] in films, 0 if c["uid"] not in films else int(str(c.get("year") or "9999")[:4] or 9999)))
        else:
            titled.setdefault(base["uid"], []).append(f)
    for r, rest in titled.items():
        groups.append((by_uid[r], [c for c in _order(rest) if c["uid"] not in films] + _order([c for c in rest if c["uid"] in films])))
    skipped = plack_care.skipped(conn)
    out = [{"key": SKIP_PREFIX + show["uid"], "show": _brief(show), "seasons": [_brief(c) for c in rest]}
           for show, rest in groups if SKIP_PREFIX + show["uid"] not in skipped]
    out.sort(key=lambda g: g["show"]["title"].casefold())
    return out


def ordered(conn: sqlite3.Connection, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Entries to join in the order they become seasons: oldest first, in AniList's story order where its links know them."""
    from . import seasons_links

    return seasons_links.story_order(conn, _order(entries))


def _brief(c: dict[str, Any]) -> dict[str, Any]:
    return {"uid": c["uid"], "kind": "film" if is_film(c) else "season", "title": c.get("title") or "", "year": str(c.get("year") or ""),
            "status": c.get("status") or "", "episodes": c.get("progress_total") or 0}
