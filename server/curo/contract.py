"""The plugin contract: what a plugin declares, where its data lives and how it is switched on and off.

Curo itself is only a shell. Everything a person uses (the curodav secretary too) is a plugin: a package under
`curo.plugins.<key>` whose `manifest.py` holds one `PLUGIN = Plugin(...)`. With every plugin off, Curo is empty.

What a plugin gets and may do (tests/test_plugin_contract.py enforces it):
- its own database `plugins/<key>/<key>.sqlite` with its own migration series, and its own `plugins/<key>/files/`;
- routers built from a `Context`, mounted under the guard of its switch: while it is off every route answers 404;
- workers (separate processes) started while it is on;
- it never imports another plugin, except the `interface` module of a plugin it names in `needs`;
- the shell never imports a plugin and never names one in its code.

Switches are stored in the shell database (`plugin_state`). A plugin can be turned on only when everything it needs is
on, and turned off only when nothing that is on needs it (the answer names what is in the way). Turning a plugin off keeps
its data; turning it on again finds everything where it was.
"""

from __future__ import annotations

import importlib
import pkgutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

from .config import Settings
from .db import connect, open_db
from .migrations import Migration

KEY_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789")


@dataclass(frozen=True)
class Worker:
    """A separate process Curo runs while its plugin is on. `command` gets the plugin's Context and returns the argv."""
    name: str
    command: Callable[["Context"], Sequence[str]]
    env: Callable[["Context"], dict[str, str]] | None = None


@dataclass(frozen=True)
class Plugin:
    key: str
    name: str
    description: str = ""
    colour: str = "#159F51"
    icon: str = "puzzle"
    needs: tuple[str, ...] = ()
    default_on: bool = False
    migrations: tuple[Migration, ...] = ()
    routers: tuple[Callable[["Context"], Any], ...] = ()  # each returns a FastAPI APIRouter
    workers: tuple[Worker, ...] = ()
    search: Callable[["Context", str, int], list[dict]] | None = None
    importer: Callable[..., Any] | None = None  # importer(ctx, old) -> importer.Report, see curo.importer


@dataclass(frozen=True)
class Context:
    """What a plugin knows about its place on disk. It never sees another plugin's folder."""
    plugin: Plugin
    settings: Settings
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return self.plugin.key

    @property
    def folder(self) -> Path:
        return self.settings.plugin_dir(self.plugin.key)

    @property
    def db_path(self) -> Path:
        return self.folder / f"{self.plugin.key}.sqlite"

    @property
    def files(self) -> Path:
        path = self.folder / "files"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def open_db(self) -> sqlite3.Connection:
        return open_db(self.db_path)

    def connect(self):
        return connect(self.db_path)


class PluginError(ValueError):
    pass


def validate(plugins: Sequence[Plugin]) -> dict[str, Plugin]:
    """Checks keys and needs and returns the plugins by key."""
    by_key: dict[str, Plugin] = {}
    for plugin in plugins:
        if not plugin.key or not set(plugin.key) <= KEY_CHARS:
            raise PluginError(f"plugin key {plugin.key!r}: lower-case letters and digits only")
        if plugin.key in by_key:
            raise PluginError(f"two plugins use the key {plugin.key!r}")
        by_key[plugin.key] = plugin
    for plugin in plugins:
        for need in plugin.needs:
            if need not in by_key:
                raise PluginError(f"{plugin.key} needs {need}, which is not installed")
            if need == plugin.key:
                raise PluginError(f"{plugin.key} cannot need itself")
    _check_cycles(by_key)
    return by_key


def _check_cycles(by_key: dict[str, Plugin]) -> None:
    state: dict[str, int] = {}

    def visit(key: str, path: list[str]) -> None:
        if state.get(key) == 2:
            return
        if state.get(key) == 1:
            raise PluginError("plugins need each other in a circle: " + " -> ".join(path + [key]))
        state[key] = 1
        for need in by_key[key].needs:
            visit(need, path + [key])
        state[key] = 2

    for key in by_key:
        visit(key, [])


def discover(package: str = "curo.plugins") -> list[Plugin]:
    """Every installed plugin: each sub-package of `package` with a manifest module holding PLUGIN."""
    pkg = importlib.import_module(package)
    found = []
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda i: i.name):
        if not info.ispkg:
            continue
        manifest = importlib.import_module(f"{package}.{info.name}.manifest")
        plugin = getattr(manifest, "PLUGIN", None)
        if not isinstance(plugin, Plugin):
            raise PluginError(f"{package}.{info.name}.manifest has no PLUGIN")
        if plugin.key != info.name:
            raise PluginError(f"plugin folder {info.name} declares key {plugin.key}")
        found.append(plugin)
    return found


# ---------------------------------------------------------------- switches


def _now() -> int:
    return int(time.time())


def seed_defaults(conn: sqlite3.Connection, plugins: dict[str, Plugin]) -> None:
    """A plugin seen for the first time gets its default switch (curodav starts on in a new install)."""
    known = {row[0] for row in conn.execute("SELECT key FROM plugin_state")}
    for key, plugin in plugins.items():
        if key not in known:
            on = plugin.default_on and all(plugins[n].default_on for n in plugin.needs)
            conn.execute("INSERT INTO plugin_state (key, is_on, changed_at) VALUES (?, ?, ?)", (key, int(on), _now()))


def enabled(conn: sqlite3.Connection, plugins: dict[str, Plugin], forced: frozenset[str] = frozenset()) -> set[str]:
    """The keys that are on: stored switches plus the ones forced on by CURO_PLUGINS (with what they need)."""
    on = {row[0] for row in conn.execute("SELECT key FROM plugin_state WHERE is_on = 1") if row[0] in plugins}
    stack = [k for k in forced if k in plugins]
    while stack:
        key = stack.pop()
        if key not in on:
            on.add(key)
        stack.extend(n for n in plugins[key].needs if n not in on)
    return on


def dependents(plugins: dict[str, Plugin], key: str) -> set[str]:
    return {k for k, p in plugins.items() if key in p.needs}


def switch(conn: sqlite3.Connection, plugins: dict[str, Plugin], key: str, on: bool) -> None:
    """Turns one plugin on or off for good. Refuses (PluginError) when a needed plugin is off or an enabled one needs it."""
    if key not in plugins:
        raise PluginError(f"no plugin called {key}")
    current = enabled(conn, plugins)
    if on:
        missing = [n for n in plugins[key].needs if n not in current]
        if missing:
            raise PluginError(f"{plugins[key].name} needs {', '.join(plugins[n].name for n in missing)} on first")
    else:
        blocking = sorted(d for d in dependents(plugins, key) if d in current)
        if blocking:
            raise PluginError(f"{', '.join(plugins[d].name for d in blocking)} need {plugins[key].name}; turn them off first")
    conn.execute("INSERT INTO plugin_state (key, is_on, changed_at) VALUES (?, ?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET is_on = excluded.is_on, changed_at = excluded.changed_at", (key, int(on), _now()))
