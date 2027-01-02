"""How each Explorer folder shows (DL-5, Curo 7): its view (details or icons) and its sort, kept on the server per folder.

A folder without its own choice follows the choice for every folder ("*"), and one without that its built-in default. The view
panel's last row makes this folder's choice the one for every folder, or drops it to follow that one."""
from __future__ import annotations

import sqlite3

from . import db

VIEW, SORT = "explorer_view:", "explorer_sort:"
EVERY = "*"
VIEWS = ("list", "grid")
OWN = "own"  # the folder's own order (Modified, Added...), asked for by name


def _get(conn: sqlite3.Connection, key: str) -> str:
    return db.get_app_meta(conn, key) or ""


def shows(conn: sqlite3.Connection, key: str, view: str, sort: str, sorts: set[str]) -> dict[str, object]:
    """Keeps what was asked for this folder, then answers how it shows: {"view", "sort", "own"}. `view` is "" when nothing
    was picked (the page's own default applies); `sort` "" is the folder's own order."""
    if view in VIEWS and _get(conn, VIEW + key) != view:
        db.set_app_meta(conn, VIEW + key, view)
    if (sort == OWN or sort in sorts) and sort and _get(conn, SORT + key) != sort:
        db.set_app_meta(conn, SORT + key, sort)
    got_view = _get(conn, VIEW + key) or _get(conn, VIEW + EVERY)
    got_sort = _get(conn, SORT + key) or _get(conn, SORT + EVERY)
    return {"view": got_view if got_view in VIEWS else "", "sort": got_sort if got_sort in sorts else "",
            "own": bool(_get(conn, VIEW + key) or _get(conn, SORT + key))}


def _drop(conn: sqlite3.Connection, keys: list[str]) -> None:
    for key in keys:
        db.delete_app_meta(conn, key)


def everywhere(conn: sqlite3.Connection, key: str, view: str, sort: str) -> None:
    """This folder's view and sort become every folder's; the folders' own choices go."""
    _drop(conn, [k for k in db.app_meta_keys(conn, VIEW) + db.app_meta_keys(conn, SORT)])
    if view in VIEWS:
        db.set_app_meta(conn, VIEW + EVERY, view)
    db.set_app_meta(conn, SORT + EVERY, sort or OWN)


def follow(conn: sqlite3.Connection, key: str) -> None:
    """The folder drops its own choice and shows as every folder does."""
    if key != EVERY:
        _drop(conn, [VIEW + key, SORT + key])
