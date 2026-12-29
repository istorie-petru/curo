"""Settings, in one searchable libadwaita dialog of four pages: General (account first), Reminders, Files, Advanced. Only rows
that change something; which volumes sync is under Manage."""

from __future__ import annotations

import socket
from pathlib import Path

from gi.repository import Adw, GLib, Gtk

from .. import config, paths
from .widgets import (Group, background, button_row, combo, confirm, esc, flat_button, open_path, open_uri, row, spin,
                      switch)


class Settings(Adw.PreferencesDialog):
    def __init__(self, win, page: str = ""):
        super().__init__(title="Settings", search_enabled=True, content_width=880, content_height=700)
        self.win = win
        self.cfg = config.load()
        for name in ("general", "reminders", "files", "advanced"):
            p = getattr(self, "page_" + name)()
            p.set_name(name)
            self.add(p)
        if page:
            self.set_visible_page_name(page)

    # ------------------------------------------------------------------ helpers
    def save(self, **changes) -> None:
        self.cfg = config.load()
        for key, value in changes.items():
            setattr(self.cfg, key, value)
        config.save(self.cfg)
        self.win.settings_changed()

    @staticmethod
    def _made(path: Path) -> Path:
        path.mkdir(parents=True, exist_ok=True)
        return path

    def pick_translator_dir(self, r: Adw.ActionRow) -> None:
        """Another folder for the Tasks and Calendar files; the files already there move with it."""
        from ..files.folders import pretty
        from ..secretary import translator

        def picked(dialog: Gtk.FileDialog, result) -> None:
            try:
                f = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if not f.get_path():
                return
            try:
                said = translator.move_root(Path(f.get_path()))
            except OSError as exc:
                self.say(str(exc))
                return
            r.set_subtitle(esc(pretty(translator.root())))
            self.say(said)

        Gtk.FileDialog(title="Folder for Tasks and Calendar").select_folder(self.win, None, picked)

    def save_translator(self, kind: str, on: bool) -> None:
        self.save(translator={**(config.load().translator or {}), kind: on})

    def save_dnd(self, **changes) -> None:
        """The schedule takes effect at once (GNOME's Do Not Disturb on now if inside the hours, back off if it was ours)."""
        from ..secretary import dnd

        self.save(**changes)
        background(lambda: dnd.tick(config.load()))

    def search_kind(self, key: str, on: bool) -> None:
        self.cfg = config.load()
        self.cfg.search[key] = on
        config.save(self.cfg)

    def feature(self, key: str, on: bool) -> None:
        self.cfg = config.load()
        self.cfg.features[key] = on
        config.save(self.cfg)
        self.win.settings_changed()

    def say(self, text: str) -> None:
        self.add_toast(Adw.Toast(title=esc(text), timeout=4))

    def done(self, out, err) -> None:
        self.say(str(err) if err else (out if isinstance(out, str) else "; ".join(out or []) or "Saved"))

    # ------------------------------------------------------------------ General
    def page_general(self) -> Adw.PreferencesPage:
        from ..service import autostart_enabled, set_autostart

        page = Adw.PreferencesPage(title="General", icon_name="preferences-system-symbolic")
        self.account = Group(Adw.PreferencesGroup(title="Account"))
        page.add(self.account.group)
        self.fill_account()

        g = Adw.PreferencesGroup()
        look = Adw.ActionRow(title="Style")
        toggles = Adw.ToggleGroup(valign=Gtk.Align.CENTER, homogeneous=True)
        for name, label in (("system", "System"), ("light", "Light"), ("dark", "Dark")):
            toggles.add(Adw.Toggle(name=name, label=label))
        toggles.set_active_name(self.cfg.appearance if self.cfg.appearance in ("system", "light", "dark") else "system")
        toggles.connect("notify::active-name", lambda t, _p: self.save(appearance=t.get_active_name()))
        look.add_suffix(toggles)
        g.add(look)
        g.add(switch("Start with your session", autostart_enabled(), lambda on: background(lambda: set_autostart(on), self.done)))
        g.add(switch("Calendar, tasks and contacts in GNOME", bool(self.cfg.features.get("calendar")),
                     lambda on: self.feature("calendar", on)))
        g.add(switch("Notify when offline", self.cfg.offline_notice, lambda on: self.save(offline_notice=on)))
        found = Adw.ExpanderRow(title="Search from Activities", show_enable_switch=True,
                                enable_expansion=bool(self.cfg.features.get("search", True)))
        found.connect("notify::enable-expansion", lambda r, _p: self.feature("search", r.get_enable_expansion()))
        for key, title in (("tasks", "Tasks"), ("events", "Events"), ("notes", "Notes"), ("songs", "Songs")):
            found.add_row(switch(title, self.cfg.search.get(key, True), lambda on, key=key: self.search_kind(key, on)))
        g.add(found)
        page.add(g)
        return page

    # ------------------------------------------------------------------ Reminders
    def page_reminders(self) -> Adw.PreferencesPage:
        page = Adw.PreferencesPage(title="Reminders", icon_name="alarm-symbolic")
        g = Adw.PreferencesGroup()
        on = bool(self.cfg.features.get("notifications"))
        events = switch("Events", self.cfg.remind_events, lambda v: self.save(remind_events=v))
        tasks = switch("Tasks", self.cfg.remind_tasks, lambda v: self.save(remind_tasks=v))

        def master(v: bool) -> None:
            self.feature("notifications", v)
            for r in (events, tasks):
                r.set_sensitive(v)

        g.add(switch("Reminders", on, master))
        for r in (events, tasks):
            r.set_sensitive(on)
            g.add(r)
        page.add(g)

        later = Adw.PreferencesGroup()
        later.add(combo("Snooze", [(15, "15 minutes"), (30, "30 minutes"), (60, "1 hour"), (120, "2 hours"), (180, "3 hours")],
                        int(self.cfg.snooze_minutes), lambda v: self.save(snooze_minutes=v)))
        times = [(f"{m // 60:02d}:{m % 60:02d}",) * 2 for m in range(0, 24 * 60, 30)]
        q = Adw.ExpanderRow(title="Do Not Disturb on a schedule", show_enable_switch=True,
                            enable_expansion=bool(self.cfg.quiet_hours))
        q.connect("notify::enable-expansion", lambda r, _p: self.save_dnd(quiet_hours=r.get_enable_expansion()))
        q.add_row(combo("From", times, self.cfg.dnd_from, lambda v: self.save_dnd(dnd_from=v)))
        q.add_row(combo("To", times, self.cfg.dnd_to, lambda v: self.save_dnd(dnd_to=v)))
        later.add(q)
        page.add(later)
        return page

    # ------------------------------------------------------------------ Files
    def page_files(self) -> Adw.PreferencesPage:
        page = Adw.PreferencesPage(title="Files", icon_name="folder-symbolic")
        away = Adw.PreferencesGroup(title="Away from home")
        away.add(combo("Speed limit", [(1024, "1 MB/s"), (2048, "2 MB/s"), (4096, "4 MB/s"), (8192, "8 MB/s")],
                       int(self.cfg.away_kbps), lambda v: self.save(away_kbps=v)))
        away.add(switch("Music, Books and Videos too", self.cfg.media_away, lambda on: self.save(media_away=on)))
        page.add(away)
        edits = Adw.PreferencesGroup()
        edits.add(combo("Send changes after", [(10, "10 seconds quiet"), (30, "30 seconds quiet"), (60, "1 minute quiet"),
                                               (120, "2 minutes quiet")],
                        int(self.cfg.grace_seconds), lambda v: self.save(grace_seconds=v)))
        page.add(edits)
        from ..files.folders import pretty
        from ..secretary import translator

        as_files = Adw.PreferencesGroup(title="As Files")
        for kind, name in translator.FOLDERS.items():
            r = switch(name if kind == "tasks" else "Calendar", bool((self.cfg.translator or {}).get(kind)),
                       lambda on, k=kind: self.save_translator(k, on))
            r.add_suffix(flat_button("folder-open-symbolic", "Open Folder",
                                     lambda k=kind: open_path(self.win, self._made(translator.folder(k)))))
            as_files.add(r)
        where = row("Folder", pretty(translator.root()), "folder-symbolic", activatable=True)
        where.add_suffix(Gtk.Image(icon_name="document-open-symbolic", css_classes=["dim-label"]))
        where.connect("activated", lambda r: self.pick_translator_dir(r))
        as_files.add(where)
        page.add(as_files)
        disk = Adw.PreferencesGroup()
        disk.add(combo("Warn when disk is below", [(0, "Never"), (5, "5% free"), (10, "10% free"), (15, "15% free"), (20, "20% free")],
                       int(self.cfg.disk_warn_percent), lambda v: self.save(disk_warn_percent=v)))
        bin_row = row("Curodesk Bin", "Kept 90 days", "user-trash-symbolic")
        bin_row.add_suffix(flat_button("folder-open-symbolic", "Open", lambda: open_path(self.win, paths.data_dir() / "bin")))
        disk.add(bin_row)
        page.add(disk)
        return page

    @staticmethod
    def read_storage():
        from ..files import folders
        from ..files.syncthing import Syncthing

        st = Syncthing()
        return folders.storage(st if st.running() else None)

    # ------------------------------------------------------------------ Account
    def fill_account(self) -> None:
        g = self.account
        g.clear()
        cfg = self.cfg = config.load()
        if not cfg.paired:
            g.add(button_row("Connect…", lambda: ConnectDialog(self.win, after=self.fill_account).present(self), "suggested-action"))
            return
        r = row(cfg.server, "", "network-server-symbolic")
        r.add_suffix(flat_button("web-browser-symbolic", "Open in Browser", lambda: open_uri(self.win, cfg.server)))
        g.add(r)
        name = g.add(Adw.EntryRow(title="Computer name", text=cfg.device_name or socket.gethostname(), show_apply_button=True))
        name.connect("apply", lambda e: (self.save(device_name=e.get_text().strip()), self.say("Saved")))
        g.add(button_row("Disconnect…", self.unpair, "destructive-action"))

    def unpair(self) -> None:
        from .. import connect as connecting

        def go() -> None:
            background(connecting.disconnect, lambda out, err: (self.say(str(err) if err else out), self.fill_account()))

        confirm(self, "Disconnect this computer?", "Syncing stops. Nothing is deleted.", "Disconnect", go)

    # ------------------------------------------------------------------ Advanced
    def page_advanced(self) -> Adw.PreferencesPage:
        from ..files.syncthing import GUI_PORT

        page = Adw.PreferencesPage(title="Advanced", icon_name="applications-engineering-symbolic")
        g = Adw.PreferencesGroup()
        g.add(spin("Sync every", 1, 60, int(self.cfg.sync_minutes), lambda v: self.save(sync_minutes=v), "Minutes"))
        r = row("Syncthing", "For troubleshooting", "network-workgroup-symbolic")
        r.add_suffix(flat_button("web-browser-symbolic", "Open", lambda: open_uri(self.win, f"http://127.0.0.1:{GUI_PORT}")))
        g.add(r)
        page.add(g)
        where = Adw.PreferencesGroup()
        for title, path in (("Settings", paths.config_dir()), ("Data", paths.data_dir())):
            r = row(title, str(path).replace(str(Path.home()), "~"), "folder-symbolic")
            r.add_suffix(flat_button("folder-open-symbolic", "Open", lambda p=path: open_path(self.win, p)))
            where.add(r)
        page.add(where)
        check = Adw.PreferencesGroup()
        check.add(button_row("Copy Diagnostics", self.copy_diagnostics, icon="edit-copy-symbolic"))
        page.add(check)
        return page

    def copy_diagnostics(self) -> None:
        """What `curo doctor` says, on the clipboard; nothing secret is in it."""
        from .. import doctor

        def done(text, err) -> None:
            if err:
                self.say(f"Couldn't check: {err}")
                return
            self.get_clipboard().set(text)
            self.say("Diagnostics copied")

        background(doctor.text, done)


class ConnectDialog(Adw.Dialog):
    """Connects this computer at home with one code (FS-16): the server's address, the code from its Settings, Connections,
    Computers, and the account password. Tasks, calendar, contacts, music and folders all come with it."""

    def __init__(self, win, after=None):
        from .window import dialog_frame, sized

        super().__init__(title="Connect to Curodesk")
        self.win, self.after = win, after
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=6, margin_bottom=24, margin_start=18,
                      margin_end=18)
        lb = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        self.server = Adw.EntryRow(title="Server address", text=config.load().server)
        self.code = Adw.EntryRow(title="Code")
        self.password = Adw.PasswordEntryRow(title="Password")
        for r in (self.server, self.code, self.password):
            r.connect("changed", lambda *_: self.update())
            r.connect("entry-activated", lambda *_: self.go_pair())
            lb.append(r)
        box.append(lb)
        self.go = dialog_frame(self, box, "Connect", self.go_pair)
        sized(self, 440, 300)
        self.update()
        self.set_focus(self.code if self.server.get_text() else self.server)

    def update(self) -> None:
        if self.code.get_text():
            self.code.remove_css_class("error")
        self.go.set_sensitive(bool(self.server.get_text().strip() and self.code.get_text().strip() and self.password.get_text()))

    def go_pair(self) -> None:
        from .. import connect as connecting

        server, code, password = self.server.get_text().strip(), self.code.get_text().strip(), self.password.get_text()
        if not (server and code and password):
            return
        self.go.set_sensitive(False)

        def done(out, err) -> None:
            if err:  # a code works once, refused or not: both go, ready for a fresh code
                self.password.set_text("")
                self.code.set_text("")
                self.code.add_css_class("error")
                self.set_focus(self.code)
                self.win.toast(str(err))
                self.update()
                return
            self.close()
            self.win.toast("Connected")
            self.win.settings_changed()
            self.win.sync()
            self.win.folder_sig = None
            if self.after:
                self.after()

        background(lambda: connecting.connect(server, code, password), done)
