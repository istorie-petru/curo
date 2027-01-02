"""Curo's plugins: what is shown. Curo itself is an empty shell; every part of it, the secretary (curodav) included, is a plugin that
can be switched off. When all are off, Curo is empty (István 2026-12-25).

A plugin decides what is VISIBLE and what answers: its sidebar links, its pages, its settings, and since Curo 7 (PL-3, István
2027-01-02) its part of the API (API_PARTS) and its MCP tools, which answer 404 and are not listed while it is off. Its data stays where
it is and is there again when it comes back on ("plugins are all about what is visible, not what exists"). The shell's own API (sign-in,
server, plugins, search, spaces and tags, notifications, files and device sync, backups) always answers; /api/v1/server tells the phone
and desktop apps which plugins are on, so they leave alone what is off.

A plugin can need another (`needs`): Curosound and Curocast need Curotrack, which keeps the lists they report to (Library and
Movies, once players of their own, are Curotrack's options since Curo 7, MG-9), and Curodemic and Documents need Curonotes, which holds every note. A plugin cannot be turned on while what it needs is off, and a plugin that others need
cannot be turned off while they are on; the refusal names them (`Refused`).

Underneath, the app still has its older modules (notebook, library, finance, academic, teaching, texign) and the code asks
`modules.is_enabled(<module>)`. A plugin switches its modules on (`modules`), so one module can serve two plugins: the notebook is
on while Curonotes or Curodemic is. `modules.enabled_keys()` reads the answer from here.

The choice is one app_meta value (KEY), JSON {"on": [plugin keys], "off": [option keys]}. A database that has none yet (a new one, or
one brought over from Curodav) starts from what its old module switches said (`_from_modules`), so nothing it used disappears.
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass

KEY = "curo_plugins"


@dataclass(frozen=True)
class Option:
    """A part of a plugin that can be hidden on its own (curodav's Tasks, Calendar, Explorer, Habits and Contacts; Curodemic's Academic,
    Notebook and citation system). `modules` are the older modules it switches on while it shows."""
    key: str
    name: str
    description: str
    icon: str = "circle"
    modules: tuple[str, ...] = ()


@dataclass(frozen=True)
class Plugin:
    key: str
    name: str
    description: str
    icon: str
    needs: tuple[str, ...] = ()
    modules: tuple[str, ...] = ()  # the older modules it switches on
    options: tuple[Option, ...] = ()
    default_on: bool = False  # on in a brand new Curo
    # The options are extras (Curotrack's Library and Movies): the plugin shows without any of them, and switching the last one off
    # leaves it on. Otherwise they are its parts (curodav, Curodemic), and the plugin is on while one of them is.
    extras: bool = False


PLUGINS: tuple[Plugin, ...] = (
    Plugin("curodav", "Secretary", "Home, calendar, tasks and Explorer", "calendar-check",
           options=(Option("tasks", "Tasks", "Your tasks, as a list or a board", "check-square"),
                    Option("calendar", "Calendar", "Events, the week plan and time allocations", "calendar"),
                    Option("explorer", "Explorer", "Your files and folders", "folder"),
                    Option("habits", "Habits", "Habits beside your tasks", "repeat"), Option("contacts", "Contacts", "People and organisations", "address-book")),
           default_on=True),
    Plugin("curonotes", "Notes", "Quick notes and the journal", "notebook-pen", modules=("notebook",), default_on=True),
    Plugin("curodemic", "Scholar", "Lecture notes, articles, sources, citations and highlights; university and teaching", "graduation-cap",
           needs=("curonotes",),  # every note is Curonotes' (MG-2): a lecture note opens in Curodemic's full editor
           options=(Option("academic", "Academic", "University and teaching: courses, timetable, school years", "graduation-cap", ("academic", "teaching")),
                    Option("lecture_notes", "Notebook", "Lecture notes and articles in the full editor", "notebook", ("notebook",)),
                    Option("citations", "Citation system", "Sources, entries, citations and highlights", "quote"))),
    Plugin("documents", "Documents", "Documents, worksheets and their PDFs", "file-text", needs=("curonotes",), modules=("notebook", "texign")),
    Plugin("purse", "Money", "Accounts, transactions and spending limits", "wallet", modules=("finance",)),
    # Library and Movies were web apps of their own until Curo 7 (MG-9, István 2026-12-31 "Tracker takes them in"): now they are
    # Tracker's options, whose entries read in the reader or play from Tracker's page while they are on. Their keys stay, so the
    # code and the phones that ask plugins.is_on("curoread") keep their answer.
    Plugin("curotrack", "Tracker", "The lists of what you read, watch, listen to and play", "list-checks", modules=("library",),
           options=(Option("curoread", "Library", "Books, comics and manga read in the reader", "book-open"),
                    Option("curofinn", "Movies", "Anime, films and series played on the web", "film")),
           extras=True),
    Plugin("curosound", "Music", "Your music, with the player", "music"),  # stands alone since Curo 7 (MG-10)
    # Curogame is gone (István 2026-12-27, D35): games are not played in Curo, only tracked, so they live in Curotrack alone.
    Plugin("curocast", "Feeds", "Feeds, articles and podcasts", "rss", needs=("curotrack",), modules=("feeds",)),
    # Pineart came back as a plugin (István 2026-12-26 16:14, D25): for one person, on Curo's sign-in, with photos and collections.
    Plugin("pineart", "Art", "Pictures you collect and photos you keep: a feed, boards and collections", "image", modules=("pineart",)),
)
BY_KEY = {p.key: p for p in PLUGINS}
# The pages each part owns, by the plugin, option or module that shows them: a browser asking for one while it is hidden gets
# "not found". The shell's own pages (sign-in, Settings, search, notifications) and the API are nobody's.
PAGES: tuple[tuple[str, str], ...] = (
    ("/calendar", "calendar"), ("/tasks", "tasks"), ("/explorer", "explorer"), ("/projects", "tasks"), ("/quick", "curodav"), ("/spaces", "curodav"),
    ("/habits", "habits"), ("/contacts", "contacts"),
    ("/notebook/sources", "citations"), ("/notebook/glossary", "citations"),  # sources and entries are Curodemic's citation system,
    ("/notebook/highlights", "citations"),  # and so are highlights; the readers highlight without it (highlights.py)
    ("/notebook", "notebook"), ("/documents", "texign"), ("/university", "academic"), ("/academic", "academic"), ("/teaching", "teaching"),
    ("/finance", "finance"),
    ("/curotrack", "curotrack"), ("/library", "library"), ("/plack", "library"), ("/opds", "library"),
    ("/curoread", "curotrack"), ("/curofinn", "curotrack"), ("/curogame", "curotrack"), ("/sound", "curosound"), ("/music", "curosound"),
    ("/curocast", "curocast"), ("/feeds", "curocast"), ("/pineart", "pineart"),
)
OPTIONS = {o.key: p.key for p in PLUGINS for o in p.options}  # option key -> its plugin


@dataclass(frozen=True)
class Address:
    """An app's other ways in (István 2026-12-31: "multiple entrances"): its part's name today (/feeds), the names it had (/plack),
    each leading to the one page it opens on. A name may carry a view of its own after # ("/podcasts#/podcasts").

    `hashed` apps are one-page apps: their own views live after # (/curocast#/links), and every one of their addresses also takes
    the view without it, as a path (/feeds/links and /curocast/links open /curocast#/links): the # is never needed, never wrong.
    The others are ordinary pages: /money/accounts opens `base` + /accounts."""
    page: str
    names: tuple[str, ...]
    hashed: bool = True
    base: str = ""  # where a path app's /<name>/<rest> leads; its page when empty


ADDRESSES: tuple[Address, ...] = (
    Address("/", ("/secretary", "/curodav"), hashed=False, base="/"),
    Address("/notebook", ("/notes", "/curonotes"), hashed=False),
    Address("/academic", ("/scholar", "/curodemic"), hashed=False),
    Address("/finance/transactions", ("/money", "/purse"), hashed=False, base="/finance"),
    # Library's and Movies' addresses lead to Tracker, which holds them since Curo 7 (MG-9).
    Address("/curotrack", ("/tracker", "/plack", "/curoread", "/library", "/read", "/books", "/curofinn", "/movies", "/films", "/curonime")),
    Address("/sound", ("/music", "/curosound")),
    Address("/curocast", ("/feeds", "/podcasts#/podcasts")),
    Address("/pineart", ("/art", "/pictures")),
)
# Every other name is shown by what shows its app: a name of a part that is off answers "not found" too.
PAGES += tuple((name.split("#")[0], key) for a in ADDRESSES for name in a.names
               if (key := next((k for prefix, k in PAGES if a.page == prefix or a.page.startswith(prefix + "/")), None))
               and not any(name.split("#")[0] == prefix for prefix, _ in PAGES))
OPTION = {o.key: o for p in PLUGINS for o in p.options}
# The Plugins page in labelled groups (István 2026-12-26 13:20): a label is a heading, not a switch; under it, the parts and plugins
# it gathers, each with its own switch. A plugin made of parts (curodav, Curodemic) is on while one of its parts is.
GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Secretary", ("tasks", "calendar", "explorer", "habits", "contacts", "curonotes")),
    ("Scholar", ("academic", "documents", "lecture_notes", "citations")),
    ("Tracker", ("curotrack", "curoread", "curofinn", "curosound", "curocast")),
    ("More", ("purse", "pineart")),
)
ROW_NAMES = {"curonotes": "Notes", "curotrack": "Tracker"}  # a plugin's name in its group's list, where the label says the rest


class Refused(ValueError):
    """A switch that would leave a plugin without what it needs."""


_state: dict[str, set[str]] = {"on": set(), "off": set()}
_loaded = False


def plugins_for(old: set[str]) -> set[str]:
    """The plugins that show what Curodav's modules `old` showed (its Settings switches, or CC_MODULES)."""
    on: set[str] = set()
    if old & {"notebook", "academic", "university", "teaching"}:
        on |= {"curonotes", "curodemic"}  # the old Notebook held lecture notes and citations as well as quick notes
    if "texign" in old:
        on.add("documents")
    if "finance" in old:
        on.add("purse")
    if "library" in old:  # the old Library was Curotrack and Sound together: every part of it comes over (Library and Movies are
        on |= {"curotrack", "curosound"}  # Curotrack's options, on with it)
    if "pineart" in old or "feeds" in old:  # Feeds lived in Pineart at the end; its articles are Curocast's now
        on |= {"curotrack", "curocast"}
    if "pineart" in old:  # and Pineart itself is a plugin again (D25)
        on.add("pineart")
    return on


def _from_modules(conn: sqlite3.Connection) -> dict[str, set[str]]:
    """The first choice of a database without one: the defaults, plus every plugin whose old module was on in Curodav."""
    row = conn.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone()
    old = {k for k in ((row[0] if row else "") or "").split(",") if k}
    return {"on": {p.key for p in PLUGINS if p.default_on} | plugins_for(old), "off": set()}


# The choice's version: 2 since Curo 7, when Library and Movies (curoread, curofinn) became Curotrack's options (MG-9).
VERSION = 2
_BECAME_OPTIONS = ("curoread", "curofinn")


def _upgraded(raw: dict) -> dict[str, set[str]]:
    """A choice kept before version 2 named Library and Movies among the plugins that were on: each that was not on is an option
    that is off now, so nothing hidden before shows by itself."""
    on = set(raw.get("on", []))
    off = {k for k in raw.get("off", []) if k in OPTIONS}
    if raw.get("v", 1) < 2:
        shown = set(on)
        if "library" in {k.strip() for k in os.environ.get("CC_MODULES", "").split(",")}:  # the server forced them on then
            shown |= set(_BECAME_OPTIONS)
        off |= {k for k in _BECAME_OPTIONS if k not in shown}
    return {"on": {k for k in on if k in BY_KEY}, "off": off}


def load(conn: sqlite3.Connection) -> None:
    """Reads the choice at start (or works it out once from the old module switches and keeps it)."""
    global _loaded
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (KEY,)).fetchone()
    state = None
    if row and row[0]:
        try:
            raw = json.loads(row[0])
            state = _upgraded(raw)
            if raw.get("v", 1) < VERSION:
                _save(conn, state)
        except (ValueError, AttributeError):
            state = None
    if state is None:
        state = _from_modules(conn)
        _save(conn, state)
    _state["on"], _state["off"] = state["on"], state["off"]
    _loaded = True


def _save(conn: sqlite3.Connection, state: dict[str, set[str]]) -> None:
    value = json.dumps({"v": VERSION, "on": sorted(state["on"]), "off": sorted(state["off"])})
    conn.execute("INSERT INTO app_meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (KEY, value))
    conn.commit()


def forced() -> set[str]:
    """CURO_PLUGINS (comma separated) forces plugins on, with what they need: for previews and tests, never stored. Modules forced by
    CC_MODULES force the plugins that show them, so a test that turns the Library on sees its players."""
    keys = {k.strip() for k in os.environ.get("CC_PLUGINS", "").split(",") if k.strip() in BY_KEY}
    keys |= plugins_for({k.strip() for k in os.environ.get("CC_MODULES", "").split(",") if k.strip()})
    return _with_needs(keys)


def _with_needs(keys: set[str]) -> set[str]:
    out = set(keys)
    for key in keys:
        out |= _with_needs(set(BY_KEY[key].needs))
    return out


def on_keys() -> set[str]:
    """The plugins that are on. A stored plugin whose need is off counts as off (a hand-edited value cannot show a player alone)."""
    chosen = _state["on"] | forced()
    return {k for k in chosen if all(n in chosen for n in BY_KEY[k].needs)}


def is_on(key: str) -> bool:
    if key in OPTIONS:
        return OPTIONS[key] in on_keys() and key not in _state["off"]
    return key in on_keys()


def module_keys() -> set[str]:
    """The older modules the plugins that are on switch on, with the plugin and option keys themselves (sidebar links name those)."""
    on = on_keys()
    shown = {o for o, p in OPTIONS.items() if p in on and o not in _state["off"]}
    out = set(on) | shown
    for key in on:
        out |= set(BY_KEY[key].modules)
    for key in shown:
        out |= set(OPTION[key].modules)
    return out


def dependents(key: str) -> list[str]:
    """The plugins that are on and need this one."""
    on = on_keys()
    return [p.key for p in PLUGINS if key in p.needs and p.key in on]


def missing(key: str) -> list[str]:
    """What this plugin needs that is off."""
    on = on_keys()
    return [n for n in BY_KEY[key].needs if n not in on]


def option_forced(key: str) -> bool:
    """An option whose older module the server's settings force on (CC_MODULES) is held on: its page shows whatever the switch says,
    so Settings, Plugins says Always on and the switch refuses (PL-3)."""
    from .. import modules

    return bool(set(OPTION[key].modules) & modules.forced_keys())


def switch(conn: sqlite3.Connection, key: str, on: bool) -> str:
    """Turns a plugin or an option on or off for good, and answers what else changed with it ("" when nothing did).

    A plugin comes on with what it needs, and goes off with what needs it: asking someone to switch five players off one by one
    before Curotrack (Curodav's way with modules) only made them work for the same result. Refused only when the server forces
    the plugin, or one that must go with it, on (CURO_PLUGINS)."""
    if key in OPTIONS:
        owner = BY_KEY[OPTIONS[key]]
        parts = {o.key for o in owner.options}
        note = ""
        if on:
            if owner.key not in on_keys():
                if owner.extras:  # an extra comes on with its plugin, which shows the rest of itself as before
                    note = f"{owner.name} is on too: {OPTION[key].name} is part of it."
                else:  # the plugin comes on showing only this part
                    _state["off"].update(parts - {key})
                _state["on"].update([owner.key, *missing(owner.key)])
            _state["off"].discard(key)
        else:
            if option_forced(key):
                raise Refused(f"{OPTION[key].name} is kept on by this server's settings (CC_MODULES).")
            _state["off"].add(key)
            if not owner.extras and parts <= _state["off"] and owner.key not in forced():  # its last part went: the plugin is off
                _state["on"].discard(owner.key)
        _save(conn, _state)
        return note
    if key not in BY_KEY:
        raise KeyError(key)
    note = ""
    if on:
        lacking = missing(key)
        _state["on"].update([key, *lacking])
        if lacking:
            note = f"{_names(lacking)} {'is' if len(lacking) == 1 else 'are'} on too: {BY_KEY[key].name} needs {'it' if len(lacking) == 1 else 'them'}."
    else:
        users = dependents(key)
        stuck = [k for k in [key, *users] if k in forced()]
        if stuck:
            raise Refused(f"{_names(stuck)} {'is' if len(stuck) == 1 else 'are'} kept on by this server's settings (CURO_PLUGINS).")
        _state["on"].difference_update([key, *users])
        if users:
            note = f"{_names(users)} {'is' if len(users) == 1 else 'are'} off too: {'it needs' if len(users) == 1 else 'they need'} {BY_KEY[key].name}."
    _save(conn, _state)
    return note


def _names(keys: list[str]) -> str:
    names = [BY_KEY[k].name for k in keys]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def page_owner(path: str) -> str | None:
    """The plugin, option or module that shows this page, or None for the shell's own."""
    for prefix, key in PAGES:
        if path == prefix or path.startswith(prefix + "/"):
            return key
    return None


# The page a plugin opens on, for Home while the secretary is off.
FRONT = {"curonotes": "/notebook", "curodemic": "/academic", "documents": "/documents", "purse": "/finance/transactions",
         "curotrack": "/curotrack", "curosound": "/sound",
         "curocast": "/curocast"}


def first_page() -> str | None:
    """The front page of the first plugin that is on (in the Plugins page's order), None when nothing is."""
    on = on_keys()
    return next((FRONT[p.key] for p in PLUGINS if p.key in on and p.key in FRONT), None)


def owner_name(path: str) -> str:
    """The name, on the Plugins page, of the switch that shows this page ("" for the shell's own): a hidden page says what is off (PL-2)."""
    return owner_name_of(page_owner(path))


def owner_name_of(key: str | None) -> str:
    """The name, on the Plugins page, of the switch for a plugin, option or older module key ("" for the shell's own)."""
    if key is None:
        return ""
    if key in OPTION:
        return OPTION[key].name
    if key in BY_KEY:
        return ROW_NAMES.get(key, BY_KEY[key].name)
    for o in OPTION.values():  # an older module: the option or the plugin that switches it on
        if key in o.modules:
            return o.name
    for p in PLUGINS:
        if key in p.modules:
            return ROW_NAMES.get(p.key, p.name)
    return ""


# The API's parts by the plugin, option or module that answers for them (PL-3); None is the shell's own, longest address first wins.
# /api/v1/files stays the shell's: it is the storage the notes' desktop and phone sync read, beside the Explorer's pages.
API_PARTS: tuple[tuple[str, str | None], ...] = (
    ("/api/v1/tasks", "tasks"), ("/api/v1/events", "calendar"), ("/api/v1/time-allocations", "calendar"), ("/api/v1/time-blocks", "calendar"),
    ("/api/v1/habits", "habits"), ("/api/v1/contacts", "contacts"),
    ("/api/v1/notes", "notebook"), ("/api/v1/note-versions", "notebook"), ("/api/v1/notebook", "notebook"),
    ("/api/v1/notebook/sources", "citations"), ("/api/v1/notebook/entries", "citations"), ("/api/v1/citations", "citations"),
    ("/api/v1/sources", "citations"), ("/api/v1/entries", "citations"), ("/api/v1/entry-kinds", "citations"), ("/api/v1/entry-subjects", "citations"),
    ("/api/v1/documents", "texign"), ("/api/v1/university", "academic"), ("/api/v1/teaching", "teaching"), ("/api/v1/finance", "finance"),
    ("/api/v1/media", "curotrack"), ("/api/v1/library", "curotrack"), ("/api/v1/media/now", None),
    ("/api/v1/media/music", "curosound"), ("/api/v1/media/art", "pineart"),
    ("/api/v1/feeds", "curocast"), ("/api/v1/links", "curocast"),
)
_API_LONGEST = sorted(API_PARTS, key=lambda part: -len(part[0]))


def api_owner(path: str) -> str | None:
    """The plugin, option or module that answers for this API address, or None for the shell's own."""
    return next((key for prefix, key in _API_LONGEST if path == prefix or path.startswith(prefix + "/")), None)


def api_visible(path: str) -> bool:
    from .. import modules

    owner = api_owner(path)
    return owner is None or modules.is_enabled(owner)


def page_visible(path: str) -> bool:
    from .. import modules

    owner = page_owner(path)
    return owner is None or modules.is_enabled(owner)  # one question for every page: modules forced by CC_MODULES show theirs too


# Each plugin's settings pages, reached from its row on the Plugins page while it is on.
SETTINGS = {"calendar": (("Calendar", "/settings/calendar"),), "tasks": (("Tasks", "/settings/tasks"),), "curonotes": (("Notebook", "/settings/notebook"),),
            "lecture_notes": (("Notebook", "/settings/notebook"),),
            "academic": (("Academic", "/settings/academic"), ("Teaching", "/settings/teaching")), "documents": (("TeX engine", "/settings/pdf-engine"),),
            "purse": (("Money", "/settings/finance"),), "curotrack": (("Tracker", "/settings/web-apps/plack"),),
            "curosound": (("Music", "/settings/web-apps/sound"),), "curocast": (("Feeds", "/settings/web-apps/curocast"),),
            "curoread": (("Library", "/settings/web-apps/curoread"),), "curofinn": (("Movies", "/settings/web-apps/curofinn"),),
            "pineart": (("Art", "/settings/web-apps/pineart"),)}


def rows() -> list[dict]:
    """Settings, Plugins: the labelled groups, each with its parts and plugins in order, their state and settings."""
    on = on_keys()
    out = []
    for label, keys in GROUPS:
        items = []
        for key in keys:
            if key in OPTIONS:
                o = OPTION[key]
                items.append({"key": key, "name": o.name, "description": o.description, "icon": o.icon, "on": is_on(key),
                              "forced": option_forced(key), "settings": SETTINGS.get(key, ()) if is_on(key) else (), "needs": []})
            else:
                p = BY_KEY[key]
                items.append({"key": key, "name": ROW_NAMES.get(key, p.name), "description": p.description, "icon": p.icon, "on": key in on,
                              "forced": key in forced(), "settings": SETTINGS.get(key, ()) if key in on else (),
                              "needs": [BY_KEY[n].name for n in missing(key)]})
        out.append({"label": label, "items": items})
    return out
