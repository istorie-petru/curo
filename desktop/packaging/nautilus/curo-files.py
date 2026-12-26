"""Curo in GNOME Files: a sync mark on every synced folder and what is in it, and right-click actions.

Installed as one file in ~/.local/share/nautilus-python/extensions/ (or /usr/share/nautilus-python/extensions/), with the
marks in the icon theme's emblems. It knows nothing itself: it asks Curo's service over the session bus
(org.curo.Service, src/curo_desktop/dbus.py) and redraws when the service says something changed. Without the
service it shows nothing and offers nothing.
"""

from __future__ import annotations

import json
import os
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Nautilus", "4.1")
from gi.repository import Gio, GLib, GObject, Nautilus  # noqa: E402

NAME = "org.curo.Service"
PATH = "/org/curo/Service"
MARKS = {"synced": "emblem-curodav-synced", "syncing": "emblem-curodav-syncing",
         "paused": "emblem-curodav-paused", "problem": "emblem-curodav-problem"}


def _path(info) -> str | None:
    uri = info.get_uri()
    if not uri.startswith("file://"):
        return None
    return unquote(urlparse(uri).path).rstrip("/") or "/"


class Curo(GObject.GObject, Nautilus.InfoProvider, Nautilus.MenuProvider):
    def __init__(self):
        super().__init__()
        self.folders: list[dict] = []
        self.seen: dict[str, object] = {}  # path -> file info, to redraw when a state changes
        self.proxy = None
        try:
            self.proxy = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SESSION, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None,
                                                        NAME, PATH, NAME, None)
            self.proxy.connect("g-signal", self._signal)
            self.proxy.connect("notify::g-name-owner", lambda *_: self._load())
        except GLib.Error:
            pass
        self._load()

    # what the service knows -------------------------------------------------------------------------------------------

    def _load(self) -> None:
        if not self.proxy or not self.proxy.get_name_owner():
            self._set([])
            return
        self.proxy.call("Folders", None, Gio.DBusCallFlags.NONE, 5000, None, self._loaded)

    def _loaded(self, proxy, result) -> None:
        try:
            self._set(json.loads(proxy.call_finish(result).unpack()[0]))
        except (GLib.Error, ValueError):
            self._set([])

    def _set(self, folders: list[dict]) -> None:
        before = {f["path"]: f["state"] for f in self.folders}
        self.folders = folders
        after = {f["path"]: f["state"] for f in folders}
        moved = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
        for path, info in list(self.seen.items()):
            if any(path == root or path.startswith(root + "/") for root in moved):
                info.invalidate_extension_info()

    def _signal(self, _proxy, _sender, signal, params) -> None:
        if signal == "Changed" and params.unpack()[0] == "folders":
            self._load()

    def _folder(self, path: str | None) -> dict | None:
        """The synced folder a path is in (the deepest, though synced folders never nest)."""
        if not path:
            return None
        best = None
        for f in self.folders:
            root = f["path"].rstrip("/")
            if (path == root or path.startswith(root + "/")) and (best is None or len(root) > len(best["path"])):
                best = f
        return best

    def _call(self, method: str, args: GLib.Variant | None = None) -> None:
        if self.proxy:
            self.proxy.call(method, args, Gio.DBusCallFlags.NONE, 120000, None, lambda p, r: self._done(p, r))

    def _done(self, proxy, result) -> None:
        try:
            proxy.call_finish(result)
        except GLib.Error as exc:  # the service's words, as a notification: Files has no toast for extensions
            n = Gio.Notification.new("Curo")
            n.set_body(Gio.DBusError.strip_remote_error(exc) or exc.message)
            app = Gio.Application.get_default()
            if app:
                app.send_notification("curo", n)
        self._load()

    # marks --------------------------------------------------------------------------------------------------------------

    def update_file_info(self, info) -> Nautilus.OperationResult:
        path = _path(info)
        f = self._folder(path)
        if f is None:
            self.seen.pop(path or "", None)
            return Nautilus.OperationResult.COMPLETE
        self.seen[path] = info
        mark = MARKS.get(f["state"])
        if mark:
            info.add_emblem(mark)
        return Nautilus.OperationResult.COMPLETE

    # right-click ------------------------------------------------------------------------------------------------------

    def _item(self, name: str, label: str, fn) -> Nautilus.MenuItem:
        item = Nautilus.MenuItem(name="Curo::" + name, label=label)
        item.connect("activate", lambda *_: fn())
        return item

    def get_file_items(self, files) -> list[Nautilus.MenuItem]:
        if not self.proxy or not self.proxy.get_name_owner() or len(files) != 1 or not files[0].is_directory():
            return []
        path = _path(files[0])
        if not path:
            return []
        f = self._folder(path)
        if f is None:  # a folder of yours that doesn't sync yet
            home = os.path.expanduser("~")
            hidden = any(part.startswith(".") for part in path[len(home) + 1:].split("/"))
            if path == home or not path.startswith(home + "/") or hidden or any(f2["path"].startswith(path + "/") for f2 in self.folders):
                return []
            return [self._item("make", "Make This a Volume", lambda: self._call("MakeVolume", GLib.Variant("(s)", (path,))))]
        kind, root = f["kind"], f["path"].rstrip("/")
        items = []
        if path == root and f.get("tripped"):  # the fuse paused it: the answer, not Pause
            items.append(self._item("restore", "Restore the Files",
                                    lambda: self._call("Resolve", GLib.Variant("(ss)", (kind, "restore")))))
            items.append(self._item("keep", "Keep the Changes",
                                    lambda: self._call("Resolve", GLib.Variant("(ss)", (kind, "yes")))))
            items.append(self._item("open", "Open in Curo", lambda: self._call("Open", GLib.Variant("(s)", ("volume:" + kind,)))))
        elif path == root:
            paused = f["state"] == "paused"
            items.append(self._item("pause", "Resume Syncing" if paused else "Pause Syncing",
                                    lambda: self._call("Pause", GLib.Variant("(sb)", (kind, not paused)))))
            items.append(self._item("open", "Open in Curo", lambda: self._call("Open", GLib.Variant("(s)", ("volume:" + kind,)))))
            items.append(self._item("stop", "Stop Syncing…", lambda: self._call("Open", GLib.Variant("(s)", ("stop:" + kind,)))))
        elif f["mirror"] and os.path.dirname(path) == root:  # a part of Music, Books, Videos: keep it here or on the server only
            sub = os.path.basename(path)
            items.append(self._item("serveronly", "Server Only",
                                    lambda: self._call("ServerOnly", GLib.Variant("(ssb)", (kind, sub, True)))))
        return items

    def get_background_items(self, folder) -> list[Nautilus.MenuItem]:
        return self.get_file_items([folder]) if folder.is_directory() else []
