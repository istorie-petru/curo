"""AniList's links between anime, kept so Seasons to join can tell a show's later seasons and films from works that only share the
start of a title (audit 2026-12-31: Seasons to join offered Lost <- Lost in Space and House <- House of Gucci).

Each anime entry that names its AniList page is asked about once (50 at a time, in Curotrack's worker as job kind "links"); the answer,
its SEQUEL, PREQUEL, SIDE_STORY, PARENT... links, is kept in track_anilist_links. `graph` gives the links among the entries held.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Callable

from . import jobs, media_metadata

JOB = "links"
SEASON_LINKS = ("SEQUEL", "PREQUEL")  # a series' next or earlier season
FILM_LINKS = ("SEQUEL", "PREQUEL", "SIDE_STORY", "PARENT", "ALTERNATIVE", "SUMMARY")  # a film of the show


def anilist_anime_id(url: str) -> int | None:
    found = media_metadata.anilist_id(url or "")
    return found[1] if found and found[0] == "anime" else None


def _held(conn: sqlite3.Connection) -> dict[int, str]:
    """AniList anime id to entry uid, for every entry that names its AniList anime page."""
    out: dict[int, str] = {}
    for uid, url in conn.execute("SELECT uid, url FROM citations WHERE url LIKE '%anilist.co/anime/%'"):
        ident = anilist_anime_id(url)
        if ident is not None:
            out[ident] = uid
    return out


def checked(conn: sqlite3.Connection) -> dict[int, list[tuple[int, str]]]:
    out = {}
    for ident, links in conn.execute("SELECT anilist_id, links_json FROM track_anilist_links"):
        try:
            out[int(ident)] = [(int(a), str(b)) for a, b in json.loads(links or "[]")]
        except (ValueError, TypeError):
            out[int(ident)] = []
    return out


def unchecked(conn: sqlite3.Connection) -> list[int]:
    known = set(checked(conn))
    return sorted(i for i in _held(conn) if i not in known)


def check(conn: sqlite3.Connection, progress: Callable[..., None] | None = None) -> str:
    """Asks AniList about every held anime it was not asked about yet; keeps what it answers."""
    todo = unchecked(conn)
    now = datetime.now(timezone.utc).isoformat()
    for at in range(0, len(todo), 50):
        part = todo[at:at + 50]
        got = media_metadata.anilist_links(part)
        conn.executemany("INSERT INTO track_anilist_links (anilist_id, links_json, checked_at) VALUES (?, ?, ?) ON CONFLICT(anilist_id) DO UPDATE "
                         "SET links_json = excluded.links_json, checked_at = excluded.checked_at", [(i, json.dumps(got.get(i, [])), now) for i in part])
        conn.commit()
        if progress:
            progress(min(at + 50, len(todo)), len(todo))
    return f"Checked {len(todo)} AniList {'link' if len(todo) == 1 else 'links'}" if todo else ""


def ask_soon(conn: sqlite3.Connection) -> bool:
    """Queues a check in the worker when some held anime were never asked about (and none is queued); True when one waits or runs."""
    if not unchecked(conn):
        return False
    if jobs.open_jobs(conn, JOB):
        return True
    if not jobs.worker_up():
        return False
    jobs.enqueue(conn, JOB, {})
    return True


_BACK = {"SEQUEL": "PREQUEL", "PREQUEL": "SEQUEL", "PARENT": "SIDE_STORY", "SIDE_STORY": "PARENT"}


def _links_both_ways(conn: sqlite3.Connection) -> dict[int, dict[int, str]]:
    """Every link AniList gave, from both ends (a SEQUEL from one side is a PREQUEL from the other), held or not: a season not in
    Tracker still links the ones around it (Haikyu!! 2nd Season -> Karasuno, not held -> To the Top)."""
    out: dict[int, dict[int, str]] = {}
    for ident, links in checked(conn).items():
        for other, relation in links:
            out.setdefault(ident, {})[other] = relation
            out.setdefault(other, {}).setdefault(ident, _BACK.get(relation, relation))
    return out


def answered(conn: sqlite3.Connection) -> set[str]:
    """The held entries AniList has answered about."""
    known = checked(conn)
    return {uid for ident, uid in _held(conn).items() if ident in known}


def groups(conn: sqlite3.Connection, uids: set[str], films: set[str]) -> list[list[str]]:
    """The held entries (of `uids`) AniList's links make one show: seasons by SEQUEL and PREQUEL, through seasons not held too; a film
    (in `films`) by any link to a season of it. Each group in AniList's order, first season to last, then its films."""
    held = {i: u for i, u in _held(conn).items() if u in uids}
    links = _links_both_ways(conn)
    film_ids = {i for i, u in held.items() if u in films}
    parent: dict[int, int] = {}

    def find(i: int) -> int:
        while parent.get(i, i) != i:
            parent[i] = parent.get(parent[i], parent[i])
            i = parent[i]
        return i

    for a, others in links.items():
        for b, relation in others.items():
            one_film = (a in film_ids) != (b in film_ids)
            if (relation in SEASON_LINKS and not (a in film_ids or b in film_ids)) or (one_film and relation in FILM_LINKS):
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra
    by_root: dict[int, list[int]] = {}
    for i in held:
        by_root.setdefault(find(i), []).append(i)
    rank = _ranks(links)
    out = []
    for members in by_root.values():
        if len(members) < 2 or all(i in film_ids for i in members):
            continue
        seasons = sorted((i for i in members if i not in film_ids), key=lambda i: (rank.get(i, 0), i))
        films_here = sorted((i for i in members if i in film_ids), key=lambda i: (rank.get(i, 0), i))
        out.append([held[i] for i in seasons + films_here])
    return out


def _ranks(links: dict[int, dict[int, str]]) -> dict[int, int]:
    """How many PREQUELs stand before each anime, through every known link (its place in the story)."""
    rank: dict[int, int] = {}

    def depth(i: int, seen: frozenset[int]) -> int:
        if i in rank:
            return rank[i]
        before = [o for o, rel in links.get(i, {}).items() if rel == "PREQUEL" and o not in seen]
        rank[i] = 1 + max((depth(o, seen | {i}) for o in before), default=-1)
        return rank[i]

    for i in links:
        depth(i, frozenset())
    return rank


def story_order(conn: sqlite3.Connection, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The entries in AniList's order where it knows them (each after its PREQUELs), keeping the given order between the rest."""
    held = {u: i for i, u in _held(conn).items()}
    rank = _ranks(_links_both_ways(conn))
    known = [e for e in entries if held.get(e["uid"]) in rank]
    if len(known) < 2:
        return entries
    ordered = iter(sorted(known, key=lambda e: rank[held[e["uid"]]]))
    return [next(ordered) if held.get(e["uid"]) in rank else e for e in entries]
