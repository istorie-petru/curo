"""An entry's rating, one value however it is shown (audit 2026-12-31, István: "the rating more universal, simply different ways
that it's shown, and an easy way to grade by criteria").

`citations.score` (0 to 100) is the overall everyone reads: the lists, Home, the exports, the phone and desktop apps and the AI
connector. It is worked out by itself unless the user set it by hand:

- the weighted mean of the criteria graded for the entry (Story twice as heavy as Art), when any is;
- else, for a show tracked by season, the mean of its rated seasons;
- else it is the one rating given by hand.

Giving the overall by hand while something could work it out keeps it as given (`track_shows.score_by_hand`, a table first made
for shows, now any entry's) until "Back to automatic" or until it is taken away. The scale (5 stars, 10 points, 3 faces...) only
changes how the value is shown and typed (media.SCALES).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from . import media, media_db


def by_hand(conn: sqlite3.Connection, uid: str) -> bool:
    row = conn.execute("SELECT score_by_hand FROM track_shows WHERE citation_uid = ?", (uid,)).fetchone()
    return bool(row and row[0])


def set_by_hand(conn: sqlite3.Connection, uid: str, on: bool) -> None:
    conn.execute("INSERT INTO track_shows (citation_uid, score_by_hand) VALUES (?, ?) ON CONFLICT(citation_uid) DO UPDATE SET score_by_hand = excluded.score_by_hand",
                 (uid, 1 if on else 0))


def _criteria(conn: sqlite3.Connection, type_key: str) -> list[dict[str, Any]]:
    return media.criteria_for(media_db.list_rating_criteria(conn), type_key)


def automatic(conn: sqlite3.Connection, uid: str, type_key: str | None = None) -> tuple[float | None, str]:
    """What the entry's overall works out to, and from what: ("criteria" or "seasons"), or (None, "") when nothing gives one."""
    if type_key is None:
        row = conn.execute("SELECT type FROM citations WHERE uid = ?", (uid,)).fetchone()
        type_key = (row[0] if row else "") or ""
    graded = media.overall(None, _criteria(conn, type_key), media_db.citation_ratings(conn, uid))
    if graded is not None:
        return round(graded, 2), "criteria"
    rated = [r[0] for r in conn.execute("SELECT score FROM track_seasons WHERE citation_uid = ? AND kind = 'season' AND score IS NOT NULL", (uid,))]
    if rated:
        return round(sum(rated) / len(rated), 2), "seasons"
    return None, ""


def settle(conn: sqlite3.Connection, uid: str) -> None:
    """After criteria or seasons changed: the overall follows them, unless it was set by hand."""
    if by_hand(conn, uid):
        conn.commit()
        return
    value, source = automatic(conn, uid)
    if source:
        media_db.set_tracking(conn, uid, {"score": value})  # commits
    else:
        conn.commit()


def give(conn: sqlite3.Connection, uid: str, score: float | None) -> None:
    """The overall given by hand (0 to 100), or taken away (None): taken away, what the criteria or seasons work out comes back."""
    value, source = automatic(conn, uid)
    if score is None:
        set_by_hand(conn, uid, False)
        media_db.set_tracking(conn, uid, {"score": value if source else None})
        return
    set_by_hand(conn, uid, bool(source))
    media_db.set_tracking(conn, uid, {"score": score})


def back_to_automatic(conn: sqlite3.Connection, uid: str) -> None:
    set_by_hand(conn, uid, False)
    settle(conn, uid)


def describe(conn: sqlite3.Connection, uid: str, entry: dict[str, Any]) -> dict[str, Any]:
    """The rating as the API gives it, in the user's scale: the overall, whether it was set by hand, what it would work out to and
    from what, and the criteria of the entry's kind with their weights and grades."""
    scale = media_db.rating_scale(conn)
    label, top, step = media.SCALES.get(scale, media.SCALES[media.DEFAULT_SCALE])
    type_key = entry.get("type") or ""
    values = media_db.citation_ratings(conn, uid)
    auto, source = automatic(conn, uid, type_key)
    hand = by_hand(conn, uid) and bool(source)
    overall = media.to_scale(entry.get("score"), scale)
    return {"scale": {"key": scale, "label": label, "top": top, "step": step},
            "rating": overall, "overall": overall, "by_hand": hand, "automatic": media.to_scale(auto, scale), "source": source if not hand else "hand" if overall is not None else "",
            "criteria": [{"uid": c["uid"], "name": c["name"], "weight": c["weight"], "value": media.to_scale(values.get(c["uid"]), scale)}
                         for c in _criteria(conn, type_key)]}


def migrate(conn: sqlite3.Connection) -> None:
    """Once (Curotrack migration 7): every entry graded by criteria stores what they add up to as its overall, as it was shown."""
    criteria = media_db.list_rating_criteria(conn)
    graded = [r[0] for r in conn.execute("SELECT DISTINCT citation_uid FROM citation_ratings")]
    for uid in graded:
        row = conn.execute("SELECT type, score FROM citations WHERE uid = ?", (uid,)).fetchone()
        if row is None:
            continue
        value = media.overall(None, media.criteria_for(criteria, row[0] or ""), media_db.citation_ratings(conn, uid))
        if value is not None:
            conn.execute("UPDATE citations SET score = ? WHERE uid = ?", (round(value, 2), uid))
