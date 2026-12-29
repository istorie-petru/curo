"""Curotrack's people with a picture of their own (István 2026-12-27): an author, artist, studio, director or any creator of a
book, comic, manga, anime, film, series, game or podcast, as Curosound's artists have theirs ("one artist face everywhere").

A person is their name as the entries write it (case aside), so one picture shows wherever the name stands: the people pages,
the Authors shelf, search and the apps (`people_pictures` in the library names who has one and when it changed). Without one, the
web crops a face from the person's best cover, as before. Pictures live in Curotrack's own database (track_people), at most
1200 pixels; a size asks for a smaller JPEG.

canon: 7. Library, reader and Curotrack
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone

from ... import images, uploads

MAX_SIDE = 1200
MAX_BYTES = 10 * 1024 * 1024


def _name(name: str) -> str:
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("A person needs a name")
    if len(name) > 300:
        raise ValueError("That name is too long")
    return name


def pictures(conn: sqlite3.Connection) -> dict[str, str]:
    """Every person with a picture of their own, with the time it was set (to tell apps and browsers it changed)."""
    return {r[0]: r[1] for r in conn.execute("SELECT name, picture_at FROM track_people ORDER BY name COLLATE NOCASE")}


def _row(conn: sqlite3.Connection, name: str) -> tuple[bytes, str]:
    row = conn.execute("SELECT picture, picture_at FROM track_people WHERE name = ?", (_name(name),)).fetchone()
    if row is None:
        raise KeyError(name)
    return row[0], row[1]


def picture(conn: sqlite3.Connection, name: str, size: int = 0) -> bytes:
    """The person's picture as kept (a JPEG); with a size, scaled to fit it (64 to 1200 pixels)."""
    data, _ = _row(conn, name)
    if not size:
        return data
    try:
        return images.render(data, max(64, min(size, MAX_SIDE)), "jpeg", 84, draft=True)
    except Exception:
        return data


def etag(conn: sqlite3.Connection, name: str, size: int = 0) -> str | None:
    """The picture's validator from its name, time and the size asked: a browser that has it gets a 304, nothing scaled."""
    try:
        row = conn.execute("SELECT picture_at, length(picture) FROM track_people WHERE name = ?", (_name(name),)).fetchone()
    except ValueError:
        return None
    if row is None:
        return None
    return '"' + hashlib.sha1(f"{name.casefold()}|{row[0]}|{row[1]}|{size}".encode()).hexdigest()[:20] + '"'


def set_picture(conn: sqlite3.Connection, name: str, data: bytes | None) -> dict[str, object]:
    """Keeps the picture (square, from the crop editor) as a JPEG of at most 1200 pixels; no data removes it."""
    name = _name(name)
    if not data:
        conn.execute("DELETE FROM track_people WHERE name = ?", (name,))
        conn.commit()
        return {"name": name, "picture": ""}
    if len(data) > MAX_BYTES:
        raise ValueError(uploads.too_large())
    try:
        kept = images.render(data, MAX_SIDE, "jpeg", 90)
    except Exception:
        raise ValueError("That file is not a picture Curodesk can read") from None
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    # One row per person whatever the case: the name kept is the one last given.
    conn.execute("DELETE FROM track_people WHERE name = ?", (name,))
    conn.execute("INSERT INTO track_people (name, picture, picture_at) VALUES (?, ?, ?)", (name, kept, now))
    conn.commit()
    return {"name": name, "picture": now}


def follow(conn: sqlite3.Connection, names: list[str], into: str) -> None:
    """After authors are merged into `into`: when it has no picture, it takes the first merged name's. The merged names keep
    theirs, so an Undo of the merge finds every picture where it was."""
    if conn.execute("SELECT 1 FROM track_people WHERE name = ?", (into,)).fetchone():
        return
    for name in names:
        row = conn.execute("SELECT picture FROM track_people WHERE name = ?", (name,)).fetchone()
        if row:
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            conn.execute("INSERT INTO track_people (name, picture, picture_at) VALUES (?, ?, ?)", (into, row[0], now))
            conn.commit()
            return
