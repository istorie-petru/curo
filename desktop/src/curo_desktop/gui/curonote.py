"""Curonote for Desktop: quick, simple notes and the journal (GTK 4, libadwaita 1.7+), the desktop side of the Curonotes plugin.

A small window, never full screen by intent (István 2026-12-25): one header bar with Notes and Journal, a list of quick notes
(title, the first line under it, when it changed), and a note opens on its own page with its title as the first line. The journal
is this week's file with today's heading; ‹ and › go a week back and on. No wikilinks, no lecture notes, no documents: those are
Curodemic's. Every note is a plain .md file in the folder the person picked (no automatic place), the same files Curodemic and
the web write. Every part can be switched off in Preferences (curonote/notes.py PARTS). Nothing here explains itself.
"""

from __future__ import annotations

import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from .. import config, paths  # noqa: E402
from ..curodemic.store import Note  # noqa: E402
from ..curonote import notes as cn  # noqa: E402
from .curodemic import Editor, register_fonts, shortcut, system_font, when  # noqa: E402
from .bell import BellButton, board_of  # noqa: E402
from .widgets import app_icon, confirm, empty_state, esc, new_enough, shortcuts_dialog, status_page, switch  # noqa: E402

APP_ID = "org.curo.Curonote"
SAVE_AFTER_MS = 700
CHECK_DISK_S = 3

CSS = """
.cn-write, .cn-write text { font-family: %(doc)s; font-size: %(size)spt; background: none; }
.cn-row { padding: 8px 6px; }
.cn-row-title { font-weight: 600; }
.cn-dim { color: alpha(currentColor, 0.6); font-size: 0.92em; }
.cn-date { color: alpha(currentColor, 0.55); font-size: 0.9em; font-feature-settings: "tnum"; }
.cn-week { font-weight: 600; }
"""


def css() -> str:
    cfg = config.load()
    return CSS % {"doc": system_font(), "size": max(9, min(24, int(cfg.curonote_size or 12)))}


class NoteEditor(Editor):
    """Curodemic's editor (faint Markdown marks, undo, search) with the first line as the note's title and no links to notes."""

    def __init__(self, on_change: Callable[[], None], title_line: bool = True):
        super().__init__(on_change, self.link)
        self.title_line = title_line
        self.view.remove_css_class("cd-write")
        self.view.add_css_class("cn-write")
        for side in ("top", "bottom"):
            getattr(self.view, f"set_{side}_margin")(16)
        self.view.set_left_margin(22)
        self.view.set_right_margin(22)

    def link(self, target: str) -> None:  # [[x]] means nothing in Curonote; only addresses open
        if "://" in target:
            Gtk.UriLauncher(uri=target).launch(self.get_root(), None, None, None)

    def restyle(self) -> None:
        if not cn.on("faint"):
            b = self.buffer
            for name in ("h1", "h2", "h3", "h4", "h5", "h6", "bold", "italic", "strike", "code", "quote", "link", "cite", "mark"):
                b.remove_tag_by_name(name, b.get_start_iter(), b.get_end_iter())
        else:
            super().restyle()
        if self.title_line:
            start = self.buffer.get_start_iter()
            end = start.copy()
            end.forward_to_line_end()
            self.buffer.apply_tag_by_name("h1", start, end)


# The note page ---------------------------------------------------------------------------------------------------------

class NotePage(Adw.NavigationPage):
    """One quick note, ready to change. Its first line is its title; a new note becomes a file only once something is typed."""

    def __init__(self, win: "Win", note: Note | None):
        super().__init__(title=note.title if note else "New Note", tag="note")
        self.win, self.note = win, note
        self.dirty, self.timer = False, 0
        head = Adw.HeaderBar(show_title=False)  # the title is the text's first line, not said twice
        menu = Gio.Menu()
        menu.append("Copy Text", "note.copy")
        menu.append("Show in Files", "note.files")
        menu.append("Move to Bin…", "note.bin")
        head.pack_end(Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu, tooltip_text="Menu"))
        group = Gio.SimpleActionGroup()
        for name, fn in (("copy", self.copy), ("files", self.files), ("bin", self.to_bin)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_a, f=fn: f())
            group.add_action(a)
        self.insert_action_group("note", group)
        self.editor = NoteEditor(self.edited)
        self.editor.set_text(cn.editor_text(note) if note else "")
        tv = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.editor, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        tv.add_top_bar(head)
        self.set_child(tv)
        shortcut(self, [("<Control>s", self.save_now)])
        self.connect("hidden", lambda *_a: self.save_now(final=True))
        self.connect("shown", lambda *_a: self.editor.view.grab_focus())

    def edited(self) -> None:
        self.dirty = True
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(SAVE_AFTER_MS, self._tick)

    def _tick(self) -> bool:
        self.timer = 0
        self.save_now()
        return False

    def save_now(self, final: bool = False) -> None:
        """Writes the text; the title renames the file only when leaving, so typing a title doesn't rename at every key."""
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        notes = self.win.notes
        if notes is None or notes.held:
            return
        text = self.editor.text()
        if self.note is None:
            if not self.dirty or not text.strip():
                return
            self.note = notes.new(text)
            self.dirty = False
            self.win.refresh()
            return
        title, body = cn.split_title(text)
        if not self.dirty and (not final or not title or title == self.note.title):
            return
        keep = (title or self.note.title) if final else self.note.title  # the file keeps its name while typing
        try:
            self.note = notes.save(self.note, keep + "\n\n" + body)
        except OSError as exc:
            self.win.toast(f"Not saved: {exc.strerror or exc}")
            return
        self.dirty = False
        self.set_title(self.note.title)
        if final:
            self.win.refresh()

    def outside(self, fresh: Note) -> None:
        """The file changed on disk (another program, sync). Taken as it is unless something here waits to be saved."""
        if self.dirty or fresh.digest == (self.note.digest if self.note else ""):
            return
        self.note = fresh
        self.editor.set_text(cn.editor_text(fresh))

    def copy(self) -> None:
        self.get_clipboard().set(self.editor.text())
        self.win.toast("Copied")

    def files(self) -> None:
        if self.note:
            Gtk.FileLauncher(file=Gio.File.new_for_path(str(self.note.path))).open_containing_folder(self.win, None, None, None)

    def to_bin(self) -> None:
        if self.note is None:
            self.dirty = False
            self.win.nav.pop()
            return

        def yes() -> None:
            self.win.notes.remove(self.note)
            self.note, self.dirty = None, False
            self.editor.set_text("")
            self.win.nav.pop()
            self.win.refresh()
            self.win.toast("Moved to the Bin")

        confirm(self.win, "Move to Bin?", "", "Move to Bin", yes)


# The journal -----------------------------------------------------------------------------------------------------------

class Journal(Gtk.Box):
    """The week's entry: ‹ and › a week back and on, today's heading ready to write under (written only once something is)."""

    def __init__(self, win: "Win"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.day = date.today()
        self.original = ""
        self.dirty, self.timer = False, 0
        bar = Gtk.CenterBox(margin_start=6, margin_end=6, margin_top=4, margin_bottom=4)
        back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Week Before", css_classes=["flat"])
        back.connect("clicked", lambda _b: self.go(-7))
        self.forward = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Week After", css_classes=["flat"])
        self.forward.connect("clicked", lambda _b: self.go(7))
        self.label = Gtk.MenuButton(css_classes=["flat"], always_show_arrow=False)
        bar.set_start_widget(back)
        bar.set_center_widget(self.label)
        bar.set_end_widget(self.forward)
        self.append(bar)
        self.editor = NoteEditor(self.edited, title_line=False)
        self.append(Gtk.ScrolledWindow(child=self.editor, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

    def show_week(self) -> None:
        notes = self.win.notes
        if notes is None:
            return
        note = notes.week(self.day)
        self.original = note.body if note else ""
        this_week = cn.week_of(self.day) == cn.week_of(date.today())
        text = cn.with_today(self.original, date.today()) if this_week and cn.on("day_headings") else self.original
        self.editor.set_text(text)
        self.dirty = False
        lbl = Gtk.Label(label=cn.week_label(self.day), css_classes=["cn-week"])
        self.label.set_child(lbl)
        self.label.set_popover(self.weeks_popover())
        self.forward.set_sensitive(not this_week)
        if this_week:
            end = self.editor.buffer.get_end_iter()
            self.editor.buffer.place_cursor(end)
            GLib.idle_add(lambda: (self.editor.view.scroll_to_iter(self.editor.buffer.get_end_iter(), 0.0, False, 0, 0), False)[1])

    def weeks_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover(has_arrow=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        weeks = [w for w in (self.win.notes.weeks_with_entries() if self.win.notes else []) if w]
        for w in weeks[:30]:
            monday = cn.monday_of(w)
            b = Gtk.Button(label=cn.week_label(monday), css_classes=["flat"])
            b.get_child().set_xalign(0)
            b.connect("clicked", lambda _b, d=monday: (pop.popdown(), self.go_to(d)))
            box.append(b)
        if not weeks:
            box.append(Gtk.Label(label="This Week", css_classes=["dim-label"], margin_top=6, margin_bottom=6, margin_start=12, margin_end=12))
        pop.set_child(Gtk.ScrolledWindow(child=box, propagate_natural_height=True, max_content_height=360,
                                         hscrollbar_policy=Gtk.PolicyType.NEVER))
        return pop

    def go(self, days: int) -> None:
        self.go_to(self.day + timedelta(days=days))

    def go_to(self, day: date) -> None:
        self.save_now()
        self.day = min(day, date.today())
        self.show_week()

    def edited(self) -> None:
        self.dirty = True
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add(SAVE_AFTER_MS, self._tick)

    def _tick(self) -> bool:
        self.timer = 0
        self.save_now()
        return False

    def save_now(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        notes = self.win.notes
        if not self.dirty or notes is None or notes.held:
            return
        text = self.editor.text()
        self.dirty = False
        if not cn.worth_saving(text, self.original, date.today()) and notes.week(self.day) is None:
            return
        try:
            note = notes.write_week(self.day, text)
        except OSError as exc:
            self.win.toast(f"Not saved: {exc.strerror or exc}")
            return
        self.original = note.body

    def outside(self) -> None:
        if not self.dirty and self.win.notes:
            note = self.win.notes.week(self.day)
            if note and note.body != self.original:
                self.show_week()


# The window ------------------------------------------------------------------------------------------------------------

class Win(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Curonote", default_width=460, default_height=640)
        self.set_size_request(360, 420)
        self.notes: cn.Notes | None = None
        self.toasts = Adw.ToastOverlay()
        self.nav = Adw.NavigationView()
        self.toasts.set_child(self.nav)
        self.set_content(self.toasts)

        self.stack = Adw.ViewStack()
        head = Adw.HeaderBar()
        self.switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        head.set_title_widget(self.switcher)
        self.add_button = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="New Note")
        self.add_button.connect("clicked", lambda _b: self.new_note())
        head.pack_start(self.add_button)
        menu = Gio.Menu()
        menu.append("Notes Folder…", "win.folder")
        menu.append("Show in Files", "win.files")
        more = Gio.Menu()
        more.append("Preferences", "win.prefs")
        more.append("Keyboard Shortcuts", "win.keys")
        more.append("About Curonote", "win.about")
        menu.append_section(None, more)
        head.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text="Main Menu", primary=True))
        self.board = board_of(app)
        head.pack_end(BellButton(self.board, only_when_needed=True))  # what happened to the folder lives here, as in every Curo app (István 2026-12-26)
        self.search_button = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text="Search")
        head.pack_end(self.search_button)
        for name, fn in (("folder", self.choose_folder), ("files", self.show_in_files), ("prefs", self.prefs), ("keys", self.keys),
                         ("about", self.about), ("new", self.new_note), ("search", self.toggle_search)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_a, f=fn: f())
            self.add_action(a)
        app.set_accels_for_action("win.new", ["<Control>n"])
        app.set_accels_for_action("win.search", ["<Control>f"])
        app.set_accels_for_action("win.prefs", ["<Control>comma"])

        self.search = Gtk.SearchEntry(placeholder_text="Search Notes", hexpand=True)
        self.search.connect("search-changed", lambda *_a: self.refresh())
        self.searchbar = Gtk.SearchBar(child=Adw.Clamp(child=self.search, maximum_size=520), show_close_button=False)
        self.searchbar.connect_entry(self.search)
        self.search_button.bind_property("active", self.searchbar, "search-mode-enabled",
                                         GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        self.searchbar.set_key_capture_widget(self)
        self.banner = Adw.Banner(button_label="Read Folder Again")
        self.banner.connect("button-clicked", lambda *_a: self.accept_gone())

        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"], margin_start=6, margin_end=6,
                                margin_top=6, margin_bottom=12, valign=Gtk.Align.START)
        self.list.connect("row-activated", lambda _l, r: self.open_note(r.note))
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.list_page = self.stack.add_titled_with_icon(
            Gtk.ScrolledWindow(child=Adw.Clamp(child=self.list_box, maximum_size=640), vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER),
            "notes", "Notes", "document-edit-symbolic")
        self.journal = Journal(self)
        self.journal_page = self.stack.add_titled_with_icon(self.journal, "journal", "Journal", "x-office-calendar-symbolic")
        self.stack.connect("notify::visible-child-name", lambda *_a: self.page_changed())

        self.body = Gtk.Stack()
        tv = Adw.ToolbarView(content=self.body)
        tv.add_top_bar(head)
        tv.add_top_bar(self.searchbar)
        tv.add_top_bar(self.banner)
        self.body.add_named(self.stack, "main")
        self.root_page = Adw.NavigationPage(title="Curonote", tag="main", child=tv)
        self.nav.add(self.root_page)
        self.connect("close-request", self.closing)
        self.reload()
        GLib.timeout_add_seconds(CHECK_DISK_S, self.check_disk)

    # Folder and parts --------------------------------------------------------------------------------------------------

    def reload(self) -> None:
        root = cn.folder()
        st = cn.state(root)
        old = self.body.get_child_by_name("none")
        if old is not None:
            self.body.remove(old)
        if st != "ok":
            self.notes = None if st == "none" else self.notes
            page = status_page("folder-symbolic", "No Notes Folder" if st == "none" else "Notes Folder Missing",
                               "" if st == "none" else str(root), "Choose Folder…", self.choose_folder)
            self.body.add_named(page, "none")
            self.body.set_visible_child_name("none")
            self.add_button.set_sensitive(False)
            self.search_button.set_visible(False)
            return
        self.notes = cn.Notes(root)
        self.notes.load()
        self.bring_waiting()
        self.body.set_visible_child_name("main")
        self.add_button.set_sensitive(True)
        self.apply_parts()
        self.refresh()
        self.journal.show_week()

    def apply_parts(self) -> None:
        journal = cn.on("journal")
        self.journal_page.set_visible(journal)
        self.switcher.set_visible(journal)
        if not journal:
            self.stack.set_visible_child_name("notes")
        self.search_button.set_visible(cn.on("search"))
        if not cn.on("search"):
            self.search_button.set_active(False)

    def page_changed(self) -> None:
        notes_page = self.stack.get_visible_child_name() == "notes"
        self.add_button.set_visible(notes_page)
        self.search_button.set_visible(notes_page and cn.on("search"))
        if not notes_page:
            self.search_button.set_active(False)
            self.journal.show_week()
        else:
            self.journal.save_now()

    def choose_folder(self) -> None:
        def done(dialog, res) -> None:
            try:
                f = dialog.select_folder_finish(res)
            except GLib.Error:
                return
            cfg = config.load()
            cfg.curonote_folder = f.get_path()
            config.save(cfg)
            self.reload()

        root = cn.folder()
        start = root if root and root.is_dir() else Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) or Path.home())
        Gtk.FileDialog(title="Notes Folder", initial_folder=Gio.File.new_for_path(str(start))).select_folder(self, None, done)

    def bring_waiting(self) -> None:
        """Quick notes written before a folder was picked wait in Curo's data folder: they come in now."""
        waiting = paths.data_dir() / "curonote-waiting"
        if not self.notes or not waiting.is_dir():
            return
        came = 0
        for p in sorted(waiting.glob("*.md")):
            try:
                if self.notes.new(p.read_text(encoding="utf-8")):
                    p.unlink()
                    came += 1
            except OSError:
                continue
        if came:
            self.board.note(f"{came} quick notes came into the folder" if came != 1 else "A quick note came into the folder",
                            "They were written before a folder was picked.")

    # The list ----------------------------------------------------------------------------------------------------------

    def refresh(self) -> None:
        child = self.list_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.list_box.remove(child)
            child = nxt
        self.list.remove_all()
        if self.notes is None:
            return
        self.banner.set_title(f"{self.notes.held} notes are gone from the folder" if self.notes.held else "")
        self.banner.set_revealed(bool(self.notes.held))
        query = self.search.get_text().strip() if self.searchbar.get_search_mode() else ""
        shown = self.notes.search(query) if query else self.notes.quick_notes(config.load().curonote_sort)
        if not shown:
            self.list_box.append(empty_state("system-search-symbolic" if query else "document-edit-symbolic",
                                             "No Results" if query else "No Notes", "" if query else "New Note",
                                             None if query else self.new_note))
            return
        for n in shown:
            self.list.append(self.note_row(n))
        self.list_box.append(self.list)

    def note_row(self, n: Note) -> Gtk.ListBoxRow:
        box = Gtk.Box(spacing=12, css_classes=["cn-row"])
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        title = n.title if not n.rel.startswith(cn.JOURNAL + "/") else cn.week_label(cn.monday_of(str(n.meta.get("journal") or n.path.stem)))
        text.append(Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["cn-row-title"]))
        sub = cn.snippet(n)
        if sub:
            text.append(Gtk.Label(label=sub, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["cn-dim"]))
        box.append(text)
        box.append(Gtk.Label(label=when(n.mtime), css_classes=["cn-date"], valign=Gtk.Align.START, margin_top=2))
        row = Gtk.ListBoxRow(child=box)
        row.note = n
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda g, _n, x, y, r=row: self.row_menu(r, x, y))
        row.add_controller(click)
        return row

    def row_menu(self, row: Gtk.ListBoxRow, x: float, y: float) -> None:
        pop = Gtk.Popover(has_arrow=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for label, fn in (("Open", lambda: self.open_note(row.note)),
                          ("Show in Files", lambda: Gtk.FileLauncher(file=Gio.File.new_for_path(str(row.note.path))).open_containing_folder(self, None, None, None)),
                          ("Move to Bin…", lambda: self.bin_note(row.note))):
            b = Gtk.Button(label=label, css_classes=["flat"])
            b.get_child().set_xalign(0)
            b.connect("clicked", lambda _b, f=fn: (pop.popdown(), f()))
            box.append(b)
        pop.set_child(box)
        pop.set_parent(row)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
        pop.connect("closed", lambda p: GLib.idle_add(lambda: (p.unparent(), False)[1]))
        pop.popup()

    def bin_note(self, note: Note) -> None:
        def yes() -> None:
            if self.notes:
                self.notes.remove(note)
                self.refresh()
                self.toast("Moved to the Bin")

        confirm(self, "Move to Bin?", "", "Move to Bin", yes)

    def open_note(self, note: Note) -> None:
        if note.rel.startswith(cn.JOURNAL + "/") and cn.on("journal"):
            self.journal.go_to(cn.monday_of(str(note.meta.get("journal") or note.path.stem)))
            self.stack.set_visible_child_name("journal")
            return
        self.nav.push(NotePage(self, note))

    def new_note(self) -> None:
        if self.notes is None or self.notes.held:
            return
        self.stack.set_visible_child_name("notes")
        self.nav.push(NotePage(self, None))

    def toggle_search(self) -> None:
        if cn.on("search") and self.stack.get_visible_child_name() == "notes":
            self.search_button.set_active(not self.search_button.get_active())

    def accept_gone(self) -> None:
        if self.notes:
            self.notes.accept()
            self.refresh()

    # Disk --------------------------------------------------------------------------------------------------------------

    def check_disk(self) -> bool:
        root = cn.folder()
        if self.notes is None or root is None:
            return True
        if not root.is_dir():
            self.reload()
            return True
        if self.notes.load() or self.notes.held:
            page = self.nav.get_visible_page()
            if isinstance(page, NotePage) and page.note:
                fresh = self.notes.store.get(page.note.rel)
                if fresh:
                    page.outside(fresh)
            self.journal.outside()
            self.refresh()
        return True

    def closing(self, *_a) -> bool:
        page = self.nav.get_visible_page()
        if isinstance(page, NotePage):
            page.save_now(final=True)
        self.journal.save_now()
        return False

    # Dialogs -----------------------------------------------------------------------------------------------------------

    def show_in_files(self) -> None:
        root = cn.folder()
        if root and root.is_dir():
            Gtk.FileLauncher(file=Gio.File.new_for_path(str(root))).launch(self, None, None, None)

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=esc(text), timeout=3))
        if text.startswith("Not saved"):  # a problem also stays in the bell after the toast goes
            self.board.note("Not saved", text.removeprefix("Not saved: "), problem=True, key="save")

    def prefs(self) -> None:
        Prefs(self).present(self)

    def keys(self) -> None:
        shortcuts_dialog([("Notes", [("New note", "<Control>n"), ("Search", "<Control>f"), ("Save now", "<Control>s"), ("Back", "<Alt>Left")]),
                          ("General", [("Preferences", "<Control>comma"), ("Quit", "<Control>q")])]).present(self)

    def about(self) -> None:
        from .. import __version__

        Adw.AboutDialog(application_name="Curonote", application_icon=APP_ID, version=__version__).present(self)


class Prefs(Adw.PreferencesDialog):
    """Titles only: the folder, the order and size, then every part as a switch."""

    def __init__(self, win: Win):
        super().__init__(title="Preferences")
        self.win = win
        cfg = config.load()
        page = Adw.PreferencesPage(title="General", icon_name="preferences-system-symbolic")
        g = Adw.PreferencesGroup()
        self.folder_row = Adw.ActionRow(title="Folder", subtitle=esc(cfg.curonote_folder or "None"), activatable=True)
        self.folder_row.add_suffix(Gtk.Image(icon_name="folder-open-symbolic"))
        self.folder_row.connect("activated", lambda *_a: (self.close(), win.choose_folder()))
        g.add(self.folder_row)
        sort = Adw.ComboRow(title="Order", model=Gtk.StringList.new(["Last Changed", "Name", "Made"]))
        keys = ["changed", "name", "created"]
        sort.set_selected(keys.index(cfg.curonote_sort) if cfg.curonote_sort in keys else 0)
        sort.connect("notify::selected", lambda r, _p: self.set("curonote_sort", keys[r.get_selected()]))
        g.add(sort)
        size = Adw.SpinRow.new_with_range(9, 24, 1)
        size.set_title("Text Size")
        size.set_value(cfg.curonote_size)
        size.connect("notify::value", lambda r, _p: self.set("curonote_size", int(r.get_value()), restyle=True))
        g.add(size)
        page.add(g)
        parts = Adw.PreferencesGroup(title="Parts")
        for key, label in cn.PARTS.items():
            parts.add(switch(label, cfg.curonote.get(key, True), lambda v, k=key: self.part(k, v)))
        page.add(parts)
        self.add(page)

    def set(self, key: str, value: Any, restyle: bool = False) -> None:
        cfg = config.load()
        setattr(cfg, key, value)
        config.save(cfg)
        if restyle:
            self.win.get_application().restyle()
        self.win.refresh()

    def part(self, key: str, value: bool) -> None:
        cfg = config.load()
        cfg.curonote[key] = value
        config.save(cfg)
        self.win.apply_parts()
        self.win.refresh()
        if key in ("faint", "day_headings"):
            self.win.journal.show_week()


# The quick note window -------------------------------------------------------------------------------------------------

class QuickWindow(Adw.Window):
    """Write, then Ctrl+Enter or Save. Closing it with text saves too; nothing typed is lost, even with no folder picked yet."""

    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Quick Note", default_width=440, default_height=300)
        head = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _b: self.discard())
        save = Gtk.Button(label="Save", css_classes=["suggested-action"])
        save.connect("clicked", lambda _b: self.finish())
        head.pack_start(cancel)
        head.pack_end(save)
        self.editor = NoteEditor(lambda: None)
        tv = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.editor, vexpand=True))
        tv.add_top_bar(head)
        self.set_content(tv)
        shortcut(self, [("<Control>Return", self.finish), ("Escape", self.finish)], Gtk.ShortcutScope.GLOBAL)
        self.connect("close-request", self.keep)
        self.done = False
        self.editor.view.grab_focus()

    def discard(self) -> None:
        self.done = True
        self.close()

    def finish(self) -> None:
        self.keep()
        self.done = True
        self.close()

    def keep(self, *_a) -> bool:
        text = self.editor.text()
        if self.done or not text.strip():
            return False
        root = cn.folder()
        if cn.state(root) == "ok":
            notes = cn.Notes(root)
            notes.load()
            notes.new(text)
        else:
            waiting = paths.data_dir() / "curonote-waiting"
            waiting.mkdir(parents=True, exist_ok=True)
            (waiting / f"{time.strftime('%Y%m%d-%H%M%S')}.md").write_text(text, encoding="utf-8")
        for w in self.get_application().get_windows():
            if isinstance(w, Win):
                w.check_disk()
        return False


# The application -------------------------------------------------------------------------------------------------------

class App(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.quick_only = False
        self.provider: Gtk.CssProvider | None = None
        for name, fn in (("quick", self.quick), ("quit", self.quit)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_a, f=fn: f())
            self.add_action(a)
        self.set_accels_for_action("app.quit", ["<Control>q"])

    def restyle(self) -> None:
        display = Gdk.Display.get_default()
        if display is None:
            return
        if self.provider is not None:
            Gtk.StyleContext.remove_provider_for_display(display, self.provider)
        self.provider = Gtk.CssProvider()
        self.provider.load_from_string(css())
        Gtk.StyleContext.add_provider_for_display(display, self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        register_fonts()
        self.restyle()
        try:
            from .curodemic import GtkSource

            if GtkSource is not None:
                GtkSource.init()
        except Exception:  # noqa: BLE001
            pass
        app_icon(APP_ID)

    def win(self) -> Win:
        return next((w for w in self.get_windows() if isinstance(w, Win)), None) or Win(self)

    def do_activate(self) -> None:
        if self.quick_only:
            self.quick_only = False
            self.quick()
            return
        self.win().present()

    def quick(self) -> None:
        if not cn.on("quick"):
            self.win().present()
            self.win().new_note()
            return
        QuickWindow(self).present()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not new_enough():
        raise SystemExit(f"Curonote needs libadwaita 1.7 or newer (this system has {Adw.MAJOR_VERSION}.{Adw.MINOR_VERSION}).")
    app = App()
    if argv[:1] == ["quick"]:
        app.register(None)
        if app.get_is_remote():
            app.activate_action("quick", None)
            return 0
        app.quick_only = True
    return app.run([sys.argv[0]])


if __name__ == "__main__":
    raise SystemExit(main())
