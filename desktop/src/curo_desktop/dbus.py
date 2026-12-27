"""Curo's service on the session bus, for GNOME Files (the Nautilus extension in packaging/nautilus/) and the top-bar
extension: org.curo.Service at /org/curo/Service. Every answer is JSON in a string, so a client in any language
needs no types of ours. The window keeps its own name (org.curo.Secretary, the GApplication).

Today() -> {"day": "2026-12-24", "tasks": [{uid, title, level, due, late}], "events": [{uid, title, start, end, all_day}],
            "habits": [{uid, title, done, amount, target, unit, counted, paused}]}
  tasks are the open ones due today or earlier (as the window's "Tasks due today"); `due` and event times are local ISO
  as the server gives them (2026-12-24T17:00:00), `late` is due before today; level is active|in_progress|waiting|done.
SetTaskLevel(uid, level) saves at once on this computer and sends it on the next round (started at once).
Urgency() -> {} or {scope: files|records|all, reason, at}; ResolveUrgency(restore|keep|disconnect|later) -> what was done.
Status() -> {state: ok|offline|auth|not_paired|error|urgency|starting, message, last_sync (local ISO or null), waiting (edits not
            sent yet), where: home|away|"", paused_all, server (the web app's address or "")}; never a token or key.
SyncNow() starts a round at once. PauseAll(on) pauses every folder or lets them go; resuming leaves a folder paused on its
own (by hand, by the safety check, waiting for home) as it was.
Folders() -> [{kind, label, path, state: synced|syncing|paused|problem|off, says, mirror, volume, server_only}]
Open(what): "overview" | "upcoming" | "manage" | "settings" | "task:<uid>" | "event:<uid>" | "volume:<kind>" | "stop:<kind>" |
  "web" (the server's web app in the browser) | "sound" (Curosound) | "play:<song key>" (that song in Sound).
GNOME's overview search: org.gnome.Shell.SearchProvider2 at /org/curo/SearchProvider (src/curo_desktop/search.py).
Changed(area): "status", "today" or "folders", when that answer would now be different."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Callable

from . import search

NAME = "org.curo.Service"
PATH = "/org/curo/Service"
APP_ID = "org.curo.Secretary"  # the window (gui/window.py)
SOUND_ID = "org.curo.Music"
SEARCH_PATH = "/org/curo/SearchProvider"  # GNOME's overview (data/org.curo.Secretary.search-provider.ini)
SEARCH_XML = """<node><interface name="org.gnome.Shell.SearchProvider2">
  <method name="GetInitialResultSet"><arg type="as" name="terms" direction="in"/><arg type="as" direction="out"/></method>
  <method name="GetSubsearchResultSet"><arg type="as" name="previous" direction="in"/><arg type="as" name="terms" direction="in"/><arg type="as" direction="out"/></method>
  <method name="GetResultMetas"><arg type="as" name="ids" direction="in"/><arg type="aa{sv}" direction="out"/></method>
  <method name="ActivateResult"><arg type="s" name="id" direction="in"/><arg type="as" name="terms" direction="in"/><arg type="u" name="timestamp" direction="in"/></method>
  <method name="LaunchSearch"><arg type="as" name="terms" direction="in"/><arg type="u" name="timestamp" direction="in"/></method>
</interface></node>"""
XML = f"""<node><interface name="{NAME}">
  <method name="Status"><arg type="s" direction="out"/></method>
  <method name="SyncNow"/>
  <method name="PauseAll"><arg type="b" name="on" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Today"><arg type="s" direction="out"/></method>
  <method name="SetTaskLevel"><arg type="s" name="uid" direction="in"/><arg type="s" name="level" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Folders"><arg type="s" direction="out"/></method>
  <method name="Pause"><arg type="s" name="kind" direction="in"/><arg type="b" name="on" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Resolve"><arg type="s" name="kind" direction="in"/><arg type="s" name="answer" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Urgency"><arg type="s" direction="out"/></method>
  <method name="ResolveUrgency"><arg type="s" name="choice" direction="in"/><arg type="s" direction="out"/></method>
  <method name="ServerOnly"><arg type="s" name="kind" direction="in"/><arg type="s" name="sub" direction="in"/><arg type="b" name="on" direction="in"/><arg type="s" direction="out"/></method>
  <method name="MakeVolume"><arg type="s" name="path" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Open"><arg type="s" name="what" direction="in"/></method>
  <method name="SoundRefresh"/>
  <method name="SoundStamp"><arg type="s" direction="out"/></method>
  <signal name="Changed"><arg type="s" name="area"/></signal>
</interface></node>"""


def folders_now(st) -> list[dict[str, Any]]:
    """What Files needs per synced folder: where it is, its state in one word, and the parts kept on the server only."""
    from .files import folders

    s = folders.state()
    out = []
    for row in folders.status(st):
        kind, state = row["kind"], row["state"]
        if kind in (s.get("paused") or []) or state.startswith(("Paused", "Waits")):
            word = "problem" if kind in (s.get("trips") or {}) else "paused"
        elif state.startswith("Problem"):
            word = "problem"
        elif state.startswith(("Syncing", "Waiting")):
            word = "syncing"
        elif state == "Up to date":
            word = "synced"
        else:
            word = "off"
        server_only = []
        if kind in folders.MIRRORS:
            try:
                server_only = [line.strip("/") for line in st.ignores(s["folders"][kind]) if line.startswith("/") and not line.startswith("//") and line != folders.MARKER_LINE]
            except Exception:  # noqa: BLE001
                pass
        out.append({"kind": kind, "label": row["label"], "path": row["path"], "state": word, "says": state,
                    "tripped": kind in (s.get("trips") or {}), "mirror": kind in folders.MIRRORS, "volume": kind.startswith(folders.VOLUME_PREFIX), "server_only": server_only})
    return out


class Bus:
    """Owns the name on a GLib loop of its own (the service's main loop is a plain thread loop)."""

    def __init__(self, syncthing: Callable[[], Any], cfg: Callable[[], Any], kick: Callable[[], None]):
        self.syncthing, self.cfg, self.kick = syncthing, cfg, kick
        self.conn = None
        self.last = {"folders": "", "today": "", "status": "", "sound": ""}
        self.loop = None

    def start(self) -> None:
        from gi.repository import Gio, GLib

        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]

        search_info = Gio.DBusNodeInfo.new_for_xml(SEARCH_XML).interfaces[0]

        def acquired(conn, _name):
            self.conn = conn
            conn.register_object(PATH, info, self.call, None, None)
            if self.cfg().features.get("search", True):
                conn.register_object(SEARCH_PATH, search_info, self.search_call, None, None)

        def run():
            self.loop = GLib.MainLoop()
            Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, acquired, None, None)
            self.loop.run()

        threading.Thread(target=run, daemon=True, name="dbus").start()

    def stop(self) -> None:
        if self.loop:
            self.loop.quit()

    def call(self, _conn, _sender, _path, _iface, method, params, invocation) -> None:
        from gi.repository import GLib

        args = params.unpack()

        def work():  # off the bus thread: Syncthing calls can take a moment
            try:
                out = getattr(self, "do_" + method)(*args)
                invocation.return_value(GLib.Variant("()", ()) if out is None else GLib.Variant("(s)", (out,)))
            except Exception as exc:  # noqa: BLE001  the caller shows the words
                invocation.return_dbus_error(NAME + ".Error", str(exc))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ GNOME's overview
    def search_call(self, _conn, _sender, _path, _iface, method, params, invocation) -> None:
        from gi.repository import GLib

        args = params.unpack()

        def work():
            try:
                if method in ("GetInitialResultSet", "GetSubsearchResultSet"):
                    terms = args[-1]
                    self._found = {r["id"]: r for r in search.find(list(terms), self.cfg())}
                    invocation.return_value(GLib.Variant("(as)", (list(self._found),)))
                elif method == "GetResultMetas":
                    metas = []
                    for rid in args[0]:
                        r = getattr(self, "_found", {}).get(rid)
                        if r:
                            metas.append({"id": GLib.Variant("s", rid), "name": GLib.Variant("s", r["name"]),
                                          "description": GLib.Variant("s", r["description"]),
                                          "gicon": GLib.Variant("s", r["icon"])})
                    invocation.return_value(GLib.Variant("(aa{sv})", (metas,)))
                elif method == "ActivateResult":
                    self.open_result(args[0])
                    invocation.return_value(None)
                elif method == "LaunchSearch":
                    self.do_Open("overview")
                    invocation.return_value(None)
                else:
                    invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod", method)
            except Exception as exc:  # noqa: BLE001
                invocation.return_dbus_error(NAME + ".Error", str(exc))

        threading.Thread(target=work, daemon=True).start()

    def open_result(self, rid: str) -> None:
        """A result picked in the overview: a task or event in its window, a note in the person's own editor, a song in
        Curosound."""
        from gi.repository import Gio

        kind, _, what = rid.partition(":")
        if kind in ("task", "event"):
            self.do_Open(rid)
        elif kind == "note":
            Gio.AppInfo.launch_default_for_uri(Path(what).as_uri(), None)
        elif kind == "song":
            self.do_Open("play:" + what)

    def do_Status(self) -> str:
        from .cache import Cache
        from .files import folders
        from .service import read_status

        st = read_status()
        s = folders.state()
        cfg = self.cfg()
        state = st.get("state") or "starting"
        if state not in ("ok", "offline", "auth", "not_paired", "error", "urgency"):
            state = "starting"
        try:
            waiting = len(Cache().outbox())
        except Exception:  # noqa: BLE001
            waiting = int(st.get("waiting") or 0)
        return json.dumps({"state": state, "message": st.get("message") or "", "last_sync": st.get("last_sync"),
                           "waiting": waiting, "where": s.get("where") or "" if s.get("folders") else "",
                           "paused_all": bool(s.get("paused_by_hand")), "server": cfg.server or ""})

    def do_SyncNow(self) -> None:
        self.kick()

    def do_PauseAll(self, on: bool) -> str:
        from .files import folders

        st = self.syncthing()
        if st is None:
            raise ValueError("Folder sync isn't running")
        out = folders.pause_all(st, on)
        self.changed(force_folders=True, force_status=True)
        return out

    def do_Today(self) -> str:
        from datetime import date

        from .cache import Cache
        from .secretary import today

        c, t0 = Cache(), date.today()
        tasks = [{"uid": t["uid"], "title": t.get("title") or "", "level": t.get("status") or "active", "due": t.get("due_at"),
                  "late": today.is_overdue(t, t0)} for t in today.due_today(c, t0)]
        events = [{"uid": e["uid"], "title": e.get("title") or "", "start": e.get("start_at"), "end": e.get("end_at"),
                   "all_day": bool(e.get("all_day"))} for e in today.events_on(c, t0)]
        habits = [{"uid": h["uid"], "title": h.get("title") or "", "done": bool(h.get("done_today")),
                   "amount": h.get("today_value") or 0, "target": h.get("target") or 1, "unit": h.get("unit") or "",
                   "counted": bool(h.get("is_quantity")), "paused": bool(h.get("paused_today"))}
                  for h in c.items("habits") if h.get("due_today", True)]
        return json.dumps({"day": t0.isoformat(), "tasks": tasks, "events": events, "habits": habits})

    def do_SetTaskLevel(self, uid: str, level: str) -> str:
        from .cache import Cache

        if level not in ("active", "in_progress", "waiting", "done"):
            raise ValueError(f"Unknown level {level}")
        c = Cache()
        task = c.get("tasks", uid)
        if not task:
            raise ValueError("No such task")
        c.change("tasks", uid, {"status": level})
        self.kick()
        self.changed(force_today=True)
        return {"active": "To Do", "in_progress": "In Progress", "waiting": "Waiting", "done": "Done"}[level] + ": " + (task.get("title") or "")

    def do_SoundRefresh(self) -> None:
        """Sound asks for Curo's likes, playlists and mixes now (it was opened, or refreshed)."""
        svc = getattr(self, "service", None)
        if svc is not None:
            svc.sound_asked = True
        self.kick()

    def do_SoundStamp(self) -> str:
        from .music import sync as sound

        return sound.stamp()

    def do_Folders(self) -> str:
        st = self.syncthing()
        return json.dumps(folders_now(st) if st else [])

    def do_Pause(self, kind: str, on: bool) -> str:
        from .files import folders

        out = folders.pause_folder(self.syncthing(), kind, on)
        self.changed(force_folders=True)
        return out

    def do_Resolve(self, kind: str, answer: str) -> str:
        """The answer to a fuse trip: "restore" brings the files back from the server, "yes" keeps the changes."""
        from .files import folders

        if answer not in ("restore", "yes"):
            raise ValueError("The answer is restore or yes")
        st = self.syncthing()
        if st is None:
            raise ValueError("Folder sync is not running")
        said = folders.resolve(st, kind, answer, server=folders.sealed_or_none(self.cfg()))
        self.changed(force_folders=True)
        return said

    def do_Urgency(self) -> str:
        """{} when nothing is stopped; else {scope: files|records|all, reason, at}."""
        from . import urgency

        b = urgency.active() or {}
        return json.dumps({k: b[k] for k in ("scope", "reason", "at") if k in b})

    def do_ResolveUrgency(self, choice: str) -> str:
        from . import urgency

        said = urgency.resolve(choice, self.syncthing(), getattr(getattr(self, "service", None), "cache", None))
        if getattr(self, "service", None):
            self.service.kick.set()
        self.changed(force_folders=True, force_status=True)
        return said

    def do_ServerOnly(self, kind: str, sub: str, on: bool) -> str:
        from .files import folders

        out = folders.server_only(self.syncthing(), kind, sub, on=on)
        self.changed(force_folders=True)
        return out

    def do_MakeVolume(self, path: str) -> str:
        from .files import folders

        p = Path(path)
        out = folders.new_volume(self.syncthing(), self.cfg(), p.name, p)
        self.kick()
        self.changed(force_folders=True)
        return f"{p.name} is now a volume" if out else out

    def do_Open(self, what: str) -> None:
        """Opens the window there (`volume:<kind>`, or a page name), starting it if it isn't running."""
        import os
        import subprocess
        import sys

        from gi.repository import Gio, GLib

        if what == "web":
            server = self.cfg().server
            if not server:
                raise ValueError("No server yet")
            Gio.AppInfo.launch_default_for_uri(server, None)
            return
        if what == "sound" or what.startswith("play:"):
            key = what.partition(":")[2]
            conn = Gio.bus_get_sync(Gio.BusType.SESSION)
            running = conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
                                     GLib.Variant("(s)", (SOUND_ID,)), None, Gio.DBusCallFlags.NONE, 2000).unpack()[0]
            if running and key:
                Gio.DBusActionGroup.get(conn, SOUND_ID, "/" + SOUND_ID.replace(".", "/")).activate_action("play-key", GLib.Variant("s", key))
                conn.flush_sync()
            elif not running:
                subprocess.Popen([sys.executable, "-m", "curo_desktop", "sound"], env={**os.environ, "CURO_PLAY": key},
                                 start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return

        conn = Gio.bus_get_sync(Gio.BusType.SESSION)
        owner = conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
                               GLib.Variant("(s)", (APP_ID,)), None, Gio.DBusCallFlags.NONE, 2000).unpack()[0]
        if owner:
            Gio.DBusActionGroup.get(conn, APP_ID, "/" + APP_ID.replace(".", "/")).activate_action("open", GLib.Variant("s", what))
            conn.flush_sync()
        else:
            subprocess.Popen([sys.executable, "-m", "curo_desktop", "window"], env={**os.environ, "CURO_OPEN": what},
                             start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def changed(self, force_folders: bool = False, force_today: bool = False, force_status: bool = False) -> None:
        """Tells Files and the top bar when an answer moved (checked every round of the service, cheap when nothing did)."""
        from gi.repository import GLib

        if not self.conn:
            return
        for area, fn, force in (("folders", self.do_Folders, force_folders), ("today", self.do_Today, force_today),
                                ("status", self.do_Status, force_status), ("sound", self.do_SoundStamp, False)):
            try:
                now = fn()
            except Exception:  # noqa: BLE001
                continue
            if force or now != self.last[area]:
                self.last[area] = now
                self.conn.emit_signal(None, PATH, NAME, "Changed", GLib.Variant("(s)", (area,)))
