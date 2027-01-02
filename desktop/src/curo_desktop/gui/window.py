"""Curo for GNOME, the window (GTK 4 + libadwaita 1.7 or newer). Tabs in the header bar, three of them:

- Overview: today in the Secretariat's format (events, tasks due today and this week, habits you tick right there; a click shows a habit's details),
- Upcoming: the same rows for the next two weeks, day by day,
- Manage: folders (keep, open, server-only parts, a paused folder's answers, pairing) and storage.

Everything else is in Settings (settings.py). The same service, cache and files as the command line and the text interface.
"""

from __future__ import annotations

import os
from pathlib import Path
from datetime import date, datetime, timedelta
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

from .. import __version__, activity, config, tokens  # noqa: E402
from ..cache import Cache  # noqa: E402
from .bell import BellButton, board_of, toast_failures  # noqa: E402
from .widgets import Group, background, button_row, confirm, empty_state, esc, flat_button, new_enough, open_path, row, status_page, switch  # noqa: E402

APP_ID = "org.curo.Secretary"


def seen_words(iso: str, what: str = "last seen") -> str:
    """"Last seen 14:05", "synced 3 Dec, 09:30"; "Not reached yet" for never."""
    from datetime import datetime

    from .bell import when_text

    try:
        at = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return "Not reached yet" if what == "last seen" else ""
    at = at.astimezone().replace(tzinfo=None) if at.tzinfo else at
    text = f"{what} {when_text(at)}"
    return text[:1].upper() + text[1:] if what == "last seen" else text
PAGES = (("overview", "Overview", "go-home-symbolic"), ("upcoming", "Upcoming", "x-office-calendar-symbolic"),
         ("manage", "Manage", "folder-remote-symbolic"))
LEVELS = (("active", "To Do", "radio-symbolic"), ("in_progress", "In Progress", "radio-mixed-symbolic"),
          ("waiting", "Waiting", "media-playback-pause-symbolic"), ("done", "Done", "object-select-symbolic"))
LEVEL = {key: (label, icon) for key, label, icon in LEVELS}
BIG_TARGET = 20  # above this, + asks for an amount instead of adding one
# The web's tag colours (routers/labels.py CAL_COLOR_HEX), so a tag has the same colour in both.
TAG_COLORS = {
    "red": "#c35045", "orange": "#a1672b", "yellow": "#b59b33", "lime": "#96a93e", "green": "#398156", "mint": "#278172",
    "teal": "#2a7f91", "cyan": "#2c7d9f", "blue": "#3778bd", "indigo": "#575dcf", "purple": "#8a56c1", "magenta": "#ac4e93",
    "pink": "#be4e77", "brown": "#8b713f", "gray": "#70767d", "slate": "#5b6b7d", "coral": "#fea387", "amber": "#e6b463",
    "sage": "#a8c7ad", "sky": "#6cc9fd", "violet": "#bcb2fe", "plum": "#eca1db", "rose": "#fd9eb0", "sand": "#cabca1",
}
DAYS = (("MO", "Mon"), ("TU", "Tue"), ("WE", "Wed"), ("TH", "Thu"), ("FR", "Fri"), ("SA", "Sat"), ("SU", "Sun"))
CSS = """
.hero-name { font-size: 24pt; font-weight: 700; }
.when { font-size: 0.9em; font-feature-settings: "tnum"; opacity: 0.6; }
.when.late { color: var(--error-color); opacity: 1; }
.lead, menubutton.lead > button { min-width: 32px; min-height: 32px; padding: 0; border-radius: 999px; box-shadow: none;
        background-color: color-mix(in srgb, currentColor 8%, transparent); }
button.lead:hover, menubutton.lead > button:hover { background-color: color-mix(in srgb, currentColor 15%, transparent); }
.lead.on, menubutton.lead.on > button { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }
.heat { min-width: 12px; min-height: 12px; border-radius: 3px; background-color: color-mix(in srgb, currentColor 9%, transparent); }
.heat.done { background-color: var(--accent-bg-color); }
.heat.part { background-color: color-mix(in srgb, var(--accent-bg-color) 45%, transparent); }
.heat.future { background-color: transparent; }
.heat.today { box-shadow: 0 0 0 1.5px var(--accent-color); }
.week-dot { min-width: 8px; min-height: 8px; border-radius: 999px; background-color: color-mix(in srgb, currentColor 14%, transparent); }
.week-dot.done { background-color: var(--accent-bg-color); }
.week-dot.part { background-color: color-mix(in srgb, var(--accent-bg-color) 45%, transparent); }
.week-dot.off { background-color: transparent; border: 1px dashed color-mix(in srgb, currentColor 25%, transparent); }
row.past { opacity: 0.55; }
.day-chip { min-width: 40px; padding: 4px 0; }
.dtf-button { font-feature-settings: "tnum"; }
.dtf-title { font-weight: 600; }
.dtf-dow { font-size: 0.8em; opacity: 0.55; padding: 4px 0; }
.dtf-day { min-width: 34px; min-height: 34px; padding: 0; border-radius: 8px; font-feature-settings: "tnum"; }
.dtf-day.outside { opacity: 0.45; }
.dtf-day.today { box-shadow: inset 0 0 0 1.5px var(--accent-color); }
.dtf-day.selected { background-color: color-mix(in srgb, var(--accent-bg-color) 30%, transparent); box-shadow: none; }
.dtf-foot { border-top: 1px solid color-mix(in srgb, currentColor 12%, transparent); padding-top: 4px; }
.dtf-link { color: var(--accent-color); }
.dtf-times { background: none; }
.dtf-opt { border-radius: 8px; font-feature-settings: "tnum"; }
.dtf-opt.selected { background-color: color-mix(in srgb, var(--accent-bg-color) 30%, transparent); }
.dtf-dur { font-size: 0.8em; opacity: 0.55; }
""" + "".join(f".week-dot.tag-{k} {{ background-color: {v}; }}\n"
                f".lead.c-{k} {{ background-color: color-mix(in srgb, {v} 24%, transparent); }}\n" for k, v in TAG_COLORS.items()) + """
row.entry > box.header > .editable-area > .edit-icon { opacity: 0; min-width: 0; padding: 0; margin: 0; -gtk-icon-size: 1px; }
"""


def greeting(now: datetime | None = None) -> str:
    h = (now or datetime.now()).hour
    return "Good morning" if 5 <= h < 12 else "Good afternoon" if 12 <= h < 18 else "Good evening"


def scroller(child: Gtk.Widget, width: int = 1000) -> Gtk.ScrolledWindow:
    clamp = Adw.Clamp(maximum_size=width, tightening_threshold=min(width, 700), child=child)
    return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)


def vbox(spacing: int = 24, **kw) -> Gtk.Box:
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, **kw)


def column() -> Gtk.Box:
    return vbox(28, margin_top=24, margin_bottom=36, margin_start=16, margin_end=16)


def boxed() -> Gtk.ListBox:
    return Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], valign=Gtk.Align.START)


def section(parent: Gtk.Box, title: str, child: Gtk.Widget | None = None, suffix: Gtk.Widget | None = None) -> Gtk.Widget:
    """A heading with its list right under it; returns the list (a new boxed list unless one is given). Every heading is
    the same height, with or without its + button, so lists side by side start level."""
    inner = vbox(10)
    head = Gtk.Box(spacing=6, height_request=34)
    head.append(Gtk.Label(label=title, xalign=0, hexpand=True, valign=Gtk.Align.CENTER, css_classes=["heading"]))
    if suffix:
        head.append(suffix)
    inner.append(head)
    child = child or boxed()
    inner.append(child)
    parent.append(inner)
    return child


def empty(box: Gtk.Box) -> None:
    while (child := box.get_first_child()) is not None:
        box.remove(child)


def when_label(text: str, late: bool = False, tooltip: str = "") -> Gtk.Label:
    """An hour or a day on the right of a row: plain text, no background; red when it is late."""
    return Gtk.Label(label=text, valign=Gtk.Align.CENTER, css_classes=["when"] + (["late"] if late else []),
                     tooltip_text=tooltip or None)


TAG_ICON_DIR = Path(__file__).with_name("tag_icons")  # the web's icons, copied by scripts/copy_tag_icons.py
_TEXTURES: dict[tuple[str, str, int], Gdk.Texture | None] = {}


def tag_icon(t: dict[str, Any], size: int = 16) -> Gdk.Texture | None:
    """The tag's icon as on the web, drawn in its colour; an icon the app doesn't have is the web's own stand-in, "tag"."""
    name = t.get("icon") or ""
    if not name:
        return None
    color = TAG_COLORS.get(t.get("color") or "", TAG_COLORS["gray"])
    key = (name, color, size)
    if key not in _TEXTURES:
        path = TAG_ICON_DIR / f"{name}.svg"
        if not path.exists():
            path = TAG_ICON_DIR / "tag.svg"
        px = size * 2  # sharp on a HiDPI screen; the image draws it at `size`
        svg = path.read_text(encoding="utf-8").replace("currentColor", color).replace(
            'width="24" height="24"', f'width="{px}" height="{px}"', 1)
        try:
            _TEXTURES[key] = Gdk.Texture.new_from_bytes(GLib.Bytes.new(svg.encode()))
        except GLib.Error:
            _TEXTURES[key] = None
    return _TEXTURES[key]


_TAG_MAP: tuple[str, dict[str, dict[str, Any]]] = ("", {})


def tag_map(cache: Cache) -> dict[str, dict[str, Any]]:
    """Tag name -> {color, icon, space}, from the list kept at each sync."""
    global _TAG_MAP
    import json

    raw = cache.meta("tags", "") or "[]"
    if raw != _TAG_MAP[0]:
        try:
            _TAG_MAP = (raw, {t["name"]: t for t in json.loads(raw)})
        except (ValueError, KeyError, TypeError):
            _TAG_MAP = (raw, {})
    return _TAG_MAP[1]


def lead_mark(tag: dict[str, Any] | None, fallback: str, tooltip: str = "") -> Gtk.Image:
    """The circle on the left of a row that shows what the row is: an event's first tag, its icon in its colour."""
    color = (tag or {}).get("color") or ""
    img = Gtk.Image(valign=Gtk.Align.CENTER, pixel_size=16, tooltip_text=tooltip or None,
                    css_classes=["lead"] + ([f"c-{color}"] if tag and color in TAG_COLORS else []))
    texture = tag_icon(tag) if tag else None
    if texture is not None:
        img.set_from_paintable(texture)
    else:
        img.set_from_icon_name(fallback)
    return img


def tag_marks(cache: Cache, names: list[str]) -> list[Gtk.Widget]:
    """Small coloured tag icons for the right of a row; a tag without an icon is a coloured dot."""
    look = tag_map(cache)
    out: list[Gtk.Widget] = []
    for n in names[:3]:
        t = look.get(n, {})
        color = t.get("color") if t.get("color") in TAG_COLORS else ""
        texture = tag_icon(t, 14)
        if texture is not None:
            out.append(Gtk.Image(paintable=texture, pixel_size=14, valign=Gtk.Align.CENTER, tooltip_text=n))
        else:
            out.append(Gtk.Box(css_classes=["week-dot", f"tag-{color}" if color else "done"], valign=Gtk.Align.CENTER,
                               tooltip_text=n))
    return out


def day_words(day: str) -> str:
    d = date.fromisoformat(day[:10])
    t = date.today()
    if d == t:
        return "Today"
    if d == t + timedelta(days=1):
        return "Tomorrow"
    if d == t - timedelta(days=1):
        return "Yesterday"
    return d.strftime("%a %-d %b") if abs((d - t).days) > 6 else d.strftime("%A")


def clock(value: str) -> str:
    c = (value or "")[11:16]
    return "" if c in ("", "23:59") else c


def _num(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    return str(int(f)) if f == int(f) else f"{f:g}"


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Secretary", default_width=1080, default_height=760, width_request=360, height_request=420)
        self.cfg = config.load()
        self.cache = Cache()
        self.syncing = False
        self.folder_sig = None
        self.pushing = False
        self.waiting_toasts: list[tuple[str, Callable[[], None] | None]] = []
        self.storage_info: dict | None = None
        self.wide = True

        self.stack = Adw.ViewStack(enable_transitions=True)
        self.pages: dict[str, Gtk.Box] = {}
        for key, label, icon in PAGES:
            self.pages[key] = vbox(0)
            self.stack.add_titled_with_icon(self.pages[key], key, label, icon)
        self.stack.connect("notify::visible-child-name", lambda *_: self.page_shown())

        self.head = Adw.HeaderBar()
        self.switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        self.head.set_title_widget(self.switcher)
        add = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="New Task, Event or Habit (Ctrl+N)")
        add.connect("clicked", lambda _b: self.new_item())
        self.head.pack_start(add)
        menu = Gio.Menu()
        menu.append("Activity", "app.activity")
        menu.append("Settings", "app.settings")
        more = Gio.Menu()
        more.append("Keyboard Shortcuts", "app.shortcuts")
        more.append("About Curodesk", "app.about")
        menu.append_section(None, more)
        self.head.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, primary=True, tooltip_text="Main Menu"))
        # syncing, the service's state and folder moves live in the bell beside the menu (István 2026-12-26), not a spinner
        self.board = board_of(app)
        self.head.pack_end(BellButton(self.board))
        self.sync_button = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Sync Now (Ctrl+R)")
        self.sync_button.connect("clicked", lambda _b: self.sync())
        # a click on the page around a dialog closes it, as Cancel would; with something typed it asks first
        outside = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        outside.connect("pressed", self.click_outside)
        self.add_controller(outside)
        self.head.pack_end(self.sync_button)

        self.banner = Adw.Banner(button_label="Answer")
        self.banner.connect("button-clicked", lambda _b: self.banner_clicked())
        bar = Adw.ViewSwitcherBar(stack=self.stack)
        view = Adw.ToolbarView(content=self.stack)
        view.add_top_bar(self.head)
        view.add_top_bar(self.banner)
        view.add_bottom_bar(bar)
        self.toasts = Adw.ToastOverlay(child=view)
        self.set_content(self.toasts)
        toast_failures(self.board, self.toasts)

        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        narrow.add_setter(self.head, "title-widget", Adw.WindowTitle(title="Secretary"))
        narrow.add_setter(bar, "reveal", True)
        narrow.connect("apply", lambda *_: self.set_columns(False))
        narrow.connect("unapply", lambda *_: self.set_columns(True))
        self.add_breakpoint(narrow)

        self.apply_look()
        self.refresh()
        GLib.timeout_add_seconds(2, self.tick)  # volume progress moves live (the service looks every 3 s while one syncs)

    # ---------------------------------------------------------------- frame
    def show(self, key: str) -> None:
        self.stack.set_visible_child_name(key)

    def page_shown(self) -> None:
        if self.stack.get_visible_child_name() == "manage":
            self.load_storage()

    def toast(self, text: str, undo: Callable[[], None] | None = None) -> None:
        t = Adw.Toast(title=esc(text), timeout=5)
        if undo:
            t.set_button_label("Undo")
            t.connect("button-clicked", lambda _t: undo())
        self.toasts.add_toast(t)

    def click_outside(self, gesture: Gtk.GestureClick, _n: int, x: float, y: float) -> None:
        d = self.get_visible_dialog()
        if d is None:
            return
        ok, rect = d.get_child().compute_bounds(self) if d.get_child() else (False, None)
        if ok and not rect.contains_point(Graphene.Point().init(x, y)):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            go = getattr(d, "go", None)
            if go is not None and go.get_sensitive() and go.get_label() not in ("Done",):
                confirm(d, "Discard changes?", "", "Discard", d.close)  # something typed: a stray click doesn't lose it
            else:
                d.close()

    def saved(self, text: str, undo: Callable[[], None] | None = None) -> None:
        """The toast for an edit comes once the server has it (or once it's clear it has to wait)."""
        def undo_and_send() -> None:
            undo()
            self.saved("Undone")

        entry = (text, undo_and_send if undo else None)
        if not self.cfg.paired:
            self.toast(*entry)
            return
        self.waiting_toasts.append(entry)
        if not self.pushing:
            self.push_now()

    def push_now(self) -> None:
        self.pushing = True
        batch, self.waiting_toasts = self.waiting_toasts, []
        cfg = self.cfg

        def work() -> dict[str, int]:
            from ..api import connect
            from ..secretary import sync

            return sync.push(connect(cfg.server, tokens.load()), Cache())

        def done(out, err) -> None:
            self.pushing = False
            text, undo = batch[-1]
            if len(batch) > 1:
                text = f"{len(batch)} changes saved"
            if err:
                self.toast(f"Not sent yet: {err}. It goes with the next sync.", undo)
            elif out and out.get("dropped"):
                self.toast("The server refused a change. See Activity.")
            else:
                self.toast(text, undo)
            self.fill_overview()
            self.fill_upcoming()
            if self.waiting_toasts:
                self.push_now()

        background(work, done)

    def apply_look(self) -> None:
        scheme = {"light": Adw.ColorScheme.FORCE_LIGHT, "dark": Adw.ColorScheme.FORCE_DARK}.get(self.cfg.appearance, Adw.ColorScheme.DEFAULT)
        Adw.StyleManager.get_default().set_color_scheme(scheme)

    def set_columns(self, wide: bool) -> None:
        self.wide = wide
        self.fill_overview()

    def settings_changed(self) -> None:
        self.cfg = config.load()
        self.apply_look()
        self.folder_sig = None
        self.fill_manage()

    def open_settings(self, page: str = "") -> None:
        from .settings import Settings

        Settings(self, page).present(self)

    def tick(self) -> bool:
        from ..service import read_status

        if not self.syncing:
            status = read_status()
            last = self.cache.meta("last_sync", "")
            self.switcher.set_tooltip_text(status.get("message") or (f"Synced at {last[11:16]}" if last else "Not synced yet"))
            self.service_note(status)
        self.fill_manage()
        return True

    def refresh(self) -> None:
        self.cfg = config.load()
        self.cache = Cache()
        self.fill_overview()
        self.fill_upcoming()
        self.folder_sig = None
        self.fill_manage()

    def service_note(self, status: dict[str, Any]) -> None:
        """The background service's state as one card in the bell: there while something is off, gone once it's fine."""
        state = status.get("state") or ""
        if state in ("", "ok") or (state == "not_paired" and not self.cfg.paired):
            self.board.drop("service")
            return
        titles = {"offline": "Offline", "urgency": "Sync stopped", "auth": "Connection refused", "not_paired": "Not connected",
                  "stopped": "The service is stopped", "error": "Sync problem"}
        body = status.get("message") or ""
        if status.get("waiting"):
            body += f" · {status['waiting']} changes wait"
        self.board.note(titles.get(state, "Sync problem"), body, problem=state not in ("offline", "stopped"), key="service")

    def sync(self) -> None:
        if not self.cfg.paired:
            self.connect_dialog()
            return
        if self.syncing:
            return
        self.syncing = True
        self.sync_button.set_sensitive(False)
        run = self.board.start("Syncing", key="sync", keep=True)

        def work() -> str:
            from ..api import connect
            from ..secretary import sync

            cache, bridge = Cache(), None
            if self.cfg.features.get("calendar"):
                try:
                    from ..secretary.eds import Bridge

                    bridge = Bridge(cache)
                    bridge.collect()
                except Exception:  # noqa: BLE001  no GNOME data store here: skip quietly
                    bridge = None
            sync.sync(connect(self.cfg.server, tokens.load()), cache)
            if bridge:
                bridge.publish()
            return "Up to date"

        def done(out, err) -> None:
            from ..api import AuthError
            from .. import connect as connecting

            self.syncing = False
            self.sync_button.set_sensitive(True)
            if isinstance(err, AuthError):  # removed on the server: this side forgets too and offers Connect
                background(connecting.removed_on_server, lambda gone, _e: (self.refresh(), run.fail(
                    "This computer was removed in Curodesk" if gone else str(err))))
                return
            self.refresh()
            if err:
                run.fail(str(err))
            else:
                run.finish("Up to date")

        background(work, done)

    def wake(self) -> None:
        from .. import service

        service.wake()  # a running service sends it now; without one, the next sync does

    def changed(self) -> None:
        self.fill_overview()
        self.fill_upcoming()

    # ---------------------------------------------------------------- rows
    def task_row(self, t: dict[str, Any], overdue: bool = False, show_day: bool = True) -> Adw.ActionRow:
        r = Adw.ActionRow(title=esc(t["title"]), activatable=True)
        r.connect("activated", lambda _r: NewItem(self, "task", item=self.cache.get("tasks", t["uid"])).present(self))
        r.add_prefix(self.level_button(t))  # the level is the icon on the left, so no status text on the right
        for m in tag_marks(self.cache, t.get("tags") or []):
            r.add_suffix(m)
        due = t.get("due_at") or ""
        if overdue:
            r.add_suffix(when_label(day_words(due), late=True, tooltip="Overdue"))
        elif due:
            text = " ".join(x for x in ((day_words(due) if show_day else ""), clock(due)) if x)
            if text:
                r.add_suffix(when_label(text))
        return r

    def event_row(self, e: dict[str, Any], show_day: bool = False, span: bool = False) -> Adw.ActionRow:
        r = Adw.ActionRow(title=esc(e["title"]), subtitle=esc(e.get("location") or ""), activatable=True)
        r.connect("activated", lambda _r: NewItem(self, "event", item=self.cache.get("events", e["uid"])).present(self))
        names = e.get("tags") or []
        first = tag_map(self.cache).get(names[0]) if names else None
        r.add_prefix(lead_mark(first, "x-office-calendar-symbolic", names[0] if names else ""))
        for m in tag_marks(self.cache, names[1:]):
            r.add_suffix(m)
        start = e.get("start_at") or ""
        if e.get("all_day"):
            text = (day_words(start) + " · " if show_day else "") + "All day"
        else:
            text = (day_words(start) + " " if show_day else "") + start[11:16]
            end = e.get("end_at") or ""
            if span and end and end[11:16] != start[11:16] or span and end[:10] > start[:10]:
                text += " – " + ("" if end[:10] == start[:10] else day_words(end) + " ") + end[11:16]
        r.add_suffix(when_label(text))
        now = datetime.now().strftime("%Y-%m-%dT%H:%M")
        if not e.get("all_day") and (e.get("end_at") or start) < now:
            r.add_css_class("past")  # over: gray, as the web's Secretariat does
        return r

    def level_button(self, t: dict[str, Any]) -> Gtk.MenuButton:
        """The task's level as its icon; a click offers To Do, In Progress, Waiting and Done."""
        status = t.get("status") or "active"
        label, icon = LEVEL.get(status, LEVEL["active"])
        b = Gtk.MenuButton(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=label,
                           css_classes=["lead"] + (["on"] if status == "done" else []))
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for key, name, ic in LEVELS:
            item = Gtk.Button(child=Adw.ButtonContent(icon_name=ic, label=name, halign=Gtk.Align.START), css_classes=["flat"],
                              sensitive=key != status)
            item.connect("clicked", lambda _b, k=key: (pop.popdown(), self.set_level(t["uid"], k)))
            box.append(item)
        pop.set_child(box)
        b.set_popover(pop)
        return b

    def set_level(self, uid: str, status: str) -> None:
        it = self.cache.get("tasks", uid) or {}
        before = it.get("status") or "active"
        if status == before:
            return
        self.cache.change("tasks", uid, {"status": status})

        def undo() -> None:
            self.cache.change("tasks", uid, {"status": before})
            self.changed()

        self.saved(f"{LEVEL[status][0]}: {it.get('title')}", undo)
        GLib.timeout_add(400 if status == "done" else 0, lambda: (self.fill_overview(), self.fill_upcoming(), False)[-1])

    # ---------------------------------------------------------------- Overview
    def fill_overview(self) -> None:
        from ..secretary import today

        page = self.pages["overview"]
        empty(page)
        first = self.first_run()
        if first:
            page.append(first)
            return
        box = column()

        hero = Gtk.Box(spacing=18)
        from .. import profile

        mine = profile.kept()  # your Curo name and picture; the computer's account name only until Curo has answered once
        real = GLib.get_real_name()
        name = mine.get("name") or (real if real and real != "Unknown" else GLib.get_user_name())
        face = Adw.Avatar(size=64, text=name, show_initials=True)
        if mine.get("avatar"):
            try:
                face.set_custom_image(Gdk.Texture.new_from_filename(str(profile.avatar_path(mine["avatar"]))))
            except GLib.Error:
                pass
        hero.append(face)
        self.refresh_profile()
        words = vbox(0, valign=Gtk.Align.CENTER)
        words.append(Gtk.Label(label=greeting(), xalign=0, css_classes=["dim-label"]))
        words.append(Gtk.Label(label=name, xalign=0, css_classes=["hero-name"]))
        hero.append(words)
        hero.append(Gtk.Label(label=date.today().strftime("%A, %-d %B"), hexpand=True, xalign=1, valign=Gtk.Align.END,
                              css_classes=["dim-label"], visible=self.wide))
        box.append(hero)

        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if self.wide else Gtk.Orientation.VERTICAL, spacing=28,
                       homogeneous=self.wide)
        left, right = vbox(28), vbox(28)
        cols.append(left)
        cols.append(right)
        box.append(cols)

        t0 = date.today()
        events = today.events_on(self.cache, t0)
        if events:
            lb = section(left, "Events today")
            for e in events:
                lb.append(self.event_row(e))

        open_tasks = today.open_tasks(self.cache)
        due_now = [t for t in open_tasks if t.get("due_at") and t["due_at"][:10] <= t0.isoformat()]
        week_end = (t0 + timedelta(days=6 - t0.weekday() if t0.weekday() < 5 else 7)).isoformat()
        this_week = [t for t in open_tasks if t.get("due_at") and t0.isoformat() < t["due_at"][:10] <= week_end]
        if due_now:  # adding is the header's + (Ctrl+N): no empty input waiting here
            lb = section(left, "Tasks due today")
            for t in due_now:
                lb.append(self.task_row(t, overdue=today.is_overdue(t), show_day=False))
        if this_week:
            lb = section(left, "Tasks due this week")
            for t in this_week:
                lb.append(self.task_row(t))

        if self.cache.items("habits"):
            self.fill_habits(right)
        if not (events or due_now or this_week or self.cache.items("habits")):
            box.remove(cols)
            box.append(Adw.StatusPage(icon_name="object-select-symbolic", title="Nothing Today", vexpand=True))
        page.append(scroller(box))

    def first_run(self) -> "Gtk.Widget | None":
        """Before anything is here: not connected (Connect…), or connected but the server not reached yet. None once there is
        anything to show, offline included (the kept copy shows as usual)."""
        if any(self.cache.items(k) for k in ("tasks", "events", "habits")):
            return None
        if not self.cfg.paired:
            return status_page("network-offline-symbolic", "Not Connected", "", "Connect…", lambda: self.connect_dialog())
        from ..service import read_status

        if read_status().get("state") in ("offline", "error"):
            return Adw.StatusPage(icon_name="network-offline-symbolic", title="Server Not Reached", vexpand=True)
        return None

    # ---------------------------------------------------------------- Habits
    def fill_habits(self, parent: Gtk.Box) -> None:
        add = flat_button("list-add-symbolic", "New Habit", lambda: HabitEditor(self, None).present(self))
        lb = section(parent, "Habits", suffix=add)
        habits = sorted(self.cache.items("habits"),
                        key=lambda h: (bool(h.get("paused_today")), not h.get("due_today", True), h.get("title", "")))
        for h in habits:
            lb.append(self.habit_row(h))
        lb.set_visible(bool(habits))  # none yet: only the heading and its +

    def habit_row(self, h: dict[str, Any]) -> Adw.ActionRow:
        bits = []
        if h.get("paused_today"):
            bits.append("Paused" + (f" until {day_words(h['paused_until'])}" if h.get("paused_until") else ""))
        else:
            if h.get("is_quantity"):
                bits.append(f"{_num(h.get('today_value', 0))} of {_num(h.get('target', 1))} {h.get('unit') or ''}".strip())
            if h.get("current_streak"):
                n = h["current_streak"]
                bits.append(f"{n} {h.get('streak_unit') or 'day'}{'s' if n != 1 else ''} in a row")
            elif h.get("recurrence_label"):
                bits.append(h["recurrence_label"])
        r = Adw.ExpanderRow(title=esc(h.get("title") or ""), subtitle=esc(" · ".join(bits)))
        # opens inline: the run, the last weeks as a heatmap, and Edit; built when first opened
        r.connect("notify::expanded", lambda row, _p: row.get_expanded() and not getattr(row, "filled", False)
                  and self.fill_habit_panel(row, h))
        if h.get("is_quantity") and not h.get("paused_today"):
            big = float(h.get("target") or 1) > BIG_TARGET
            unit = h.get("unit") or ""
            reached = float(h.get("today_value") or 0) >= float(h.get("target") or 1)
            step = Gtk.Button(icon_name="object-select-symbolic" if reached else "list-add-symbolic", valign=Gtk.Align.CENTER,
                              css_classes=["lead"] + (["on"] if reached else []),
                              tooltip_text=f"Add {unit}…".replace(" …", "…") if big else f"One more {unit}".strip())
            # a count of thousands (steps) is typed, not clicked one by one
            step.connect("clicked", lambda _b: HabitEditor(self, h, type_amount=True).present(self) if big
                         else self.log_amount(h, float(h.get("today_value") or 0) + 1))
            r.add_prefix(step)
        else:
            done = bool(h.get("done_today"))
            paused = bool(h.get("paused_today"))
            check = Gtk.Button(valign=Gtk.Align.CENTER, css_classes=["lead"] + (["on"] if done else []), sensitive=not paused,
                               tooltip_text="Paused" if paused else "Not done today" if done else "Done today")
            if paused or done:
                check.set_icon_name("media-playback-pause-symbolic" if paused else "object-select-symbolic")
            check.connect("clicked", lambda _b: self.tick_habit(h, not done))
            r.add_prefix(check)
        week = h.get("week") or []
        if week and self.wide:
            dots = Gtk.Box(spacing=5, valign=Gtk.Align.CENTER, tooltip_text="This week")
            for d in week[:7]:
                cls = "done" if d.get("done") else "part" if d.get("partial") else "off" if d.get("off_day") else ""
                dots.append(Gtk.Box(css_classes=["week-dot"] + ([cls] if cls else [])))
            r.add_suffix(dots)
        return r

    def fill_habit_panel(self, row: Adw.ExpanderRow, h: dict[str, Any]) -> None:
        row.filled = True
        panel = HabitPanel(self, h)
        row.add_row(panel)
        row.add_row(button_row("Edit Habit…", lambda: HabitEditor(self, self.cache.get("habits", h["uid"]) or h).present(self)))
        uid = h["uid"]
        if not self.cfg.paired or uid.startswith("local-"):
            return
        cfg = self.cfg

        def work() -> list[dict[str, Any]]:
            from ..api import connect

            return connect(cfg.server, tokens.load()).t.request("GET", f"/api/v1/habits/{uid}", {}).get("days") or []

        def done(days, err) -> None:
            if not err:
                import json

                self.cache.set_meta(f"habit_days:{uid}", json.dumps(days))
                panel.show_days(days)

        background(work, done)

    def tick_habit(self, h: dict[str, Any], on: bool) -> None:
        uid = h["uid"]
        self.cache.tick_habit(uid, on)

        def undo() -> None:
            self.cache.tick_habit(uid, not on)
            self.changed()

        self.saved(f"{h.get('title')}: {'done' if on else 'not done'} today", undo)

    def log_amount(self, h: dict[str, Any], value: float) -> None:
        """Sets today's amount for a counted habit, with Undo in the toast for a slip of the mouse."""
        uid = h["uid"]
        before = float((self.cache.get("habits", uid) or h).get("today_value") or 0)
        value = max(0.0, value)
        if value == before:
            return
        self.cache.habit_value(uid, value)
        self.changed()
        unit = h.get("unit") or ""

        def undo() -> None:
            self.cache.habit_value(uid, before)
            self.changed()

        self.saved(f"{h.get('title')}: {_num(value)} of {_num(h.get('target', 1))} {unit}".strip(), undo)

    # ---------------------------------------------------------------- Upcoming
    def fill_upcoming(self) -> None:
        from ..secretary import today

        page = self.pages["upcoming"]
        empty(page)
        start = date.today() + timedelta(days=1)
        last = (start + timedelta(days=13)).isoformat()
        days: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        for e in today.upcoming(self.cache, 13, start):
            days.setdefault(e["start_at"][:10], []).append(("event", e))
        for t in today.open_tasks(self.cache):
            d = (t.get("due_at") or "")[:10]
            if start.isoformat() <= d <= last:
                days.setdefault(d, []).append(("task", t))
        if not days:
            page.append(self.first_run() or Adw.StatusPage(icon_name="x-office-calendar-symbolic", title="Two Free Weeks", vexpand=True))
            return
        box = column()
        for d in sorted(days):
            when = date.fromisoformat(d)
            lb = section(box, ("Tomorrow · " if when == start else "") + when.strftime("%A, %-d %B"))
            for kind, item in sorted(days[d], key=lambda ki: (not ki[1].get("all_day"), ki[0] == "task",
                                                               ki[1].get("start_at") or ki[1].get("due_at") or "")):
                lb.append(self.event_row(item, span=True) if kind == "event" else self.task_row(item, show_day=False))
        page.append(scroller(box, 760))

    # ---------------------------------------------------------------- Manage
    def volume_line(self, kind: str, state: str, st: dict[str, Any], f: dict[str, Any] | None, status: dict[str, Any]) -> str:
        """A volume's line: its state, files, how fast it comes and how long is left while it syncs, the link when that is
        slow, and its size."""
        import time

        from ..files.fuse import size_words

        sub = state + (f" · {st['files']} files" if st.get("files") else "")
        size = st.get("bytes") or (f or {}).get("bytes")  # Syncthing's count while it syncs, else the last storage look
        seen = self.__dict__.setdefault("volume_seen", {}).setdefault(kind, [])
        if state.startswith("Syncing") and size:
            now = time.monotonic()
            if not seen or seen[-1][1] != size:
                seen.append((now, size))
            while len(seen) > 2 and now - seen[0][0] > 30:  # the rate over about the last half minute
                seen.pop(0)
            if len(seen) >= 2 and seen[-1][0] > seen[0][0] and seen[-1][1] > seen[0][1]:
                rate = (seen[-1][1] - seen[0][1]) / (seen[-1][0] - seen[0][0])
                sub += f" · {size_words(int(rate))}/s"
                need = int(st.get("need") or 0)
                if need and rate > 0:
                    left = need / rate
                    sub += f" · {round(left / 60)} min left" if left >= 90 else " · under 2 min left"
            link = int(status.get("link_mbit") or 0)
            if 0 < link < 1000:  # a slow copy explained (István, 2026-12-27: a cable that ran at 100 Mbit)
                sub += f" · this PC's link runs at {link} Mbit"
        else:
            seen.clear()
        if size:
            sub += f" · {size_words(size)}"
        return sub

    def update_volumes(self, states: dict[str, Any], s: dict[str, Any], info: dict[str, Any], status: dict[str, Any]) -> None:
        parts = {f["kind"]: f for f in (info.get("folders") or [])} if isinstance(info, dict) else {}
        for kind, (exp, bar) in list(self.__dict__.get("volume_rows", {}).items()):
            st = states.get(kind)
            if st is None:
                continue
            state = st.get("state") or "Starting"
            if kind in (s.get("paused") or []):
                state = "Paused"
            exp.set_subtitle(esc(self.volume_line(kind, state, st, parts.get(kind), status)))
            bar.set_visible(state.startswith("Syncing"))
            bar.set_value((st.get("done") or 0) / 100)

    def fill_manage(self) -> None:
        from ..cli import FOLDER_KINDS
        from ..files import folders
        from ..files.fuse import size_words
        from ..service import read_status

        s = folders.state()
        status = read_status()
        states = {r["kind"]: r for r in status.get("folders") or []}
        trips = s.get("trips") or {}
        info = self.storage_info or {}
        self.update_volumes(states, s, info, status)  # progress, rate and size in place, every look (no rebuild)
        sig = (tuple(sorted(self.cfg.folders.items())), tuple(sorted((k, str(v.get("state") or "").split(" ")[0]) for k, v in states.items())),
               tuple(trips), s.get("where"), s.get("computer_id"), s.get("paused_by_hand"), self.cfg.paired, id(self.storage_info),
               tuple(sorted((status.get("server_link") or {}).items())), status.get("message"), status.get("waiting"),
               (status.get("last_sync") or "")[:16])
        from .. import urgency

        stop = urgency.active()
        if stop:
            self.banner.set_title(esc(f"Sync stopped: {stop['reason']}"))
            self.banner.set_button_label("Choose")
        else:
            self.banner.set_title(esc(f"{len(trips)} folder{'s are' if len(trips) != 1 else ' is'} paused before a big change") if trips else "")
            self.banner.set_button_label("Answer")
        self.banner.set_revealed(bool(trips or stop))
        if sig == self.folder_sig:
            return
        self.folder_sig = sig
        self.volume_rows = {}
        page = self.pages["manage"]
        empty(page)
        box = column()

        for kind, t in trips.items():
            card = Adw.PreferencesGroup(title=esc(f"{folders.LABELS.get(kind, kind)} is paused"),
                                        description=esc((t.get("reason") or "").capitalize() + ". Nothing was sent. Bring the files "
                                                        "back, or say yes if you meant it."))
            for label, answer, style in (("Restore", "restore", "suggested-action"), ("Yes, Remove Them…", "yes", "destructive-action")):
                card.add(button_row(label, (lambda k=kind: self.answer_trip(k, "restore")) if answer == "restore" else
                                    (lambda k=kind: confirm(self, f"Remove them from {folders.label(k)} everywhere?",
                                                            "They go to the Curodesk Bin for 90 days.", "Remove",
                                                            lambda: self.answer_trip(k, "yes"))), style))
            box.append(card)

        if not self.cfg.paired:
            box.append(status_page("network-offline-symbolic", "Not Connected", "", "Connect…",
                                   lambda: self.connect_dialog()))
        elif not s.get("computer_id"):  # connected before one code did both (FS-16): connect again at home
            box.append(status_page("folder-remote-symbolic", "Folder Sync Is Off", "", "Connect…",
                                   lambda: self.connect_dialog()))
        else:
            self.fill_folder_list(box, s, states, {f["kind"]: f for f in info.get("folders") or []}, status)
            sync_group = Group(Adw.PreferencesGroup())
            self.fill_folder_sync(sync_group, s)
            box.append(sync_group.group)

        if info:
            disk = Adw.PreferencesGroup(title="Storage")
            used = info["disk_used_share"]
            r = Adw.ActionRow(title=esc(f"{size_words(info['disk_free'])} free of {size_words(info['disk_total'])}"),
                              subtitle=esc("Almost full" if info["warn"] else f"{round(used * 100)}% used"))
            r.add_prefix(Gtk.Image(icon_name="drive-harddisk-symbolic"))
            r.add_suffix(Gtk.LevelBar(value=used, valign=Gtk.Align.CENTER, width_request=160))
            r.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            r.set_activatable(True)
            r.connect("activated", lambda _r: StorageWindow(self).present(self))
            disk.add(r)
            b = row("Curodesk Bin", size_words(info["bin_bytes"]), "user-trash-symbolic")
            b.add_suffix(flat_button("folder-open-symbolic", "Open the Bin", lambda: open_path(self, info["bin_path"])))
            disk.add(b)
            box.append(disk)
        page.append(scroller(box, 760))

    def refresh_profile(self) -> None:
        """Once a run, asks Curo for the profile; a new name or picture fills the Overview again."""
        if getattr(self, "profile_asked", False):
            return
        self.profile_asked = True

        def work() -> dict:
            from .. import profile
            from ..api import connect

            return profile.refresh(connect(self.cfg.server, tokens.load(), timeout=10))

        def done(changed, _err) -> None:
            if changed:
                self.fill_overview()

        background(work, done)

    def load_storage(self) -> None:
        from .settings import Settings

        def done(out, err) -> None:
            if out:
                self.storage_info = out
                self.fill_manage()

        background(Settings.read_storage, done)

    FOLDER_ICONS = {"music": "folder-music-symbolic", "calibre": "accessories-dictionary-symbolic",
                    "videos": "folder-videos-symbolic", "photos": "folder-pictures-symbolic",
                    "pineart": "applications-graphics-symbolic", "notes": "folder-documents-symbolic", "home": "user-home-symbolic"}

    def fill_folder_list(self, box: Gtk.Box, s: dict[str, Any], states: dict[str, Any], parts: dict[str, Any],
                         status: dict[str, Any] | None = None) -> None:
        """The volumes that sync here: the server's (Music, Books...) and the ones made here. + makes or adds one."""
        from ..cli import FOLDER_KINDS
        from ..files import folders
        from ..files.fuse import size_words

        own = list((s.get("volumes") or {}))
        kept = [k for k in FOLDER_KINDS if self.cfg.folders.get(k) == "keep"] + own
        left = [k for k in FOLDER_KINDS if self.cfg.folders.get(k) != "keep"]
        if not kept:
            box.append(empty_state("folder-symbolic", "No Volumes", "Add a Folder…", lambda: VolumeDialog(self, left).present(self)))
            return
        group = Adw.PreferencesGroup(title="Volumes")
        group.set_header_suffix(flat_button("list-add-symbolic", "New Volume", lambda: VolumeDialog(self, left).present(self)))
        for kind in kept:
            st = states.get(kind, {})
            state = st.get("state") or "Starting"
            f = parts.get(kind)
            state = "Paused" if kind in (s.get("paused") or []) else state
            if kind in (s.get("away_paused") or []) and kind not in (s.get("paused") or []):
                state = "Waits for the server at home"  # Music, Books and Films sync only straight with the server, not through the tunnel
            exp = Adw.ExpanderRow(title=esc(folders.label(kind)), subtitle=esc(self.volume_line(kind, state, st, f, status or {})))
            exp.add_prefix(Gtk.Image(icon_name=self.FOLDER_ICONS.get(kind, "folder-symbolic")))
            bar = Gtk.LevelBar(value=(st.get("done") or 0) / 100, valign=Gtk.Align.CENTER, width_request=70, visible=state.startswith("Syncing"))
            exp.add_suffix(bar)
            self.__dict__.setdefault("volume_rows", {})[kind] = (exp, bar)
            if state.startswith("Syncing"):
                pass
            elif kind in (s.get("paused") or []) or (state.startswith("Paused") and s.get("paused_by_hand")):
                exp.add_suffix(Gtk.Image(icon_name="media-playback-pause-symbolic", css_classes=["dim-label"],
                                         tooltip_text="Paused by you"))
            elif state.startswith(("Paused", "Problem")):  # paused by the safety check, or Syncthing reports a fault
                exp.add_suffix(Gtk.Image(icon_name="dialog-warning-symbolic", css_classes=["warning"],
                                         tooltip_text=((s.get("trips") or {}).get(kind) or {}).get("reason") or state))
            # stays open when the page is rebuilt (a pause, sizes arriving)
            opened = self.__dict__.setdefault("open_volumes", set())
            exp.set_expanded(kind in opened)
            exp.connect("notify::expanded", lambda e, _p, k=kind: (opened.add if e.get_expanded() else opened.discard)(k))
            # two rows at most: pause, and where it lives; the pencil opens everything else
            exp.add_row(switch("Paused", kind in (s.get("paused") or []), lambda on, k=kind: self.pause_folder(k, on)))
            opener = row("Folder", folders.pretty(folders.local_path(kind)), "folder-symbolic")
            opener.add_suffix(flat_button("folder-open-symbolic", "Open in Files", lambda k=kind: open_path(self, folders.local_path(k))))
            opener.add_suffix(flat_button("document-edit-symbolic", "Edit Volume", lambda k=kind: VolumeEditor(self, k).present(self)))
            exp.add_row(opener)
            group.add(exp)
        box.append(group)

    def stop_folder(self, kind: str) -> None:
        from ..files import folders

        go = (lambda: self.stop_volume(kind)) if kind.startswith(folders.VOLUME_PREFIX) else (lambda: self.keep(kind, False))
        confirm(self, f"Stop syncing {folders.label(kind)}?", "Its files stay here and on the server.", "Stop Syncing", go)

    def pause_folder(self, kind: str, on: bool) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        background(lambda: folders.pause_folder(Syncthing(), kind, on),
                   lambda out, err: (self.toast(str(err) if err else out), self.refresh_folders()))

    def rename_volume(self, kind: str, name: str) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        background(lambda: folders.rename_volume(Syncthing(), kind, name, folders.sealed_or_none(config.load())),
                   lambda out, err: (self.toast(str(err) if err else out), self.refresh_folders()))

    def move_folder(self, kind: str) -> None:
        """Picks an empty or new folder and moves the synced files there."""
        from ..files import folders
        from ..files.syncthing import Syncthing

        def picked(dialog: Gtk.FileDialog, result) -> None:
            try:
                f = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if f.get_path():
                run = self.board.start(f"Moving {folders.label(kind)}", keep=True)
                background(lambda: folders.move_folder(Syncthing(), kind, Path(f.get_path()), progress=self.bytes_step(run)),
                           lambda out, err: (run.fail(str(err)) if err else run.finish(str(out or "")), self.refresh_folders()))

        Gtk.FileDialog(title=f"Move {folders.label(kind)} to", initial_folder=Gio.File.new_for_path(
            str(folders.local_path(kind).parent))).select_folder(self, None, picked)

    @staticmethod
    def bytes_step(run):
        """Feeds a long copy's progress to its card in plain numbers ("3.2 GB of 16 GB")."""
        from ..files.fuse import size_words

        def step(done: int, total: int, _words: str) -> None:
            GLib.idle_add(lambda: (run.step(done >> 20, max(1, total >> 20), f"{size_words(done)} of {size_words(total)}"), False)[1])
        return step

    def fill_folder(self, kind: str) -> None:
        """Picks a folder on this computer whose files the volume can take instead of downloading them."""
        from ..files import folders
        from ..files.syncthing import Syncthing

        def picked(dialog: Gtk.FileDialog, result) -> None:
            try:
                f = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if f.get_path():
                run = self.board.start(f"Filling {folders.label(kind)}", keep=True)
                background(lambda: folders.fill_from(Syncthing(), kind, Path(f.get_path()), progress=self.bytes_step(run)),
                           lambda out, err: (run.fail(str(err)) if err else run.finish(str(out or "")), self.refresh_folders()))

        Gtk.FileDialog(title=f"Fill {folders.label(kind)} from").select_folder(self, None, picked)

    def stop_volume(self, kind: str) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        background(lambda: folders.stop_volume(Syncthing(), kind),
                   lambda out, err: (self.toast(str(err) if err else out), self.refresh_folders()))

    def new_volume(self, name: str, path: "Path | None") -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        background(lambda: folders.new_volume(Syncthing(), config.load(), name, path),
                   lambda out, err: (self.toast(str(err) if err else f"{name} syncs with the server"), self.refresh_folders()))

    def join_volume(self, folder_id: str, name: str, path: "Path | None") -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        background(lambda: folders.join_volume(Syncthing(), config.load(), folder_id, path),
                   lambda out, err: (self.toast(str(err) if err else f"{name} syncs here too"), self.refresh_folders()))

    def banner_clicked(self) -> None:
        from .. import urgency

        if urgency.active():
            self.urgency_dialog()
        else:
            self.stack.set_visible_child_name("manage")

    def urgency_dialog(self) -> None:
        """The urgency block's one question (DESIGN.md rule 31)."""
        from .. import urgency

        stop = urgency.active()
        if not stop:
            return
        d = Adw.AlertDialog(heading="Sync Stopped", body=stop["reason"][:1].upper() + stop["reason"][1:])
        for key, label in (("later", "Later"), ("disconnect", "Disconnect"), ("keep", "Keep the Changes"), ("restore", "Restore")):
            d.add_response(key, label)
        d.set_response_appearance("restore", Adw.ResponseAppearance.SUGGESTED)
        d.set_response_appearance("disconnect", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_default_response("restore")
        d.set_close_response("later")

        def answer(_d, choice: str) -> None:
            if choice == "later":
                return
            if choice == "disconnect":
                confirm(self, "Disconnect This Computer?", "It stops syncing and is removed from Curodesk.", "Disconnect",
                        lambda: self.resolve_urgency("disconnect"))
                return
            self.resolve_urgency(choice)

        d.connect("response", answer)
        d.present(self)

    def resolve_urgency(self, choice: str) -> None:
        def work() -> str:
            from gi.repository import Gio, GLib

            try:  # the service holds Curo's Syncthing, so it answers for the folders
                conn = Gio.bus_get_sync(Gio.BusType.SESSION)
                out = conn.call_sync("org.curo.Service", "/org/curo/Service", "org.curo.Service", "ResolveUrgency",
                                     GLib.Variant("(s)", (choice,)), None, Gio.DBusCallFlags.NONE, 600_000)
                return out.unpack()[0]
            except GLib.Error:
                from .. import urgency

                return urgency.resolve(choice)

        def done(said, err) -> None:
            self.toast(str(err) if err else said)
            self.refresh()

        background(work, done)

    def refresh_folders(self) -> None:
        self.folder_sig = None
        self.fill_manage()
        self.load_storage()
        d = self.get_visible_dialog()
        if isinstance(d, VolumeEditor):
            d.fill()

    def connect_dialog(self) -> None:
        from .settings import ConnectDialog

        ConnectDialog(self).present(self)

    def fill_folder_sync(self, g: Group, s: dict[str, Any]) -> None:
        """The Syncing group under the volumes (Curo 6, "manager for syncing"): the link to the server, the records, Sync Now,
        Pause All and the activity. Every line comes from the service's status file, so the window never waits on Syncthing."""
        from ..service import read_status

        g.group.set_title("Syncing")
        status = read_status()
        link = status.get("server_link") or {}
        where = "away, through the tunnel" if s.get("where") == "away" else "at home"
        if link.get("connected"):
            g.add(row("Server", f"Connected {where}", "network-server-symbolic"))
        else:
            # Says what was tried (István 2026-12-27: "Not reached yet" alone, while the server's folder sync was still off)
            tried = f" · folder sync does not answer at {s['server_host']}:{s.get('sync_port') or 22000}" if s.get("server_host") else ""
            g.add(row("Server", seen_words(link.get("last_seen") or "") + tried, "network-offline-symbolic"))
        records = status.get("message") or ""
        if status.get("waiting"):
            records += f" · {status['waiting']} waiting"
        if status.get("last_sync"):
            records += f" · {seen_words(status['last_sync'], 'synced')}"
        if records:
            g.add(row("Tasks, events and contacts", records.strip(" ·"), "x-office-calendar-symbolic"))
        g.add(switch("Pause All Folders", bool(s.get("paused_by_hand")), self.pause_all))
        activity_row = row("Activity", "", "document-open-recent-symbolic", activatable=True)
        activity_row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        activity_row.connect("activated", lambda _r: self.show_activity())
        g.add(activity_row)
        g.add(button_row("Sync Now", self.sync, icon="view-refresh-symbolic"))

    def keep(self, kind: str, on: bool) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        if (self.cfg.folders.get(kind) == "keep") == on:
            return
        self.cfg = config.load()
        self.cfg.folders[kind] = "keep" if on else "off"
        config.save(self.cfg)
        self.folder_sig = None
        self.fill_manage()
        background(lambda: folders.apply(None, Syncthing(), self.cfg),
                   lambda out, err: (self.toast(str(err) if err else ("; ".join(out) if out else "Saved")), self.load_storage()))

    def server_only(self, kind: str, name: str, on: bool) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        background(lambda: folders.server_only(Syncthing(), kind, name, on=on),
                   lambda out, err: (self.toast(str(err) if err else out), self.load_storage()))

    def pause_all(self, on: bool) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        background(lambda: folders.pause_all(Syncthing(), on), lambda out, err: self.toast(str(err) if err else out))

    def answer_trip(self, kind: str, answer: str) -> None:
        from ..files import folders
        from ..files.syncthing import Syncthing

        run = self.board.start("Bringing the files back from the server" if answer == "restore" else "Sending it as it is", keep=True)
        background(lambda: folders.resolve(Syncthing(), kind, answer, server=folders.sealed_or_none(self.cfg)),
                   lambda out, err: (run.fail(str(err)) if err else run.finish(str(out or "")), setattr(self, "folder_sig", None),
                                     self.fill_manage()))

    # ---------------------------------------------------------------- dialogs
    def new_item(self, kind: str = "task") -> None:
        NewItem(self, kind).present(self)

    def show_activity(self) -> None:
        d = Adw.Dialog(title="Activity", content_width=560, content_height=620)
        box = column()
        items = activity.recent(120)
        last, lb = "", None
        for item in items:
            day = item["at"][:10]
            if day != last:
                near = abs((date.fromisoformat(day) - date.today()).days) <= 1
                lb = section(box, day_words(day) if near else date.fromisoformat(day).strftime("%A, %-d %B"))
                last = day
            icon = {"warning": "dialog-warning-symbolic", "error": "dialog-error-symbolic"}.get(item.get("level", ""), "")
            r = row(item["text"], item["at"][11:16], icon)
            r.set_title_lines(0)
            lb.append(r)
        content = scroller(box, 560) if items else status_page("document-open-recent-symbolic", "Nothing Yet", "")
        tv = Adw.ToolbarView(content=content)
        tv.add_top_bar(Adw.HeaderBar())
        d.set_child(tv)
        sized(d, 560, 420)
        d.present(self)


def dialog_frame(d: Adw.Dialog, content: Gtk.Widget, action: str, on_action: Callable[[], None]) -> Gtk.Button:
    """Cancel on the left, the one action on the right, as GNOME's own dialogs do."""
    head = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
    cancel = Gtk.Button(label="Cancel")
    cancel.connect("clicked", lambda _b: d.close())
    go = Gtk.Button(label=action, css_classes=["suggested-action"])
    go.connect("clicked", lambda _b: on_action())
    head.pack_start(cancel)
    head.pack_end(go)
    d.cancel_button = cancel
    tv = Adw.ToolbarView(content=content)
    tv.add_top_bar(head)
    d.set_child(tv)
    return go


def sized(d: Adw.Dialog, width: int = 480, min_height: int = 320) -> None:
    """Every dialog opens at a set width and never shorter than min_height; narrower than 360 it turns into a bottom sheet."""
    d.set_content_width(width)
    child = d.get_child()
    if child is not None:
        child.set_size_request(min(width, 360), min_height)


class Extras:
    """Optional rows: a row shows only when it holds something or was just added from "Add a Detail"."""

    def __init__(self, owner: Gtk.Widget, prefix: str):
        self.owner, self.prefix, self.items, self.added = owner, prefix, [], set()
        self.actions = Gio.SimpleActionGroup()
        owner.insert_action_group(prefix, self.actions)
        self.menu = Gio.Menu()
        self.button = Gtk.MenuButton(menu_model=self.menu, halign=Gtk.Align.START, css_classes=["flat"],
                                     child=Adw.ButtonContent(icon_name="list-add-symbolic", label="Add a Detail"))

    def add(self, key: str, label: str, row: Gtk.Widget, has_value: Callable[[], bool],
            allowed: Callable[[], bool] = lambda: True, on_add: Callable[[], None] | None = None) -> None:
        self.items.append((key, label, row, has_value, allowed))
        act = Gio.SimpleAction.new(key, None)
        act.connect("activate", lambda *_: (self.added.add(key), on_add and on_add(), self.refresh(), self.owner.set_focus(row)))
        self.actions.add_action(act)

    def refresh(self) -> None:
        self.menu.remove_all()
        for key, label, row, has_value, allowed in self.items:
            shown = allowed() and (key in self.added or has_value())
            row.set_visible(shown)
            if allowed() and not shown:
                self.menu.append(label, f"{self.prefix}.{key}")
        self.button.set_visible(self.menu.get_n_items() > 0)


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_label(d: date) -> str:
    """As the web's fields say it: Today, Tomorrow, Yesterday, else "20 Jan" ("20 Jan 2027" in another year)."""
    away = (d - date.today()).days
    if away in (-1, 0, 1):
        return ("Yesterday", "Today", "Tomorrow")[away + 1]
    return f"{d.day} {MON[d.month - 1]}" + ("" if d.year == date.today().year else f" {d.year}")


def length_words(minutes: int) -> str:
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" + (f" {minutes % 60}" if minutes % 60 else "")


class DateTimeRow(Adw.ActionRow):
    """Curo's own day-and-time picker, as on the web: one button ("Today 9:30"), one popover with the month on the left and
    the times in quarter hours on the right. A day keeps the popover open for the time; a time closes it. An end's times
    say how long the event would be. All day leaves the times out."""

    def __init__(self, title: str, value: datetime, on_change: Callable[[], None],
                 start_of: Callable[[], datetime | None] | None = None):
        super().__init__(title=title)
        self.value, self.on_change, self.start_of, self.all_day = value, on_change, start_of, False
        self.button = Gtk.MenuButton(valign=Gtk.Align.CENTER, css_classes=["flat", "dtf-button"], always_show_arrow=True)
        self.pop = Gtk.Popover(css_classes=["dtf-pop"])
        self.pop.connect("show", lambda *_: self.render())
        self.button.set_popover(self.pop)
        self.add_suffix(self.button)
        self.set_activatable_widget(self.button)
        self.view = date(value.year, value.month, 1)
        self.set(value)

    def set(self, value: datetime) -> None:
        self.value = value
        label = day_label(value.date())
        self.button.set_label(label if self.all_day else f"{label} {value:%H:%M}")

    def set_all_day(self, on: bool) -> None:
        self.all_day = on
        self.set(self.value)

    # the popover ----------------------------------------------------------------------------------------------------
    def render(self) -> None:
        self.view = date(self.value.year, self.value.month, 1)
        body = Gtk.Box(spacing=8, margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        self.cal = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        body.append(self.cal)
        self.fill_month()
        if not self.all_day:
            body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
            body.append(self.times())
        self.pop.set_child(body)

    def fill_month(self) -> None:
        while (c := self.cal.get_first_child()) is not None:
            self.cal.remove(c)
        head = Gtk.Box()
        prev = Gtk.Button(icon_name="go-previous-symbolic", css_classes=["flat", "circular"], tooltip_text="Previous Month")
        prev.connect("clicked", lambda _b: self.move(-1))
        nxt = Gtk.Button(icon_name="go-next-symbolic", css_classes=["flat", "circular"], tooltip_text="Next Month")
        nxt.connect("clicked", lambda _b: self.move(1))
        head.append(prev)
        head.append(Gtk.Label(label=f"{MONTHS[self.view.month - 1]} {self.view.year}", hexpand=True, css_classes=["dtf-title"]))
        head.append(nxt)
        self.cal.append(head)
        grid = Gtk.Grid(column_spacing=2, row_spacing=2, column_homogeneous=True)
        for i, n in enumerate(("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")):
            grid.attach(Gtk.Label(label=n, css_classes=["dtf-dow"]), i, 0, 1, 1)
        first = self.view - timedelta(days=self.view.weekday())
        today, chosen = date.today(), self.value.date()
        for i in range(42):
            d = first + timedelta(days=i)
            cls = ["flat", "dtf-day"]
            if d.month != self.view.month:
                cls.append("outside")
            if d == today:
                cls.append("today")
            if d == chosen:
                cls.append("selected")
            b = Gtk.Button(label=str(d.day), css_classes=cls)
            b.connect("clicked", lambda _b, d=d: self.pick_day(d))
            grid.attach(b, i % 7, 1 + i // 7, 1, 1)
        self.cal.append(grid)
        foot = Gtk.Box(css_classes=["dtf-foot"])
        t = Gtk.Button(label="Today", css_classes=["flat", "dtf-link"], halign=Gtk.Align.START)
        t.connect("clicked", lambda _b: self.pick_day(date.today()))
        foot.append(t)
        self.cal.append(foot)

    def move(self, months: int) -> None:
        m = self.view.month - 1 + months
        self.view = date(self.view.year + m // 12, m % 12 + 1, 1)
        self.fill_month()

    def times(self) -> Gtk.Widget:
        start = self.start_of() if self.start_of else None
        same_day = start is not None and start.date() == self.value.date()
        lb = Gtk.ListBox(css_classes=["dtf-times"], selection_mode=Gtk.SelectionMode.NONE)
        chosen_row, now_min = None, self.value.hour * 60 + self.value.minute
        for m in range(0, 24 * 60, 15):
            r = Gtk.ListBoxRow(css_classes=["dtf-opt"])
            box = Gtk.Box(spacing=8, margin_start=8, margin_end=8, margin_top=6, margin_bottom=6)
            box.append(Gtk.Label(label=f"{m // 60:02d}:{m % 60:02d}", xalign=0, hexpand=True))
            if same_day and m > start.hour * 60 + start.minute:
                box.append(Gtk.Label(label=length_words(m - start.hour * 60 - start.minute), css_classes=["dtf-dur"]))
            r.set_child(box)
            r.minute = m
            if m == now_min:
                r.add_css_class("selected")
                chosen_row = r
            elif chosen_row is None and m > now_min:
                chosen_row = r
            lb.append(r)
        lb.connect("row-activated", lambda _l, r: self.pick_time(r.minute // 60, r.minute % 60))
        scroll = Gtk.ScrolledWindow(child=lb, hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=300,
                                    max_content_height=300, width_request=118 if same_day else 84)

        def to_chosen() -> bool:
            if chosen_row is not None:
                ok, rect = chosen_row.compute_bounds(lb)
                if ok:
                    adj = scroll.get_vadjustment()
                    adj.set_value(max(0, rect.get_y() - adj.get_page_size() / 2 + rect.get_height() / 2))
            return False

        GLib.idle_add(to_chosen)
        return scroll

    def pick_day(self, d: date) -> None:
        self.set(self.value.replace(year=d.year, month=d.month, day=d.day))
        self.on_change()
        if self.all_day:
            self.pop.popdown()
        else:
            self.render()  # the day is set; the popover stays for the time

    def pick_time(self, hour: int, minute: int) -> None:
        self.set(self.value.replace(hour=hour, minute=minute))
        self.on_change()
        self.pop.popdown()




def known_tags(cache: Cache) -> list[dict[str, Any]]:
    """The server's tags (kept at each sync), else the ones items already carry."""
    import json

    try:
        tags = json.loads(cache.meta("tags", "") or "[]")
    except ValueError:
        tags = []
    names = {t["name"] for t in tags}
    for kind in ("tasks", "events", "habits"):
        for it in cache.items(kind):
            for n in it.get("tags") or []:
                if n not in names:
                    names.add(n)
                    tags.append({"name": n, "space": "", "color": ""})
    return sorted(tags, key=lambda t: (t.get("space") or "", t["name"].lower()))


class TagsRow(Adw.ActionRow):
    """Tags, picked from a drop-down with a search box; a click on a tag adds or removes it and the menu stays open."""

    def __init__(self, cache: Cache, chosen: list[str], on_change: Callable[[], None]):
        super().__init__(title="Tags")
        self.cache, self.chosen, self.on_change = cache, list(chosen), on_change
        self.button = Gtk.MenuButton(valign=Gtk.Align.CENTER, css_classes=["flat"], always_show_arrow=True)
        self.pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        self.search = Gtk.SearchEntry(placeholder_text="Search tags")
        self.search.connect("search-changed", lambda *_: self.fill())
        self.search.connect("activate", lambda *_: self.pick_first())
        box.append(self.search)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["dtf-times"])
        self.list.connect("row-activated", lambda _l, r: self.toggle(r.tag))
        box.append(Gtk.ScrolledWindow(child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                      max_content_height=320, width_request=260))
        self.pop.set_child(box)
        self.pop.connect("show", lambda *_: (self.search.set_text(""), self.fill(), self.search.grab_focus()))
        self.button.set_popover(self.pop)
        self.add_suffix(self.button)
        self.set_activatable_widget(self.button)
        self.show_label()

    def show_label(self) -> None:
        self.button.set_label(", ".join(self.chosen) if self.chosen else "None")

    def fill(self) -> None:
        while (r := self.list.get_first_child()) is not None:
            self.list.remove(r)
        q = self.search.get_text().strip().lower()
        for t in known_tags(self.cache):
            name = t["name"]
            if q and q not in name.lower() and q not in (t.get("space") or "").lower():
                continue
            r = Gtk.ListBoxRow(css_classes=["dtf-opt"])
            line = Gtk.Box(spacing=8, margin_start=8, margin_end=8, margin_top=6, margin_bottom=6)
            color = t.get("color") if t.get("color") in TAG_COLORS else ""
            dot = Gtk.Box(css_classes=["week-dot", f"tag-{color}" if color else "done"], valign=Gtk.Align.CENTER)
            line.append(dot)
            line.append(Gtk.Label(label=name, xalign=0, hexpand=True, ellipsize=3))
            if t.get("space"):
                line.append(Gtk.Label(label=t["space"], css_classes=["dtf-dur"]))
            line.append(Gtk.Image(icon_name="object-select-symbolic", opacity=1 if name in self.chosen else 0))
            r.set_child(line)
            r.tag = name
            self.list.append(r)

    def pick_first(self) -> None:
        r = self.list.get_row_at_index(0)
        if r is not None:
            self.toggle(r.tag)

    def toggle(self, name: str) -> None:
        if name in self.chosen:
            self.chosen.remove(name)
        else:
            self.chosen.append(name)
        self.show_label()
        self.fill()
        self.on_change()


class NewItem(Adw.Dialog):
    """A task, an event or a habit. A task's "When" reads plain words (today, tomorrow, fri 15:00, 2027-01-10 9); an event has
    Starts and Ends, each a date and a time."""

    def __init__(self, win: Window, kind: str, item: dict[str, Any] | None = None):
        super().__init__(title=(item.get("title") or ("Task" if kind == "task" else "Event")) if item else "New", content_width=480)
        self.win, self.item = win, item
        box = vbox(18, margin_top=6, margin_bottom=24, margin_start=18, margin_end=18)
        self.kind = Adw.ToggleGroup(homogeneous=True, halign=Gtk.Align.CENTER)
        for name, label, icon in (("task", "Task", "object-select-symbolic"), ("event", "Event", "x-office-calendar-symbolic"),
                                  ("habit", "Habit", "media-playlist-repeat-symbolic")):
            self.kind.add(Adw.Toggle(name=name, label=label, icon_name=icon))
        self.kind.set_active_name(kind)
        self.kind.connect("notify::active-name", lambda *_: self.update())
        self.kind.set_visible(item is None)
        box.append(self.kind)
        if item and kind == "task":
            levels = Adw.ToggleGroup(homogeneous=True)
            for key, name, ic in LEVELS:
                levels.add(Adw.Toggle(name=key, label=name))
            levels.set_active_name(item.get("status") if item.get("status") in LEVEL else "active")
            levels.connect("notify::active-name", lambda g, _p: win.set_level(item["uid"], g.get_active_name()))
            box.append(levels)
        self.plain = boxed()
        self.what = Adw.EntryRow(title="Title")
        self.what.connect("changed", lambda *_: self.update())
        self.what.connect("entry-activated", lambda *_: self.save())
        self.when = Adw.EntryRow(title="When")
        self.when.connect("changed", lambda *_: self.update())
        self.when.connect("entry-activated", lambda *_: self.save())
        first = (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        self.all_day = Adw.SwitchRow(title="All day")
        self.all_day.connect("notify::active", lambda *_: self.update())
        self.starts = DateTimeRow("Starts", first, self.moved_start)
        self.ends = DateTimeRow("Ends", first + timedelta(hours=1), self.update, start_of=lambda: self.starts.value)
        self.place = Adw.EntryRow(title="Place")
        self.notes = Adw.EntryRow(title="Notes")
        for r in (self.what, self.when, self.all_day, self.starts, self.ends, self.place, self.notes):
            self.plain.append(r)
        self.tags = TagsRow(win.cache, (item or {}).get("tags") or [], self.update)
        self.plain.append(self.tags)
        self.extras = Extras(self, "item")
        self.extras.add("tags", "Tags", self.tags, lambda: bool(item and item.get("tags")),
                        allowed=lambda: self.kind.get_active_name() != "habit", on_add=lambda: self.tags.button.popup())
        self.extras.add("place", "Place", self.place, lambda: bool(item and item.get("location")),
                        allowed=lambda: self.kind.get_active_name() == "event")
        self.extras.add("notes", "Notes", self.notes, lambda: bool(item and (item.get("description") or "").strip()),
                        allowed=lambda: self.kind.get_active_name() != "habit")
        self.last_start = self.starts.value
        if item:
            self.fill_from(item)
        plain_box = vbox(6)
        plain_box.append(self.plain)
        plain_box.append(self.extras.button)
        box.append(plain_box)
        self.habit_list = boxed()
        self.habit = HabitForm(self.habit_list, None, self.update, self)
        self.habit_box = vbox(6)
        self.habit_box.append(self.habit_list)
        self.habit_box.append(self.habit.extras.button)
        box.append(self.habit_box)
        self.go = dialog_frame(self, box, "Save" if item else "Add", self.save)
        sized(self, 480, 420)
        self.update()
        if not item:
            self.set_focus(self.what if kind != "habit" else self.habit.title)

    def fill_from(self, it: dict[str, Any]) -> None:
        self.what.set_text(it.get("title") or "")
        if "due_at" in it:
            at = it.get("due_at") or ""
            if at:
                self.when.set_text(at[:10] + ("" if at[11:16] in ("", "23:59") else " " + at[11:16]))
        elif it.get("start_at"):
            start = datetime.fromisoformat(it["start_at"][:19])
            end = datetime.fromisoformat(it["end_at"][:19]) if it.get("end_at") else start + timedelta(hours=1)
            if it.get("all_day"):
                end = max(start, end - timedelta(days=1))  # stored as the next midnight; shown as the last day
            self.all_day.set_active(bool(it.get("all_day")))
            self.starts.set(start)
            self.ends.set(end)
            self.last_start = start
        self.place.set_text(it.get("location") or "")
        self.notes.set_text(it.get("description") or "")

    def moved_start(self) -> None:
        """Moving the start moves the end with it, so the event keeps its length."""
        self.ends.set(self.ends.value + (self.starts.value - self.last_start))
        self.last_start = self.starts.value
        self.update()

    def event_times(self) -> dict[str, Any] | None:
        s_, e_ = self.starts.value, self.ends.value
        if self.all_day.get_active():
            if e_.date() < s_.date():
                return None
            return {"all_day": True, "start_at": f"{s_.date().isoformat()}T00:00:00",
                    "end_at": f"{(e_.date() + timedelta(days=1)).isoformat()}T00:00:00"}
        if e_ <= s_:
            return None
        return {"all_day": False, "start_at": s_.isoformat(timespec="seconds"), "end_at": e_.isoformat(timespec="seconds")}

    def moment(self) -> datetime | None:
        from ..cli import parse_when

        text = self.when.get_text().strip()
        if not text:
            return None
        try:
            return datetime.fromisoformat(parse_when(text))
        except (ValueError, TypeError):
            return None

    def has_clock(self) -> bool:
        return any(":" in w or (w.isdigit() and len(w) <= 2) for w in self.when.get_text().split())

    def update(self) -> None:
        if not hasattr(self, "go"):  # rows filled in before the header exists
            return
        kind = self.kind.get_active_name()
        self.plain.get_parent().set_visible(kind != "habit")
        self.habit_box.set_visible(kind == "habit")
        event = kind == "event"
        self.when.set_visible(not event)
        for r in (self.all_day, self.starts, self.ends):
            r.set_visible(event)
        for r in (self.starts, self.ends):
            r.set_all_day(self.all_day.get_active())
        self.extras.refresh()
        if kind == "habit":
            self.go.set_sensitive(self.habit.valid())
            return
        if event:
            at = None
            bad = self.event_times() is None
            (self.ends.add_css_class if bad else self.ends.remove_css_class)("error")
        else:
            at = self.moment()
            bad = bool(self.when.get_text().strip()) and at is None
            (self.when.add_css_class if bad else self.when.remove_css_class)("error")
        ok = bool(self.what.get_text().strip()) and not bad
        if self.item:
            changed = ok and bool(self.edit_fields(kind, self.what.get_text().strip(), at)[1])
            self.go.set_sensitive(changed)
            self.cancel_button.set_label("Cancel" if changed else "Close")
        else:
            self.go.set_sensitive(ok)

    def save(self) -> None:
        if not self.go.get_sensitive():
            return
        kind, cache = self.kind.get_active_name(), self.win.cache
        if kind == "habit":
            self.win.saved(f"Added: {save_habit(self.win, self.habit, None)}")
            self.close()
            return
        title, at = self.what.get_text().strip(), self.moment()
        if self.item:
            self.save_edit(kind, title, at)
            return
        if kind == "task":
            due = (at.isoformat(timespec="seconds") if at and self.has_clock() else
                   f"{(at.date() if at else date.today()).isoformat()}T23:59:00")  # a day without a time: due by its end
            fields = {"title": title, "due_at": due, "status": "active"}
            if self.notes.get_text().strip():
                fields["description"] = self.notes.get_text().strip()
            if self.tags.chosen:
                fields["tags"] = list(self.tags.chosen)
            cache.create("tasks", fields)
        else:
            fields = {"title": title, **(self.event_times() or {})}
            if self.place.get_text().strip():
                fields["location"] = self.place.get_text().strip()
            if self.notes.get_text().strip():
                fields["description"] = self.notes.get_text().strip()
            if self.tags.chosen:
                fields["tags"] = list(self.tags.chosen)
            cache.create("events", fields)
        self.win.changed()
        self.win.saved(f"Added: {title}")
        self.close()

    def save_edit(self, kind: str, title: str, at: datetime | None) -> None:
        table, fields = self.edit_fields(kind, title, at)
        if fields:
            self.win.cache.change(table, self.item["uid"], fields)
            self.win.changed()
            self.win.saved(f"Saved: {title}")
        self.close()

    def edit_fields(self, kind: str, title: str, at: datetime | None) -> tuple[str, dict[str, Any]]:
        """Only what changed."""
        it, fields = self.item, {}
        if title != it.get("title"):
            fields["title"] = title
        notes = self.notes.get_text().strip()
        if notes != (it.get("description") or "").strip():
            fields["description"] = notes
        if sorted(self.tags.chosen) != sorted(it.get("tags") or []):
            fields["tags"] = list(self.tags.chosen)
        if kind == "task":
            due = (at.isoformat(timespec="seconds") if at and self.has_clock() else
                   f"{(at.date() if at else date.today()).isoformat()}T23:59:00")
            if self.when.get_text().strip() and due != (it.get("due_at") or "")[:19]:
                fields["due_at"] = due
            table = "tasks"
        else:
            table = "events"
            times = self.event_times() or {}
            fields.update({k: v for k, v in times.items() if v != (it.get(k)[:19] if isinstance(it.get(k), str) else it.get(k))})
            place = self.place.get_text().strip()
            if place != (it.get("location") or ""):
                fields["location"] = place
        return table, fields


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", self.on_activate)
        self.connect("startup", self.on_startup)

    def on_activate(self, _app) -> None:
        what = os.environ.pop("CURO_OPEN", "")  # started by the service for Files
        self.win().present()
        if what:
            GLib.idle_add(lambda: (self.open_at(what), False)[-1])

    def on_startup(self, _app) -> None:
        from .. import crash

        crash.install("desktop-window")
        from .widgets import app_icon
        app_icon(APP_ID)
        for name, accels, fn in (("settings", ["<Control>comma"], lambda: self.win().open_settings()),
                                 ("activity", ["<Control>h"], lambda: self.win().show_activity()),
                                 ("shortcuts", ["<Control>question"], self.shortcuts),
                                 ("about", [], self.about),
                                 ("new", ["<Control>n"], lambda: self.win().new_item()),
                                 ("sync", ["<Control>r", "F5"], lambda: self.win().sync()),
                                 ("quit", ["<Control>q"], self.quit)):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", lambda _a, _p, fn=fn: fn())
            self.add_action(action)
            if accels:
                self.set_accels_for_action(f"app.{name}", accels)
        opener = Gio.SimpleAction(name="open", parameter_type=GLib.VariantType.new("s"))  # from Files: volume:<kind> or a page
        opener.connect("activate", lambda _a, p: self.open_at(p.get_string()))
        self.add_action(opener)
        for i, (key, *_rest) in enumerate(PAGES, 1):
            action = Gio.SimpleAction(name=f"page-{key}")
            action.connect("activate", lambda _a, _p, key=key: self.win().show(key))
            self.add_action(action)
            self.set_accels_for_action(f"app.page-{key}", [f"<Alt>{i}"])
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def win(self) -> Window:
        return self.props.active_window or Window(self)

    def open_at(self, what: str) -> None:
        """Brings the window up at a volume's edit window (`volume:<kind>`) or at a page."""
        win = self.win()
        win.present()
        if what.startswith(("volume:", "stop:")):
            from ..files import folders

            verb, kind = what.split(":", 1)
            if kind in (folders.state().get("folders") or {}):
                win.show("manage")
                if verb == "stop":
                    win.stop_folder(kind)  # asks first, as in the window
                else:
                    VolumeEditor(win, kind).present(win)
        elif what.startswith(("task:", "event:")):
            kind, uid = what.split(":", 1)
            item = win.cache.get(kind + "s", uid)
            if item:
                NewItem(win, kind, item=item).present(win)
        elif what == "settings":
            win.open_settings()
        elif what in dict((k, 1) for k, *_r in PAGES):
            win.show(what)

    def shortcuts(self) -> None:
        from .widgets import shortcuts_dialog

        general = [("New task, event or habit", "<Control>n"), ("Sync now", "<Control>r"), ("Activity", "<Control>h"),
                   ("Settings", "<Control>comma"), ("Keyboard shortcuts", "<Control>question"), ("Quit", "<Control>q")]
        tabs = [(label, f"<Alt>{i}") for i, (_key, label, _icon) in enumerate(PAGES, 1)]
        shortcuts_dialog([("General", general), ("Tabs", tabs)]).present(self.win())

    def about(self) -> None:
        Adw.AboutDialog(application_name="Secretary", application_icon=APP_ID, version=__version__, developer_name="István",
                        comments="Your Curodesk on this computer: today, folders and reminders, inside GNOME.",
                        license_type=Gtk.License.CUSTOM, license="Private").present(self.win())


def main() -> int:
    if not new_enough():
        raise SystemExit(f"The window needs libadwaita 1.7 or newer (this system has {Adw.MAJOR_VERSION}.{Adw.MINOR_VERSION}). "
                         "Everything works in `curo tui` meanwhile.")
    return App().run([])


# Kept in window_habits.py (files stay under about 2,000 lines); imported here last, as they use what is above.
from .window_habits import HabitForm, save_habit, HEAT_WEEKS, HabitPanel, BAR_DAYS, bar_values, _show_bars, empty_grid, HabitEditor, streak_words, fact, choose_folder, VolumeDialog, STORAGE_COLOURS, StorageWindow, VolumeEditor  # noqa: E402,F401
