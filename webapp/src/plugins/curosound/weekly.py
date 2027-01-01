"""The Weekly random mix (István 2027-01-01): a playlist, new each Monday, that moves away from what you know. It goes
outward in three steps: first songs you have not heard on albums you have, then albums you have not heard by artists you
have, then artists you have never heard. Where there are plays and likes, they weigh the pick towards what you would
like (the genres, the decades, the albums and artists you play most); with none yet, it is simply random. The same all
week, on every device, because the server makes it from the week's number."""

from __future__ import annotations

import random
from collections import Counter
from datetime import date, timedelta
from typing import Any

KEY, NAME = "weekly-random", "Weekly random"
SIZE = 40
SMALLEST = 12  # a smaller library would only be itself shuffled
PER_ALBUM, PER_ARTIST = 2, 3  # so no one album or artist fills a step


def week_start(today: date) -> date:
    """The Monday that starts today's week."""
    return today - timedelta(days=today.weekday())


def _fold(text: str) -> str:
    return (text or "").strip().casefold()


def _artists(t: dict[str, Any]) -> set[str]:
    names = [*(t.get("artists") or []), *(t.get("album_artists") or [])] or [t.get("albumartist") or t.get("artist") or ""]
    return {_fold(n) for n in names if _fold(n)}


def _owner(t: dict[str, Any]) -> str:
    return _fold(t.get("albumartist") or t.get("artist") or "")


def _album(t: dict[str, Any]) -> str:
    """An album by who made it, so two albums called "Greatest Hits" stay two; a song with no album has none."""
    return _owner(t) + "\x00" + _fold(t["album"]) if _fold(t.get("album") or "") else ""


def _genres(t: dict[str, Any]) -> list[str]:
    return [g for g in (_fold(x) for x in str(t.get("genre") or "").split(";")) if g]  # up to three, "Rock; Pop"


def _decade(t: dict[str, Any]) -> int | None:
    year = str(t.get("date") or "")[:4]
    return int(year) // 10 if year.isdigit() else None


def _liking(t: dict[str, Any]) -> float:
    """How much a song says about your taste: its plays, a like counting as five."""
    return (t.get("plays") or 0) + (5 if t.get("favourite") else 0)


def _share(counts: Counter) -> dict[Any, float]:
    """Each count as a part of the largest, 0 to 1."""
    top = max(counts.values(), default=0)
    return {k: v / top for k, v in counts.items()} if top else {}


def weekly(tracks: list[dict[str, Any]], today: date, size: int = SIZE) -> list[str]:
    """The week's mix as song paths, nearest step first. Empty when the library is too small to make one."""
    if len(tracks) < SMALLEST:
        return []
    rng = random.Random(f"{KEY} {week_start(today).isoformat()}")
    known = [t for t in tracks if _liking(t) > 0]
    albums, artists, genres, decades = Counter(), Counter(), Counter(), Counter()
    for t in known:
        w = _liking(t)
        if _album(t):
            albums[_album(t)] += w
        for a in _artists(t):
            artists[a] += w
        for g in _genres(t):
            genres[g] += w
        if _decade(t) is not None:
            decades[_decade(t)] += w
    album_w, artist_w, genre_w, decade_w = _share(albums), _share(artists), _share(genres), _share(decades)

    def weight(t: dict[str, Any], step: int) -> float:
        """1 for anything, more for a genre or decade you play, and in the first two steps for an album or artist you love."""
        w = 1.0 + 2.0 * max((genre_w.get(g, 0.0) for g in _genres(t)), default=0.0) + decade_w.get(_decade(t), 0.0)
        if step == 1:
            w += 2.0 * album_w.get(_album(t), 0.0)
        elif step == 2:
            w += 2.0 * max((artist_w.get(a, 0.0) for a in _artists(t)), default=0.0)
        return w

    steps: list[list[dict[str, Any]]] = [[], [], [], []]  # unheard songs of heard albums, unheard albums, unheard artists, heard
    for t in tracks:
        if _liking(t) > 0:
            steps[3].append(t)
        elif _album(t) in albums:
            steps[0].append(t)
        elif _artists(t) & artists.keys():
            steps[1].append(t)
        else:
            steps[2].append(t)

    def drawn(pool: list[dict[str, Any]], step: int) -> list[dict[str, Any]]:
        """The pool in a weighted random order (each song's key is u^(1/w), highest first)."""
        return sorted(pool, key=lambda t: rng.random() ** (1.0 / weight(t, step + 1)), reverse=True)

    # A third of the mix for each step; a step that runs short leaves its places to the steps after it, then before it.
    orders = [drawn(pool, i) for i, pool in enumerate(steps[:3])]
    # Songs already heard come last, those rested longest first, only when the library has nothing new enough left.
    orders.append(sorted(steps[3], key=lambda t: (t.get("last_played") or "", rng.random())))
    per_album, per_artist = Counter(), Counter()
    chosen: list[list[dict[str, Any]]] = [[], [], [], []]
    taken: set[str] = set()

    def take(i: int, wanted: int, capped: bool = True) -> None:
        for t in orders[i]:
            if wanted <= 0:
                return
            owner = _owner(t)
            if t["path"] in taken or (capped and ((_album(t) and per_album[_album(t)] >= PER_ALBUM) or (owner and per_artist[owner] >= PER_ARTIST))):
                continue
            taken.add(t["path"])
            per_album[_album(t)] += 1
            per_artist[owner] += 1
            chosen[i].append(t)
            wanted -= 1

    for i in range(3):
        take(i, (size * (i + 1)) // 3 - sum(map(len, chosen)))
    for capped in (True, False):  # what is still missing, from any step, the unheard first; a small library past the caps
        for i in (0, 1, 2, 3):
            take(i, size - sum(map(len, chosen)), capped)
    return [t["path"] for part in chosen for t in _spread(part)]


def _spread(part: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same artist not twice in a row where another can come between, the drawn order kept otherwise."""
    left, out = list(part), []
    while left:
        i = next((k for k, t in enumerate(left) if not out or _owner(t) != _owner(out[-1])), 0)
        out.append(left.pop(i))
    return out
