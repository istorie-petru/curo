"""Curotrack and its players (Curoread, Curofinn, Curosound, Curocast) and Pineart: where each opens (a path under Curo's
one address; no host name of its own, D31), whether the profile menu links to it and whether it is switched on. Kept in
app_meta and cached, since every request reads it.
"""

from __future__ import annotations

import json
from typing import Any

from . import db, modules

KEY = "web_apps"
# (key, title, icon, what it does, the module it follows)
# The key is the page's address (/<key>); "plack" and "sound" keep their old addresses so links and phone apps keep working.
APPS = (("plack", "Tracker", "list-checks", "The lists of what you read, watch, hear and play", "curotrack"),
        ("curoread", "Library", "book-open", "Books, comics and manga", "curoread"),
        ("curofinn", "Movies", "film", "Anime, films and series", "curofinn"),
        ("sound", "Music", "music", "Your music", "curosound"),
        ("curocast", "Feeds", "rss", "Feeds and articles", "curocast"),
        ("pineart", "Art", "image", "Pictures, photos, boards and collections", "pineart"))
SETTINGS = ("plack", "curoread", "curofinn", "sound", "curocast", "pineart")  # the ones with a settings page of their own
# Where each app's page is. The keys stay the ones stored in Curodav's web_apps setting ("plack", "sound"), so an imported
# database keeps its addresses; only the pages moved.
PATHS = {"plack": "/curotrack", "sound": "/sound"}
# Library and Movies are parts of Tracker's page since Curo 7 (MG-9): no page or profile menu link of their own, a settings view
# kept for their reader, folder, online sources and phone app. Whether they are on is Tracker's option (Settings > Plugins).
PARTS = {"curoread": "plack", "curofinn": "plack"}


def path(key: str) -> str:
    key = PARTS.get(key, key)
    return PATHS.get(key, f"/{key}")


def key_of(first_segment: str) -> str | None:
    """The app whose page starts with /first_segment, or None."""
    for key, *_ in APPS:
        if key not in PARTS and path(key) == f"/{first_segment}":
            return key
    return None


_cache: dict[str, dict[str, Any]] = {}


def read(conn) -> dict[str, Any]:
    try:
        kept = json.loads(db.get_app_meta(conn, KEY) or "{}")
    except ValueError:
        kept = {}
    return {"apps": kept.get("apps") or {}}


def config(db_path) -> dict[str, Any]:
    key = str(db_path)
    if key not in _cache:
        with db.connect(db_path, reuse_schema=True) as conn:
            _cache[key] = read(conn)
    return _cache[key]


def _store(conn, db_path, key: str, **changes: Any) -> None:
    if key not in {k for k, *_ in APPS}:
        raise KeyError(key)
    apps = read(conn)["apps"]
    apps[key] = {**(apps.get(key) or {}), **changes}
    db.set_app_meta(conn, KEY, json.dumps({"apps": apps}))
    _cache.pop(str(db_path), None)


def set_menu(conn, db_path, key: str, on: bool) -> None:
    _store(conn, db_path, key, menu=on)


def set_on(conn, db_path, key: str, on: bool) -> None:
    _store(conn, db_path, key, off=not on)


def is_on(db_path, key: str) -> bool:
    if key in PARTS:  # a part has no switch of its own here; an "off" kept from before Curo 7 is Tracker's option now (MG-9)
        return True
    return not (config(db_path)["apps"].get(key) or {}).get("off")


def shown_keys() -> list[str]:
    """The apps whose module is on, in their order: the views of Settings > Web apps."""
    return [key for key, *_, module in APPS if modules.is_enabled(module)]


def listed(db_path) -> list[dict[str, Any]]:
    """The apps whose module is on, with their page. A deactivated app has no profile menu link."""
    kept = config(db_path)["apps"]
    return [{"key": key, "title": title, "icon": icon, "description": what, "url": path(key), "part_of": PARTS.get(key, ""),
             "menu": key not in PARTS and bool((kept.get(key) or {}).get("menu", True)) and is_on(db_path, key),
             "linked": bool((kept.get(key) or {}).get("menu", True)), "on": is_on(db_path, key)}
            for key, title, icon, what, module in APPS if modules.is_enabled(module)]
