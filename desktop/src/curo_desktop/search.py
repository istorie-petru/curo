"""Search for GNOME's Activities overview (org.gnome.Shell.SearchProvider2, served by the background service): open tasks,
events, notes and songs, from what this computer keeps, so it answers offline and at once. Every word must match (case and
accents ignored); titles that start with the words come first. Each kind can be turned off in Settings (config.search).
"""

from __future__ import annotations

import os
import sqlite3
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from . import config, paths

KINDS = ("tasks", "events", "notes", "songs")
LIMIT = 5  # per kind: GNOME shows a few rows per app
NOTES_SEEN = 5000  # a Notes folder bigger than this is read only this far (newest first)


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text or "") if not unicodedata.combining(c)).casefold()


def _hit(words: list[str], *fields: str) -> int:
    """0 when not every word is in the fields; else a rank, lower is better."""
    text = fold(" ".join(f for f in fields if f))
    if not all(w in text for w in words):
        return 0
    first = fold(fields[0] or "")
    return 1 if first.startswith(words[0]) else 2 if words[0] in first else 3


def _when(text: str) -> str:
    try:
        d = date.fromisoformat((text or "")[:10])
    except ValueError:
        return ""
    return d.strftime("%-d %b") + (f", {text[11:16]}" if len(text) > 15 and text[11:16] != "00:00" else "")


def tasks(words: list[str]) -> list[dict[str, Any]]:
    from .cache import Cache

    out = []
    for t in Cache().items("tasks"):
        if t.get("status") == "done":
            continue
        r = _hit(words, t.get("title", ""), t.get("notes", ""), " ".join(t.get("tags") or []))
        if r:
            out.append({"id": f"task:{t['uid']}", "name": t.get("title", ""), "description": _when(t.get("due_at") or ""),
                        "icon": "object-select-symbolic", "rank": r})
    return out


def events(words: list[str]) -> list[dict[str, Any]]:
    from .cache import Cache

    today = date.today().isoformat()
    out = []
    for e in Cache().items("events"):
        if (e.get("end_at") or e.get("start_at") or "")[:10] < today:
            continue  # past events are not what one looks for here
        r = _hit(words, e.get("title", ""), e.get("location", ""), e.get("notes", ""))
        if r:
            out.append({"id": f"event:{e['uid']}", "name": e.get("title", ""), "description": _when(e.get("start_at") or ""),
                        "icon": "x-office-calendar-symbolic", "rank": r, "at": e.get("start_at") or ""})
    out.sort(key=lambda x: (x["rank"], x["at"]))
    return out


def notes(words: list[str]) -> list[dict[str, Any]]:
    """Markdown files in the synced Notes folder: their names, then their first lines."""
    from .files import folders

    root = folders.local_path("notes")
    if not root.is_dir():
        return []
    found: list[tuple[float, Path]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            if name.endswith(".md") and not name.startswith(".") and ".sync-conflict-" not in name:
                p = Path(dirpath) / name
                try:
                    found.append((p.stat().st_mtime, p))
                except OSError:
                    pass
    found.sort(reverse=True)
    out = []
    for _mtime, p in found[:NOTES_SEEN]:
        title = p.stem
        r = _hit(words, title, str(p.parent.relative_to(root)))
        head = ""
        if not r:
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    head = f.read(2000)
            except OSError:
                continue
            r = _hit(words, title, head) and 4
        if r:
            out.append({"id": f"note:{p}", "name": title, "description": str(p.parent.relative_to(root)).replace(".", "") or "Notes",
                        "icon": "text-x-generic-symbolic", "rank": r})
    return out


def songs(words: list[str]) -> list[dict[str, Any]]:
    db = paths.data_dir() / "sound.sqlite"
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
    try:
        rows = con.execute("SELECT key, title, artist, album FROM tracks WHERE path != ''").fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()
    out = []
    for key, title, artist, album in rows:
        r = _hit(words, title or "", artist or "", album or "")
        if r:
            out.append({"id": f"song:{key}", "name": title or os.path.basename(key), "description": " · ".join(x for x in (artist, album) if x),
                        "icon": "audio-x-generic-symbolic", "rank": r})
    return out


FINDERS = {"tasks": tasks, "events": events, "notes": notes, "songs": songs}


def find(terms: list[str], cfg: config.Config | None = None) -> list[dict[str, Any]]:
    """Results for GNOME's overview, best first, at most LIMIT of each kind."""
    cfg = cfg or config.load()
    words = [fold(t) for t in terms if t.strip()]
    if not words or sum(len(w) for w in words) < 2:
        return []
    out = []
    for kind in KINDS:
        if not cfg.search.get(kind, True):
            continue
        try:
            hits = FINDERS[kind](words)
        except Exception:  # noqa: BLE001  one part failing never empties the rest
            continue
        out += sorted(hits, key=lambda h: h["rank"])[:LIMIT]
    return out
