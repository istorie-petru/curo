"""The bell in every desktop app's header bar, beside the main menu (István 2026-12-26: "like Android and web have now").

What an app is reading, refreshing, loading or downloading lives here instead of spinners in the header and toasts in the
corner. Two tabs, as on the web and on the phone:

- Notifications: things to know (offline, highlights waiting, the service stopped). Each is a card; a click marks it read
  and opens its whole text. A note with a key replaces the one before it (one "Offline", not ten) and goes when dropped.
- Processes: work in progress (a sync, the music folder read, downloads), a card each with its progress. A short load that
  ends well leaves no card; a long one stays as "Finished" until cleared; one that fails stays and also shows one toast.

The button carries the unread count and a dot while something runs. `Board` holds the lines and can be fed from any thread;
a window shows it with `BellButton(board)` and hears failures through `board.on_failed`.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

KEEP_NOTES = 50
KEEP_DONE = 20

CSS = """
.cb-count { background-color: @accent_bg_color; color: @accent_fg_color; border-radius: 999px; min-width: 12px;
            min-height: 12px; padding: 0 3px; font-size: 6.5pt; font-weight: 400; }
.cb-busy { background-color: @accent_color; border-radius: 999px; min-width: 6px; min-height: 6px;
           animation: cb-busy 1.4s ease-in-out infinite; }
@keyframes cb-busy { 0% { opacity: .35; } 50% { opacity: 1; } 100% { opacity: .35; } }
.cb-card { padding: 10px 12px; }
.cb-card.cb-read { background-color: alpha(currentColor, .03); box-shadow: none; }
.cb-icon { border-radius: 999px; min-width: 32px; min-height: 32px; background-color: alpha(@accent_bg_color, .15);
           color: @accent_color; }
.cb-icon.cb-problem { background-color: alpha(@error_bg_color, .15); color: @error_color; }
.cb-dot { background-color: @accent_color; border-radius: 999px; min-width: 8px; min-height: 8px; }
.cb-when { font-size: 9pt; }
.cb-pop button, .cb-pop togglebutton, .cb-pop toggle { font-weight: 400; }
.cf-opt { border-radius: 999px; padding: 2px 12px; min-height: 26px; }
"""


def when_text(at: datetime, now: datetime | None = None) -> str:
    """'14:05' today, '3 Dec, 14:05' before."""
    now = now or datetime.now()
    clock = at.strftime("%H:%M")
    return clock if at.date() == now.date() else f"{at.day} {at.strftime('%b')}, {clock}"


@dataclass
class Note:
    title: str
    body: str = ""
    problem: bool = False
    key: str = ""
    at: datetime = field(default_factory=datetime.now)
    read: bool = False
    action: tuple[str, Callable[[], None]] | None = None
    id: int = 0


@dataclass
class Run:
    title: str
    board: "Board"
    total: int = 0
    done: int = 0
    note: str = ""
    key: str = ""
    keep: bool = False
    state: str = "running"  # running, finished, failed
    message: str = ""
    at: datetime = field(default_factory=datetime.now)
    ended: datetime | None = None
    stop: Callable[[], None] | None = None
    id: int = 0

    def step(self, done: int | None = None, total: int | None = None, note: str | None = None) -> None:
        with self.board.lock:
            if done is not None:
                self.done = done
            if total is not None:
                self.total = total
            if note is not None:
                self.note = note
        self.board.changed()

    def finish(self, message: str = "", keep: bool | None = None) -> None:
        """Ended well. A short load (keep False) leaves no card; a long one stays as Finished."""
        self.board.end(self, "finished", message, self.keep if keep is None else keep)

    def fail(self, message: str) -> None:
        self.board.end(self, "failed", message, True)


class Board:
    """The bell's lines for one app. Every change is told to the listeners on the main loop, so threads may call in."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.notes: list[Note] = []
        self.runs: list[Run] = []
        self.listeners: list[Callable[[], None]] = []
        self.on_failed: list[Callable[[Run], None]] = []
        self.next_id = 0
        self.pending = False

    # feeding it

    def note(self, title: str, body: str = "", problem: bool = False, key: str = "",
             action: tuple[str, Callable[[], None]] | None = None) -> Note:
        """A notification. With a key it replaces the one before it with that key, and stays read if nothing changed."""
        with self.lock:
            old = next((n for n in self.notes if key and n.key == key), None)
            if old is not None and (old.title, old.body, old.problem) == (title, body, problem):
                return old
            if old is not None:
                self.notes.remove(old)
            self.next_id += 1
            n = Note(title, body, problem, key, action=action, id=self.next_id)
            self.notes.insert(0, n)
            del self.notes[KEEP_NOTES:]
        self.changed()
        return n

    def drop(self, key: str) -> None:
        with self.lock:
            before = len(self.notes)
            self.notes = [n for n in self.notes if n.key != key]
            gone = len(self.notes) != before
        if gone:
            self.changed()

    def start(self, title: str, total: int = 0, key: str = "", keep: bool = False, note: str = "",
              stop: Callable[[], None] | None = None) -> Run:
        """A process. With a key a second start while the first still runs hands back the first."""
        with self.lock:
            same = next((r for r in self.runs if key and r.key == key and r.state == "running"), None)
            if same is not None:
                return same
            if key:  # the last finished card of the same work goes: the new run takes its place
                self.runs = [r for r in self.runs if r.key != key]
            self.next_id += 1
            r = Run(title, self, total=total, key=key, keep=keep, note=note, stop=stop, id=self.next_id)
            self.runs.insert(0, r)
        self.changed()
        return r

    def end(self, run: Run, state: str, message: str, keep: bool) -> None:
        with self.lock:
            if run.state != "running":
                return
            run.state, run.message, run.ended, run.stop = state, message, datetime.now(), None
            if not keep and run in self.runs:
                self.runs.remove(run)
            done = [r for r in self.runs if r.state != "running"]
            for old in done[KEEP_DONE:]:
                self.runs.remove(old)
        if state == "failed":
            GLib.idle_add(lambda: ([fn(run) for fn in list(self.on_failed)], False)[1])
        self.changed()

    # the person's answers

    def read(self, note: Note | None = None) -> None:
        with self.lock:
            for n in self.notes:
                if note is None or n is note:
                    n.read = True
        self.changed()

    def clear_read(self) -> None:
        with self.lock:
            self.notes = [n for n in self.notes if not n.read]
        self.changed()

    def remove(self, run: Run) -> None:
        with self.lock:
            if run in self.runs and run.state != "running":
                self.runs.remove(run)
        self.changed()

    def clear_finished(self) -> None:
        with self.lock:
            self.runs = [r for r in self.runs if r.state == "running"]
        self.changed()

    # reading it

    @property
    def unread(self) -> int:
        with self.lock:
            return sum(1 for n in self.notes if not n.read)

    @property
    def running(self) -> int:
        with self.lock:
            return sum(1 for r in self.runs if r.state == "running")

    def listen(self, fn: Callable[[], None]) -> None:
        self.listeners.append(fn)

    def unlisten(self, fn: Callable[[], None]) -> None:
        if fn in self.listeners:
            self.listeners.remove(fn)

    def changed(self) -> None:
        """Listeners hear it once on the main loop, however many changes came meanwhile."""
        with self.lock:
            if self.pending:
                return
            self.pending = True

        def tell() -> bool:
            with self.lock:
                self.pending = False
            for fn in list(self.listeners):
                fn()
            return False

        GLib.idle_add(tell)


def board_of(app) -> Board:
    """One board per application, shared by its windows."""
    b = getattr(app, "bell_board", None)
    if b is None:
        b = Board()
        app.bell_board = b
    return b


_styled: set[int] = set()
ICONS = Path(__file__).with_name("icons")  # the few symbolic icons GNOME's theme lacks (a filter's funnel)


def style() -> None:
    """The bell's look and the app's own icons, once per display."""
    display = Gdk.Display.get_default()
    if display is None or id(display) in _styled:
        return
    _styled.add(id(display))
    p = Gtk.CssProvider()
    p.load_from_string(CSS)
    Gtk.StyleContext.add_provider_for_display(display, p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
    Gtk.IconTheme.get_for_display(display).add_search_path(str(ICONS))


def badged(icon_name: str) -> tuple[Gtk.Overlay, Gtk.Label, Gtk.Box]:
    """A header icon with a count at its top right and a dot at its bottom right (both hidden until set)."""
    style()
    icon = Gtk.Image(icon_name=icon_name, margin_start=4, margin_end=10, margin_top=7, margin_bottom=3)
    count = Gtk.Label(css_classes=["cb-count"], halign=Gtk.Align.END, valign=Gtk.Align.START, visible=False, can_target=False)
    dot = Gtk.Box(css_classes=["cb-busy"], halign=Gtk.Align.END, valign=Gtk.Align.END, visible=False, can_target=False)
    over = Gtk.Overlay(child=icon)
    over.add_overlay(count)
    over.add_overlay(dot)
    return over, count, dot


class BellButton(Gtk.MenuButton):
    """The bell: the count of unread notifications on it, a dot while a process runs, the two tabs in its popover."""

    def __init__(self, board: Board, only_when_needed: bool = False):
        """only_when_needed: a small window (Curonote) shows the bell only while it holds something, as the web's narrow header."""
        super().__init__(tooltip_text="Notifications", valign=Gtk.Align.CENTER, has_frame=False)
        self.board = board
        self.only_when_needed = only_when_needed
        self.tab = "notes"
        over, self.count, self.busy = badged("preferences-system-notifications-symbolic")
        self.set_child(over)

        self.pop = Gtk.Popover()
        self.set_popover(self.pop)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, width_request=360, margin_top=6, margin_bottom=6,
                      margin_start=6, margin_end=6, css_classes=["cb-pop"])
        self.toggles = Adw.ToggleGroup(css_classes=["round"], homogeneous=True)
        self.toggles.add(Adw.Toggle(name="notes", label="Notifications"))
        self.toggles.add(Adw.Toggle(name="runs", label="Processes"))
        self.toggles.connect("notify::active-name", lambda *_a: self.switch(self.toggles.get_active_name()))
        box.append(self.toggles)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.scroll = Gtk.ScrolledWindow(child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                         max_content_height=460)
        box.append(self.scroll)
        self.foot = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        box.append(self.foot)
        self.pop.set_child(box)
        self.pop.connect("show", lambda *_a: self.opened())

        board.listen(self.paint)
        self.connect("destroy", lambda *_a: board.unlisten(self.paint))
        self.paint()

    def opened(self) -> None:
        b = self.board
        self.switch("runs" if not b.unread and b.running else "notes")

    def switch(self, tab: str | None) -> None:
        if not tab:
            return
        self.tab = tab
        if self.toggles.get_active_name() != tab:
            self.toggles.set_active_name(tab)
        self.fill()

    def paint(self) -> None:
        n = self.board.unread
        self.count.set_label("99+" if n > 99 else str(n))
        self.count.set_visible(n > 0)
        self.busy.set_visible(self.board.running > 0)
        if self.only_when_needed:
            with self.board.lock:
                self.set_visible(bool(self.board.notes or self.board.runs))
        bits = [f"{n} unread" if n else "", "working" if self.board.running else ""]
        self.set_tooltip_text("Notifications" + (": " + ", ".join(b for b in bits if b) if any(bits) else ""))
        if self.pop.get_visible():
            self.fill()

    # the popover

    def fill(self) -> None:
        while (c := self.list.get_first_child()) is not None:
            self.list.remove(c)
        while (c := self.foot.get_first_child()) is not None:
            self.foot.remove(c)
        b = self.board
        with b.lock:
            notes, runs = list(b.notes), list(b.runs)
        if self.tab == "notes":
            for n in notes:
                self.list.append(self.note_card(n))
            if not notes:
                self.list.append(self.empty("No Notifications"))
            self.foot_button("Mark All Read", b.read, any(not n.read for n in notes))
            self.foot_button("Clear Read", b.clear_read, any(n.read for n in notes))
        else:
            for r in runs:
                self.list.append(self.run_card(r))
            if not runs:
                self.list.append(self.empty("Nothing Running"))
            self.foot_button("Clear Finished", b.clear_finished, any(r.state != "running" for r in runs))

    def empty(self, text: str) -> Gtk.Widget:
        return Gtk.Label(label=text, css_classes=["dim-label"], margin_top=40, margin_bottom=40)

    def foot_button(self, label: str, fn: Callable[[], None], sensitive: bool) -> None:
        btn = Gtk.Button(label=label, css_classes=["flat"], sensitive=sensitive)
        btn.connect("clicked", lambda *_a: fn())
        self.foot.append(btn)

    def card(self, icon: str, problem: bool, read: bool = False) -> tuple[Gtk.Box, Gtk.Box]:
        row = Gtk.Box(spacing=12, css_classes=["card", "cb-card"] + (["cb-read"] if read else []))
        ic = Gtk.Image(icon_name=icon, css_classes=["cb-icon"] + (["cb-problem"] if problem else []), valign=Gtk.Align.START)
        row.append(ic)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        row.append(text)
        return row, text

    def label(self, text: str, classes: list[str] | None = None, lines: int = 2) -> Gtk.Label:
        lab = Gtk.Label(label=text, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=classes or [],
                        max_width_chars=36, lines=lines, ellipsize=Pango.EllipsizeMode.END if lines > 0 else Pango.EllipsizeMode.NONE)
        return lab

    def note_card(self, n: Note) -> Gtk.Widget:
        row, text = self.card("dialog-warning-symbolic" if n.problem else "preferences-system-notifications-symbolic", n.problem, n.read)
        text.append(self.label(n.title))
        body = self.label(n.body, ["dim-label"]) if n.body else None
        if body is not None:
            text.append(body)
        text.append(Gtk.Label(label=when_text(n.at), xalign=0, css_classes=["dim-label", "cb-when"]))
        if n.action is not None:
            label, fn = n.action
            act = Gtk.Button(label=label, halign=Gtk.Align.START, css_classes=["pill", "small"], margin_top=4)
            act.connect("clicked", lambda *_a: (self.board.read(n), self.pop.popdown(), fn()))
            text.append(act)
        if not n.read:
            row.append(Gtk.Box(css_classes=["cb-dot"], valign=Gtk.Align.CENTER))

        def clicked(*_a) -> None:  # a click opens the whole text and marks it read
            if body is not None:
                body.set_lines(-1)
                body.set_ellipsize(Pango.EllipsizeMode.NONE)
            self.board.read(n)

        click = Gtk.GestureClick()
        click.connect("released", clicked)
        row.add_controller(click)
        return row

    def run_card(self, r: Run) -> Gtk.Widget:
        failed, running = r.state == "failed", r.state == "running"
        icon = "dialog-warning-symbolic" if failed else ("content-loading-symbolic" if running else "object-select-symbolic")
        row, text = self.card(icon, failed)
        text.append(self.label(r.title))
        if running:
            bar = Gtk.ProgressBar(margin_top=4, margin_bottom=4)
            if r.total > 0:
                bar.set_fraction(max(0.0, min(1.0, r.done / r.total)))
            else:
                bar.pulse()
                GLib.timeout_add(400, lambda: (bar.pulse(), bar.get_mapped())[1])
            text.append(bar)
        if running and r.total > 0:
            detail = f"{r.done:,} / {r.total:,}" + (f" · {r.note}" if r.note else "")
        elif running:
            detail = r.note
        else:
            detail = r.message or ("Did not finish" if failed else "Finished")
        if detail:
            text.append(self.label(detail, ["error"] if failed else ["dim-label"]))
        text.append(Gtk.Label(label=when_text(r.ended or r.at), xalign=0, css_classes=["dim-label", "cb-when"]))
        if running and r.stop is not None:
            stop = Gtk.Button(label="Stop", valign=Gtk.Align.CENTER, css_classes=["flat"])
            stop.connect("clicked", lambda *_a: r.stop and r.stop())
            row.append(stop)
        if not running:  # a click on a finished card takes it away
            click = Gtk.GestureClick()
            click.connect("released", lambda *_a: self.board.remove(r))
            row.add_controller(click)
        return row


def toast_failures(board: Board, toasts: Adw.ToastOverlay) -> None:
    """A process that failed shows one toast too (as on the web); the card stays in the bell."""
    from .widgets import esc

    def failed(run: Run) -> None:
        if toasts.get_root() is not None and toasts.get_mapped():
            toasts.add_toast(Adw.Toast(title=esc(f"{run.title}: {run.message}" if run.message else run.title), timeout=4))

    board.on_failed.append(failed)
    toasts.connect("destroy", lambda *_a: failed in board.on_failed and board.on_failed.remove(failed))
