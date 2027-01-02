"""The app links of the sidebar: which show and in what order, chosen in Settings, Appearance, Sidebar.

Every app in the sidebar (István 2026-12-24): the sidebar lists every app whose module is on, each with its own colour (the spaces
are views of Home since 2026-12-26, not sidebar links); there is no "All apps" and no pinning. Settings, Appearance, Sidebar can hide an app or move it (`shown`). The separate web
apps (Curotrack and its players) are never here: the profile menu opens them. A link shows while its plugin, option or module is on.

The choice is one app_meta value (KEY), a JSON list of {"key", "shown"}; an app it does not name (a new one) shows, after the ones it
names. The choice of the pinning days (OLD_KEY, 2026-12-11 to 2026-12-24) is not read: its "off" meant "not pinned", not "hidden".
"""

from __future__ import annotations
from . import i18n

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from . import db

KEY = "sidebar_apps"
OLD_KEY = "sidebar_layout"


@dataclass(frozen=True)
class App:
    key: str
    name: str
    icon: str
    href: str
    module: str = ""  # shown only while this module is on
    tabs: tuple[str, ...] = ()  # the pages' active_tab values that light this link


APPS: tuple[App, ...] = (
    App("dashboard", i18n.N_("Home"), "home", "/", "curodav", tabs=("dashboard", "group")),  # a space is a view of Home
    App("calendar", "Calendar", "calendar", "/calendar/fourweek", "calendar", tabs=("calendar", "calendar_week")),
    App("tasks", i18n.N_("Tasks"), "check-square", "/tasks/open", "tasks", tabs=("tasks", "habits")),
    # Habits is a view of Tasks; while Tasks is off it has its own link, so it stays reachable (PL-1).
    App("habits", i18n.N_("Habits"), "repeat", "/habits", "habits", tabs=("habits",)),
    App("explorer", "Explorer", "folder", "/explorer", "explorer", tabs=("explorer",)),
    App("notebook", i18n.N_("Notebook"), "notebook", "/notebook", "notebook", ("notebook", "documents")),  # Documents is its view
    App("contacts", "Contacts", "address-book", "/contacts", "contacts", tabs=("contacts",)),
    App("finance", "Money", "wallet", "/finance/transactions", "finance", ("finance",)),
    App("university", i18n.N_("Academic"), "graduation-cap", "/academic", "academic", ("university",)),
    App("teaching", i18n.N_("Teaching"), "school", "/teaching", "teaching", ("teaching",)),
    # Curotrack (with Library and Movies inside, MG-9) and the players open from the profile menu (web_apps.py); their entries here light their own pages' tabs.
    App("plack", "Tracker", "list-checks", "/curotrack", "curotrack", ("plack", "library")),
    App("music", "Music", "music", "/sound", "curosound", ("music",)),
    App("curocast", "Feeds", "rss", "/curocast", "curocast", ("curocast",)),
    App("pictures", "Art", "image", "/pineart", "pineart", ("pictures",)),
)
BY_KEY = {a.key: a for a in APPS}
FIXED = ("dashboard",)  # Home always shows while curodav is on: the way back from anywhere
# The first order: the secretary first, then writing, then the rest (István 2026-12-24 mockup).
ORDER = ("dashboard", "calendar", "tasks", "habits", "notebook", "contacts", "finance", "university", "teaching", "explorer")
# Curotrack and its players stay out of the sidebar and All apps: they are opened from the profile
# menu (István 2026-12-24, "they remain in the avatar menu"). Their entries stay in APPS for the pages' own tabs.
WEB_APPS = ("plack", "music", "curocast", "pictures")
# Headings for a grouped list of the apps (GET /api/v1/apps); an app not named here goes under the last one.
GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (i18n.N_("Plan"), ("dashboard", "calendar", "tasks", "habits")),
    (i18n.N_("Write"), ("notebook",)),
    (i18n.N_("Life and study"), ("contacts", "finance", "university", "teaching", "explorer")),
)


MOVED_KEY = "academic_merged_teaching"  # academic_merge.MERGED_KEY, read with the choice in one query


def _teaching_classes(conn: sqlite3.Connection) -> bool:
    """Whether Teaching still holds classes of its own (not moved into Academic); one cheap query, no module import."""
    try:
        return conn.execute("SELECT 1 FROM module_records WHERE module = 'teaching' AND kind = 'course' LIMIT 1").fetchone() is not None
    except sqlite3.OperationalError:
        return False


def _meta(conn: sqlite3.Connection) -> dict[str, str]:
    """The sidebar's stored rows, Teaching's move and the chosen Tasks view, in one read (Q1: no extra query per page)."""
    from . import app_defaults

    keys = (KEY, MOVED_KEY, app_defaults.KEYS["tasks_view"])
    return {r[0]: r[1] for r in conn.execute("SELECT key, value FROM app_meta WHERE key IN (?, ?, ?)", keys)}


def _stored(conn: sqlite3.Connection, raw: str | None = None) -> list[dict[str, Any]]:
    try:
        value = json.loads((db.get_app_meta(conn, KEY) if raw is None else raw) or "[]")
    except ValueError:
        return []
    if not isinstance(value, list):
        return []
    return [v for v in value if isinstance(v, dict) and v.get("key") in BY_KEY]


def listed(app: App, enabled) -> bool:
    """Whether an app has a link: not a web app, its module on, and Habits only while Tasks (its home) is off (PL-1)."""
    return app.key not in WEB_APPS and (not app.module or enabled(app.module)) and not (app.key == "habits" and enabled("tasks"))


def _href(meta: dict[str, str], app: App) -> str:
    """The page a link opens, straight (Q7): Tasks' link is the view chosen in Settings > Defaults, not /tasks/open's redirect."""
    if app.key == "tasks":
        from . import app_defaults

        view = meta.get(app_defaults.KEYS["tasks_view"]) or ""
        return app_defaults.TASKS_VIEW_URLS[view if view in dict(app_defaults.TASKS_VIEWS) else app_defaults.TASKS_VIEWS[0][0]]
    return app.href


def layout(conn: sqlite3.Connection, enabled=lambda module: True) -> list[dict[str, Any]]:
    """Every app whose module is on, in the chosen order, each with `shown`."""
    seen: set[str] = set()
    out = []
    meta = _meta(conn)
    stored = _stored(conn, meta.get(KEY, ""))
    moved = bool(meta.get(MOVED_KEY)) or not _teaching_classes(conn)  # Teaching lives in Academic: its link leaves the sidebar (2026-12-25/26)
    for row in stored + [{"key": key, "shown": True} for key in ORDER] + [{"key": a.key, "shown": True} for a in APPS]:
        app = BY_KEY[row["key"]]
        if app.key in seen or not listed(app, enabled) or (moved and app.key == "teaching"):
            continue
        seen.add(app.key)
        out.append({"key": app.key, "name": app.name, "icon": app.icon, "href": _href(meta, app), "tabs": app.tabs,
                    "shown": bool(row.get("shown", True)) or app.key in FIXED, "fixed": app.key in FIXED})
    return out


def save(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keeps the order and the on/off of the apps named; unknown keys are dropped, Home stays on."""
    clean, seen = [], set()
    for row in rows:
        key = str((row or {}).get("key", ""))
        if key in BY_KEY and key not in seen:
            seen.add(key)
            clean.append({"key": key, "shown": bool(row.get("shown", True)) or key in FIXED})
    if not clean:
        raise ValueError("Nothing to save")
    db.set_app_meta(conn, KEY, json.dumps(clean))
    return clean


def reset(conn: sqlite3.Connection) -> None:
    db.set_app_meta(conn, KEY, "")


def grouped(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The apps of `layout` under the headings of "All apps"."""
    apps = rows
    out, placed = [], set()
    for i, (title, keys) in enumerate(GROUPS):
        last = i == len(GROUPS) - 1
        members = [r for r in apps if r["key"] in keys or (last and r["key"] not in placed and not any(r["key"] in k for _, k in GROUPS))]
        placed.update(r["key"] for r in members)
        if members:
            out.append({"title": title, "apps": sorted(members, key=lambda r: keys.index(r["key"]) if r["key"] in keys else len(keys))})
    return out
