"""Secretary: the habit panel and editor, and the volume and storage dialogs; split from window.py."""

from __future__ import annotations

from pathlib import Path
from datetime import date, timedelta
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import config  # noqa: E402
from .widgets import background, button_row, confirm, esc, flat_button, open_path, row, switch  # noqa: E402

from .window import DAYS, Extras, MON, Window, _num, boxed, column, day_words, dialog_frame, empty, scroller, section, sized, vbox  # noqa: E402


class HabitForm:
    """Name, how often, an amount, a reminder: the rows a habit needs, for making one and for changing it."""

    def __init__(self, lb: Gtk.ListBox, h: dict[str, Any] | None, on_change: Callable[[], None], owner: Gtk.Widget):
        h = h or {}
        self.h = h
        self.title = Adw.EntryRow(title="Name", text=h.get("title") or "")
        self.title.connect("changed", lambda *_: on_change())
        label = h.get("recurrence_label") or ""
        self.often = Adw.ComboRow(title="How often", model=Gtk.StringList.new(["Every day", "On some days", "A few times a week"]),
                                  subtitle=esc(label if label not in ("", "Daily", "Every day") else ""))
        self.often_touched = not h
        self.often.connect("notify::selected", lambda *_: (setattr(self, "often_touched", True), self.update(), on_change()))
        self.days_row = Adw.PreferencesRow(activatable=False)
        chips = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, margin_top=10, margin_bottom=10, margin_start=10, margin_end=10)
        self.days: dict[str, Gtk.ToggleButton] = {}
        for code, label in DAYS:
            b = Gtk.ToggleButton(label=label, active=code not in ("SA", "SU"), css_classes=["day-chip", "pill"])
            b.connect("toggled", lambda *_: on_change())
            self.days[code] = b
            chips.append(b)
        self.days_row.set_child(chips)
        self.times = Adw.SpinRow.new_with_range(1, 7, 1)
        self.times.set_title("Times a week")
        self.times.set_value(3)
        self.amount = Adw.ExpanderRow(title="Count an amount", show_enable_switch=True, enable_expansion=bool(h.get("is_quantity")))
        self.target = Adw.SpinRow.new_with_range(1, 100000, 1)
        self.target.set_title("A day")
        self.target.set_value(float(h.get("target") or 1) if h.get("is_quantity") else 10)
        self.unit = Adw.EntryRow(title="Unit", text=h.get("unit") or "")
        self.amount.add_row(self.target)
        self.amount.add_row(self.unit)
        self.remind = Adw.EntryRow(title="Reminder (HH:MM)", text=h.get("reminder_time") or "")
        self.remind.connect("changed", lambda *_: on_change())
        for r in (self.title, self.often, self.days_row, self.times, self.amount, self.remind):
            lb.append(r)
        self.extras = Extras(owner, "habitform")
        self.extras.add("amount", "Count an Amount", self.amount, lambda: bool(h.get("is_quantity")),
                        on_add=lambda: (self.amount.set_enable_expansion(True), self.amount.set_expanded(True)))
        self.extras.add("reminder", "Reminder", self.remind, lambda: bool(h.get("reminder_time")))
        self.extras.refresh()
        self.update()

    def update(self) -> None:
        sel = self.often.get_selected()
        self.days_row.set_visible(sel == 1)
        self.times.set_visible(sel == 2)

    def valid(self) -> bool:
        t = self.remind.get_text().strip()
        ok_time = not t or (len(t) == 5 and t[2] == ":" and t[:2].isdigit() and t[3:].isdigit() and int(t[:2]) < 24 and int(t[3:]) < 60)
        (self.remind.remove_css_class if ok_time else self.remind.add_css_class)("error")
        days_ok = self.often.get_selected() != 1 or any(b.get_active() for b in self.days.values())
        return bool(self.title.get_text().strip()) and ok_time and days_ok

    def fields(self) -> dict[str, Any]:
        out: dict[str, Any] = {"title": self.title.get_text().strip()}
        if self.often_touched:
            sel = self.often.get_selected()
            out["repeat"] = ({"every": "day"} if sel == 0 else
                             {"every": "days", "days": [c for c, b in self.days.items() if b.get_active()]} if sel == 1 else
                             {"every": "week", "times": int(self.times.get_value())})
        if self.amount.get_enable_expansion():
            out.update(target=self.target.get_value(), unit=self.unit.get_text().strip())
        elif self.h.get("is_quantity"):
            out.update(target=1, unit="")
        reminder = self.remind.get_text().strip()
        if reminder != (self.h.get("reminder_time") or ""):
            out["reminder_time"] = reminder
        return out


def save_habit(win: Window, form: HabitForm, h: dict[str, Any] | None) -> str:
    """Makes the habit, or sends only what changed. The list shows it at once; the server gets it with the next sync."""
    fields = form.fields()
    cache = win.cache
    counted = form.amount.get_enable_expansion()
    if h:
        changed = {k: v for k, v in fields.items() if k == "repeat" or v != h.get(k)}
        if changed:
            cache.change("habits", h["uid"], changed)
            item = cache.get("habits", h["uid"]) or {}
            item.pop("repeat", None)
            item["is_quantity"] = counted
            cache.put("habits", item)
    else:
        item = cache.create("habits", fields)
        item.update(is_quantity=counted, today=date.today().isoformat(), today_value=0, done_today=False, due_today=True, current_streak=0)
        item.pop("repeat", None)
        cache.put("habits", item)
    win.changed()
    return fields["title"]


HEAT_WEEKS = 18


class HabitPanel(Gtk.Box):
    """Under an opened habit: its run in three numbers, the last weeks as a heatmap (a column a week, Monday on top; full is
    done, half is part of the amount, a ring is today), and Edit. The days come from the server and are kept for offline."""

    def __init__(self, win: "Window", h: dict[str, Any]):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=14, margin_bottom=12,
                         margin_start=14, margin_end=14)
        self.win, self.h = win, h
        stats = Gtk.Box(homogeneous=True)
        unit = h.get("streak_unit") or "day"
        for value, label in ((h.get("current_streak") or 0, "Now"), (h.get("longest_streak") or 0, "Best")):
            stats.append(self.stat(f"{value} {unit}{'s' if value != 1 else ''}", label))
        stats.append(self.stat(f"{round(100 * float(h.get('completion_rate') or 0))}%", "Kept"))
        self.append(stats)
        self.grid = Gtk.Grid(column_spacing=3, row_spacing=3, halign=Gtk.Align.CENTER)
        self.append(self.grid)
        import json

        try:
            kept = json.loads(win.cache.meta(f"habit_days:{h['uid']}", "") or "null")
        except ValueError:
            kept = None
        self.show_days(kept if kept is not None else [])

    def show_bars(self, days: list[dict[str, Any]]) -> None:
        _show_bars(self, days)

    @staticmethod
    def stat(value: str, label: str) -> Gtk.Widget:
        b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        b.append(Gtk.Label(label=value, css_classes=["heading", "numeric"]))
        b.append(Gtk.Label(label=label, css_classes=["caption", "dim-label"]))
        return b

    def show_days(self, days: list[dict[str, Any]]) -> None:
        if self.h.get("is_quantity"):
            return self.show_bars(days)
        empty_grid(self.grid)
        target = float(self.h.get("target") or 1) if self.h.get("is_quantity") else 1.0
        values = {d.get("date"): float(d.get("value") or 0) or (0 if self.h.get("is_quantity") else 1) for d in days}
        today = date.today()
        values[today.isoformat()] = float(self.h.get("today_value") or (1 if self.h.get("done_today") else 0))
        first = today - timedelta(days=today.weekday() + 7 * (HEAT_WEEKS - 1))
        for i in range(HEAT_WEEKS * 7):
            d = first + timedelta(days=i)
            v = values.get(d.isoformat(), 0)
            cls = ["heat"]
            if d > today:
                cls.append("future")
            elif v >= target:
                cls.append("done")
            elif v > 0:
                cls.append("part")
            if d == today:
                cls.append("today")
            words = f"{d.day} {MON[d.month - 1]}"
            if d <= today:
                words += f": {_num(v)} of {_num(target)} {self.h.get('unit') or ''}".rstrip() if self.h.get("is_quantity") \
                    else (": done" if v >= target else "")
            self.grid.attach(Gtk.Box(css_classes=cls, tooltip_text=words), i // 7, i % 7, 1, 1)


BAR_DAYS = 30


def bar_values(h: dict[str, Any], days: list[dict[str, Any]]) -> list[tuple[date, float]]:
    """The last 30 days of a counted habit, oldest first, today from the habit itself."""
    values = {d.get("date"): float(d.get("value") or 0) for d in days}
    today = date.today()
    values[today.isoformat()] = float(h.get("today_value") or 0)
    return [(d, values.get(d.isoformat(), 0.0)) for d in (today - timedelta(days=BAR_DAYS - 1 - i) for i in range(BAR_DAYS))]


def _show_bars(self: "HabitPanel", days: list[dict[str, Any]]) -> None:
    """A counted habit: a bar a day for 30 days, its height the amount, the target a faint line; a kept day is full blue."""
    empty_grid(self.grid)
    self.bars = bar_values(self.h, days)
    target = float(self.h.get("target") or 1)
    area = Gtk.DrawingArea(content_width=BAR_DAYS * 10, content_height=72, has_tooltip=True)

    def draw(widget, cr, w, h_px) -> None:
        top = max([v for _d, v in self.bars] + [target]) * 1.1 or 1
        style = widget.get_color()
        accent = Adw.StyleManager.get_default().get_accent_color_rgba()
        step = w / BAR_DAYS
        for i, (_d, v) in enumerate(self.bars):
            bh = max(2.0, h_px * v / top) if v > 0 else 2.0
            if v >= target:
                cr.set_source_rgba(accent.red, accent.green, accent.blue, 1)
            elif v > 0:
                cr.set_source_rgba(accent.red, accent.green, accent.blue, 0.45)
            else:
                cr.set_source_rgba(style.red, style.green, style.blue, 0.12)
            cr.rectangle(i * step + 1.5, h_px - bh, step - 3, bh)
            cr.fill()
        y = h_px - h_px * target / top
        cr.set_source_rgba(style.red, style.green, style.blue, 0.35)
        cr.set_line_width(1)
        cr.set_dash([3, 3])
        cr.move_to(0, y)
        cr.line_to(w, y)
        cr.stroke()

    def tip(widget, x, _y, _kb, tooltip) -> bool:
        i = min(BAR_DAYS - 1, max(0, int(x / (widget.get_width() / BAR_DAYS))))
        d, v = self.bars[i]
        tooltip.set_text(f"{d.day} {MON[d.month - 1]}: {_num(v)} of {_num(target)} {self.h.get('unit') or ''}".rstrip())
        return True

    area.set_draw_func(draw)
    area.connect("query-tooltip", tip)
    self.grid.attach(area, 0, 0, 1, 1)


def empty_grid(grid: Gtk.Grid) -> None:
    while (c := grid.get_first_child()) is not None:
        grid.remove(c)


class HabitEditor(Adw.Dialog):
    """One modal for a habit: today (logged at once, with Undo) and this week on top, then the habit itself (saved with Save),
    then pause and stop. Also makes a new habit."""

    def __init__(self, win: Window, h: dict[str, Any] | None, type_amount: bool = False):
        super().__init__(title=(h.get("title") or "Habit") if h else "New Habit", content_width=480)
        self.win, self.h = win, h
        self.uid = h["uid"] if h else ""
        self.type_amount = type_amount
        box = vbox(24, margin_top=6, margin_bottom=24, margin_start=18, margin_end=18)
        self.live = vbox(24)
        box.append(self.live)
        lb = boxed()
        self.form = HabitForm(lb, h, self.update, self)
        form_box = vbox(6)
        form_box.append(lb)
        form_box.append(self.form.extras.button)
        if h:
            section(box, "Habit", form_box)
            more = boxed()
            if h.get("paused_today"):
                more.append(button_row("Resume Now", lambda: self.pause(None), icon="media-playback-start-symbolic"))
            else:
                more.append(button_row("Pause for a Week", lambda: self.pause((date.today() + timedelta(days=7)).isoformat()),
                                       icon="media-playback-pause-symbolic"))
            more.append(button_row("Stop Tracking…", self.archive, "destructive-action"))
            box.append(more)
        else:
            box.append(form_box)
        self.go = dialog_frame(self, scroller(box, 480), "Save" if h else "Add", self.save)
        self.get_child().get_content().set_propagate_natural_height(True)
        sized(self, 480, 420)
        self.start = self.form.fields() if h else None
        if h:
            self.fill_today()
        else:
            self.set_focus(self.form.title)
        self.update()

    # the habit itself ---------------------------------------------------------------------------------------------
    def changes(self) -> bool:
        return self.h is None or self.form.fields() != self.start

    def update(self) -> None:
        changed = self.changes()
        self.go.set_sensitive(self.form.valid() and changed)
        if self.h:
            self.cancel_button.set_label("Cancel" if changed else "Close")

    def save(self) -> None:
        if self.form.valid() and self.changes():
            self.win.saved(f"Saved: {save_habit(self.win, self.form, self.h)}")
            self.close()

    def pause(self, end: str | None) -> None:
        self.win.cache.pause_habit(self.h["uid"], end)
        self.win.changed()
        self.win.saved(f"{self.h['title']}: paused until {day_words(end)}" if end else f"{self.h['title']}: on again")
        self.close()

    def archive(self) -> None:
        def go() -> None:
            uid, title = self.h["uid"], self.h["title"]
            item = self.win.cache.get("habits", uid)
            self.win.cache.change("habits", uid, {"archived": True})
            self.win.cache.drop("habits", uid)

            def undo() -> None:
                self.win.cache.put("habits", item)
                self.win.cache.change("habits", uid, {"archived": False})
                self.win.changed()

            self.win.changed()
            self.win.saved(f"Stopped tracking {title}", undo)
            self.close()

        confirm(self, "Stop tracking this habit?", "It leaves your list. Its history stays on the server.", "Stop Tracking", go)

    # today and this week ------------------------------------------------------------------------------------------
    def habit(self) -> dict[str, Any]:
        return self.win.cache.get("habits", self.uid) or {}

    def fill_today(self) -> None:
        empty(self.live)
        h = self.habit()
        if not h:
            return
        unit = h.get("unit") or ""
        target = float(h.get("target") or 1)
        value = float(h.get("today_value") or 0)

        today_box = boxed()
        if h.get("paused_today"):
            today_box.append(row("Paused" + (f" until {day_words(h['paused_until'])}" if h.get("paused_until") else ""),
                                 icon="media-playback-pause-symbolic"))
        elif h.get("is_quantity"):
            now = Adw.ActionRow(title=f"{_num(value)} of {_num(target)} {unit}".strip(), subtitle=esc(streak_words(h)))
            less = Gtk.Button(icon_name="list-remove-symbolic", valign=Gtk.Align.CENTER, css_classes=["circular", "flat"],
                              tooltip_text="Take one back", sensitive=value > 0)
            less.connect("clicked", lambda _b: self.set_value(value - 1))
            more = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER, css_classes=["circular", "flat"],
                              tooltip_text="One more")
            more.connect("clicked", lambda _b: self.set_value(value + 1))
            now.add_suffix(less)
            now.add_suffix(more)
            today_box.append(now)
            add = Adw.EntryRow(title=f"Add {unit}".strip() if unit else "Add", show_apply_button=True,
                               input_purpose=Gtk.InputPurpose.NUMBER, tooltip_text="A minus takes away")
            add.connect("apply", lambda e: self.typed(e, lambda n: value + n))
            add.connect("entry-activated", lambda e: self.typed(e, lambda n: value + n))
            today_box.append(add)
            if self.type_amount:
                self.set_focus(add)
                self.type_amount = False
        else:
            done = Adw.SwitchRow(title="Done today", subtitle=esc(streak_words(h)), active=bool(h.get("done_today")))
            done.connect("notify::active", lambda s_, _p: self.tick(s_.get_active()))
            today_box.append(done)
        section(self.live, "Today", today_box)


    def typed(self, entry: Adw.EntryRow, to: Callable[[float], float]) -> None:
        text = entry.get_text().strip().replace(" ", "").replace(",", ".")
        try:
            n = float(text)
        except ValueError:
            entry.add_css_class("error")
            return
        self.set_value(to(n))

    def set_value(self, value: float) -> None:
        self.win.log_amount(self.habit(), value)
        self.fill_today()

    def tick(self, on: bool) -> None:
        h = self.habit()
        self.win.cache.tick_habit(self.uid, on)
        self.win.changed()

        def undo() -> None:
            self.win.cache.tick_habit(self.uid, not on)
            self.win.changed()

        self.win.saved(f"{h.get('title')}: {'done' if on else 'not done'} today", undo)


def streak_words(h: dict[str, Any]) -> str:
    n, u = h.get("current_streak") or 0, h.get("streak_unit") or "day"
    return f"{n} {u}{'s' if n != 1 else ''} in a row" if n else ""


def fact(title: str, value: str) -> Adw.ActionRow:
    r = Adw.ActionRow(title=esc(title))
    r.add_suffix(Gtk.Label(label=value, css_classes=["dim-label"]))
    return r


def choose_folder(win: Gtk.Window, title: str, kind: str, then: Callable[[Path], None]) -> None:
    """Asks where a synced folder goes: the GNOME folder picker, opened at the user's own Music, Pictures, Videos or
    Documents folder; `then` gets the folder picked (nothing on cancel)."""
    from ..files import folders

    def picked(dialog: Gtk.FileDialog, result) -> None:
        try:
            f = dialog.select_folder_finish(result)
        except GLib.Error:
            return
        if f.get_path():
            then(Path(f.get_path()))

    Gtk.FileDialog(title=title, initial_folder=Gio.File.new_for_path(str(folders.suggestion(kind)))).select_folder(win, None, picked)


class VolumeDialog(Adw.Dialog):
    """One step to a new volume: a name and its folder, or one of the server's. Every volume asks where it goes (the folder
    picker, opened at a suggestion): there is no fixed place."""

    def __init__(self, win: Window, kinds: list[str]):
        from ..files import folders

        super().__init__(title="New Volume")
        self.win, self.path = win, None
        box = vbox(18, margin_top=6, margin_bottom=24, margin_start=18, margin_end=18)
        lb = boxed()
        self.name = Adw.EntryRow(title="Name")
        self.name.connect("changed", lambda *_: self.update())
        self.name.connect("entry-activated", lambda *_: self.make())
        lb.append(self.name)
        self.where = row("Folder", "", "folder-symbolic", activatable=True)
        self.where.add_suffix(Gtk.Image(icon_name="document-open-symbolic", css_classes=["dim-label"]))
        self.where.connect("activated", lambda _r: self.pick())
        lb.append(self.where)
        box.append(lb)
        self.heading = Gtk.Label(label="From the server", xalign=0, css_classes=["heading"], visible=bool(kinds))
        box.append(self.heading)
        self.server = boxed()
        self.server.set_visible(bool(kinds))
        for kind in kinds:
            r = row(folders.LABELS.get(kind, kind), "", Window.FOLDER_ICONS.get(kind, "folder-symbolic"), activatable=True)
            r.add_suffix(Gtk.Image(icon_name="list-add-symbolic", css_classes=["dim-label"]))
            r.connect("activated", lambda _r, k=kind: self.add_server(k))
            self.server.append(r)
        box.append(self.server)
        self.go = dialog_frame(self, scroller(box, 460), "Create", self.make)
        background(self.joinable, self.show_joinable)
        sized(self, 460, 420)
        self.update()
        self.set_focus(self.name)

    def update(self) -> None:
        from ..files import folders

        self.where.set_subtitle(esc(folders.pretty(self.path)) if self.path else "Choose…")
        self.go.set_sensitive(bool(self.name.get_text().strip()))

    def pick(self, then: Callable[[], None] | None = None, title: str = "Folder for the volume", kind: str = "") -> None:
        """The GNOME folder picker, opened at a suggestion; `then` runs once a folder is picked (nothing on cancel)."""
        def got(path: Path) -> None:
            self.path = path
            if not self.name.get_text().strip():
                self.name.set_text(path.name)
            self.update()
            if then:
                then()

        choose_folder(self.win, title, kind, got)

    @staticmethod
    def joinable() -> list[dict]:
        """Volumes made on other computers that this one can join (FS-15); none offline or on an older server."""
        from ..files import folders

        server = folders.sealed_or_none(config.load())
        if server is None:
            return []
        try:
            return [v for v in folders.server_volumes(server) if not v.get("here")]
        except Exception:  # noqa: BLE001
            return []

    def show_joinable(self, items, _err) -> None:
        for v in items or []:
            r = row(v["name"], "", "folder-remote-symbolic", activatable=True)
            r.add_suffix(Gtk.Image(icon_name="list-add-symbolic", css_classes=["dim-label"]))
            r.connect("activated", lambda _r, fid=v["folder_id"], name=v["name"]: self.join(fid, name))
            self.server.append(r)
        if items:
            self.heading.set_visible(True)
            self.server.set_visible(True)

    def join(self, folder_id: str, name: str) -> None:
        if self.path is None:
            choose_folder(self.win, f"Folder for {name}", "", lambda path: (setattr(self, "path", path), self.join(folder_id, name)))
            return
        self.close()
        self.win.join_volume(folder_id, name, self.path)

    def add_server(self, kind: str) -> None:
        """One of the server's folders: in the folder picked above, or asked for now."""
        from ..files import folders

        if self.path is None:
            choose_folder(self.win, f"Folder for {folders.label(kind)}", kind,
                          lambda path: (setattr(self, "path", path), self.add_server(kind)))
            return
        try:
            folders.set_place(kind, self.path)
        except folders.SyncthingError as exc:
            self.win.toast(str(exc))
            return
        self.close()
        self.win.keep(kind, True)

    def make(self) -> None:
        name = self.name.get_text().strip()
        if not name:
            return
        if self.path is None:
            choose_folder(self.win, f"Folder for {name}", "", lambda path: (setattr(self, "path", path), self.make()))
            return
        self.close()
        self.win.new_volume(name, self.path)


# one colour per folder in the Storage bar: GNOME's palette, the same order every time
STORAGE_COLOURS = ("#3584e4", "#2ec27e", "#e5a50a", "#c061cb", "#e66100", "#1c71d8", "#26a269", "#9141ac", "#986a44", "#01a3a4")


class StorageWindow(Adw.Dialog):
    """Storage (FS-13): the whole disk as one bar (each synced folder, other files, free room), then a row per folder with
    its size, which opens the folder's own window (Kept on this computer, parts kept on the server only), and the Bin."""

    def __init__(self, win: Window):
        super().__init__(title="Storage")
        self.win = win
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar())
        self.box = column()
        tv.set_content(scroller(self.box, 560))
        self.set_child(tv)
        sized(self, 520, 480)
        self.fill(win.storage_info or {})

    def fill(self, info: dict) -> None:
        from ..files.fuse import size_words

        empty(self.box)
        if not info:
            return
        total, free = info["disk_total"], info["disk_free"]
        rows = sorted(info.get("folders") or [], key=lambda f: -f["bytes"])
        ours = sum(f["bytes"] for f in rows) + info.get("bin_bytes", 0)
        other = max(0, total - free - ours)
        if info.get("warn"):
            self.box.append(Adw.Banner(title=esc(f"Almost full: {size_words(free)} free"), revealed=True))
        parts = [(f["label"], f["bytes"], STORAGE_COLOURS[i % len(STORAGE_COLOURS)]) for i, f in enumerate(rows)]
        parts += [("Bin", info.get("bin_bytes", 0), "#77767b"), ("Other files", other, "#c0bfbc")]
        self.box.append(self.bar(parts, total))
        group = Adw.PreferencesGroup()
        for i, f in enumerate(rows):
            r = Adw.ActionRow(title=esc(f["label"]), subtitle=esc(f"{f['files']:,} files".replace(",", " ")), activatable=True)
            r.add_prefix(self.dot(STORAGE_COLOURS[i % len(STORAGE_COLOURS)]))
            r.add_suffix(Gtk.Label(label=size_words(f["bytes"]), css_classes=["dim-label"]))
            r.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            r.connect("activated", lambda _r, k=f["kind"]: VolumeEditor(self.win, k).present(self.win))
            group.add(r)
        bin_row = Adw.ActionRow(title="Bin", subtitle="Kept 90 days")
        bin_row.add_prefix(self.dot("#77767b"))
        bin_row.add_suffix(Gtk.Label(label=size_words(info.get("bin_bytes", 0)), css_classes=["dim-label"]))
        bin_row.add_suffix(flat_button("folder-open-symbolic", "Open the Bin", lambda: open_path(self.win, info["bin_path"])))
        group.add(bin_row)
        for title, size, colour in (("Other files", other, "#c0bfbc"), ("Free", free, "")):
            r = Adw.ActionRow(title=title)
            r.add_prefix(self.dot(colour))
            r.add_suffix(Gtk.Label(label=size_words(size), css_classes=["dim-label"]))
            group.add(r)
        self.box.append(group)

    @staticmethod
    def dot(colour: str) -> Gtk.Widget:
        d = Gtk.DrawingArea(content_width=12, content_height=12, valign=Gtk.Align.CENTER)

        def draw(_a, cr, w, h):
            cr.arc(w / 2, h / 2, min(w, h) / 2 - (1 if not colour else 0), 0, 6.2832)
            if colour:
                rgba = Gdk.RGBA()
                rgba.parse(colour)
                cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 1)
                cr.fill()
            else:  # free room: an empty ring
                cr.set_source_rgba(0.5, 0.5, 0.5, 0.8)
                cr.set_line_width(1.5)
                cr.stroke()

        d.set_draw_func(draw)
        return d

    @staticmethod
    def bar(parts: list[tuple[str, int, str]], total: int) -> Gtk.Widget:
        """The disk as one rounded bar; a part too small to see still gets a sliver."""
        area = Gtk.DrawingArea(content_height=22, hexpand=True, margin_bottom=6)
        area.set_tooltip_text(None)

        def draw(_a, cr, w, h):
            r = h / 2
            cr.new_sub_path()
            cr.arc(r, r, r, 1.5708, 4.7124)
            cr.arc(w - r, r, r, 4.7124, 1.5708)
            cr.close_path()
            cr.clip_preserve()
            cr.set_source_rgba(0.5, 0.5, 0.5, 0.15)
            cr.fill()
            x = 0.0
            for _label, size, colour in parts:
                if size <= 0:
                    continue
                width = max(2.0, w * size / max(total, 1))
                rgba = Gdk.RGBA()
                rgba.parse(colour)
                cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, 1)
                cr.rectangle(x, 0, width, h)
                cr.fill()
                x += width

        area.set_draw_func(draw)
        return area


class VolumeEditor(Adw.Dialog):
    """Everything about one volume beyond its two rows (Paused, Folder): its name, its folder (click to move it), the parts
    kept on the server only, and Stop Syncing last. Each change applies at once. Groups with nothing in them don't show."""

    def __init__(self, win: Window, kind: str):
        from ..files import folders

        super().__init__(title=folders.label(kind))
        self.win, self.kind = win, kind
        self.tv = Adw.ToolbarView()
        self.tv.add_top_bar(Adw.HeaderBar())
        self.set_child(self.tv)
        sized(self, 480, 420)
        self.fill()

    def fill(self) -> None:
        from ..files import folders
        from ..files.fuse import size_words

        win, kind = self.win, self.kind
        s = folders.state()
        if kind not in (s.get("folders") or {}) and win.cfg.folders.get(kind) != "keep":
            self.close()  # gone (stopped here or elsewhere). Music, Books, Films by rsync have no Syncthing folder, yet stay
            return
        self.set_title(folders.label(kind))
        page = Adw.PreferencesPage()
        main = Adw.PreferencesGroup()
        if kind.startswith(folders.VOLUME_PREFIX):  # made here: its name is yours to change
            name = Adw.EntryRow(title="Name", text=folders.label(kind), show_apply_button=True)
            name.connect("apply", lambda e: win.rename_volume(kind, e.get_text()))
            main.add(name)
        else:
            main.add(row("Name", folders.label(kind)))
        place = row("Folder", folders.pretty(folders.local_path(kind)), "folder-symbolic", activatable=True)
        place.set_tooltip_text("Move to another folder: the files go with it, nothing downloads again")
        place.connect("activated", lambda _r: win.move_folder(kind))
        place.add_suffix(flat_button("folder-open-symbolic", "Open in Files", lambda: open_path(win, folders.local_path(kind))))
        place.add_suffix(Gtk.Image(icon_name="go-next-symbolic", css_classes=["dim-label"]))
        main.add(place)
        if kind in folders.MIRRORS:  # a copy of the server's: songs already elsewhere here need not download again
            fill = row("Fill from a folder here", "Copies what another folder already has; only the rest downloads",
                       "document-send-symbolic", activatable=True)
            fill.connect("activated", lambda _r: win.fill_folder(kind))
            fill.add_suffix(Gtk.Image(icon_name="go-next-symbolic", css_classes=["dim-label"]))
            main.add(fill)
        page.add(main)
        f = {x["kind"]: x for x in (win.storage_info or {}).get("folders") or []}.get(kind)
        mirror = bool(f and f["mirror"])
        parts = [(n, size) for n, size in (f or {}).get("parts") or [] if n != "(top)"] if mirror else []
        only = ((f or {}).get("server_only") or []) if mirror else []
        if parts or only:
            g = Adw.PreferencesGroup(title="Kept on this computer")
            for name, size in parts:
                g.add(switch(name, True, lambda on, n=name: win.server_only(kind, n, not on), size_words(size)))
            for name in only:
                g.add(switch(name, False, lambda on, n=name: win.server_only(kind, n, not on), "Server only"))
            page.add(g)
        end = Adw.PreferencesGroup()
        end.add(button_row("Stop Syncing…", lambda: win.stop_folder(kind), "destructive-action"))
        page.add(end)
        self.tv.set_content(page)
