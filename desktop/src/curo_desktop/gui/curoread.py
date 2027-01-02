"""Curoread for Desktop: books, comics and manga from your Curo, read here (GTK 4, libadwaita 1.7+).

It follows the web's Curoread pages (decisions D20, D21, 2026-12-26) in the Curodav look and Curosound's calm (DESIGN.md 26):
one header bar (sidebar, Back, one search in the middle, the menu), the places at the left (Home, Browse, then Reading and
Curoread's own collections, + beside their heading), and every page starting with its title.

- Home: Continue Reading as three equal cards, then Reading and Recently Added on the left, Figures and Collections on the right.
- Browse: only what has a file on the server, as covers; a series is one cover with its count on the corner.
- A series opens like an album in Curosound: a compact head (small cover, name, facts, Read Next, ⋯), then numbered rows with
  the year and how far each got.
- A book reads a chapter at a time (the server's text, kept once read, so it reads offline after), in the desktop's font or
  Literata on light, sepia or dark; a selection can be highlighted (Curodemic gathers highlights into notes). A comic or manga
  reads page by page from its archive, kept on this computer; manga goes right to left.
- The place read is shared with the web and the phone (one place per book), sent when the server answers, kept until then.

Offline is a normal state (DESIGN.md 30): the shelves come from what was kept, one card in the bell says so (DESIGN.md 38), places and highlights
wait. A list from the server that lost far more than usual is not taken until the person says so (31). Every part can be
switched off in Preferences (curoread/shelf.py PARTS, 32). Tracking, statuses and finding new books stay in Curotrack.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from .. import config  # noqa: E402
from ..curodemic import library  # noqa: E402
from ..curoread import files, shelf  # noqa: E402
from ..curoread.shelf import Shelf  # noqa: E402
from .curodemic import COVER_COLOURS, SERIF, register_fonts, system_font  # noqa: E402
from .bell import BellButton, board_of, toast_failures  # noqa: E402
from .widgets import app_icon, background, confirm, empty_state, esc, new_enough, shortcuts_dialog, status_page, switch  # noqa: E402

APP_ID = "org.curo.Library"
REFRESH_S = 300
PLACE_AFTER_S = 3
BOTH = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE

CSS = """
.cr-reader, .cr-reader text { font-family: %(reader)s; font-size: %(size)spt; letter-spacing: %(letters)spx; }
.cr-theme-light, .cr-theme-light text { background-color: #fdfdfc; color: #2b2b30; }
.cr-theme-sepia, .cr-theme-sepia text { background-color: #f6efdf; color: #3b3326; }
.cr-theme-dark, .cr-theme-dark text { background-color: #1f1f22; color: #dddad4; }
.cr-comic { background-color: #18181a; }
.cr-cover { border-radius: 6px; box-shadow: 0 2px 8px alpha(black, 0.25); }
.cr-cover-plain { border-radius: 6px; color: white; font-family: %(serif)s; font-weight: 600; padding: 10px;
                  box-shadow: 0 2px 8px alpha(black, 0.25); }
%(covers)s
.cr-tile-title { font-weight: 600; font-size: 0.92em; }
.cr-dim { color: alpha(currentColor, 0.6); font-size: 0.9em; }
.cr-sel > contents { padding: 6px; border-radius: 14px; }
.cr-dot { min-width: 24px; min-height: 24px; box-shadow: inset 0 0 0 1px alpha(black, 0.12); transition: transform 120ms; }
.cr-dot:hover { transform: scale(1.15); }
.cr-act { padding: 6px 4px; min-width: 64px; border-radius: 10px; }
.cr-act label { font-size: 0.82em; }
.cr-hl-dot { min-width: 10px; min-height: 10px; border-radius: 999px; }
.cr-hl-yellow { background-color: #f6d32d; } .cr-hl-blue { background-color: #3584e4; }
.cr-hl-orange { background-color: #e66100; } .cr-hl-purple { background-color: #9141ac; }
.cr-count { background-color: alpha(black, 0.62); color: white; border-radius: 999px; padding: 1px 8px; font-size: 0.82em;
            font-feature-settings: "tnum"; margin: 6px; }
.cr-num { color: alpha(currentColor, 0.55); font-feature-settings: "tnum"; min-width: 28px; }
.cr-page-title { font-size: 1.6em; font-weight: 700; }
.cr-section { font-weight: 700; font-size: 1.05em; }
.cr-card { padding: 10px; border-radius: 12px; background-color: alpha(currentColor, 0.05); }
.cr-fig-n { font-size: 1.5em; font-weight: 700; font-feature-settings: "tnum"; }
.cr-row { padding: 6px 4px; }
.cr-series-kind { color: alpha(currentColor, 0.6); font-size: 0.85em; font-weight: 600; }
.cr-series-name { font-size: 1.7em; font-weight: 700; }
.cr-bar { padding: 2px 6px; min-height: 36px; }
"""


def on(part: str) -> bool:
    return shelf.on(part)


def css() -> str:
    covers = "\n".join(f".cr-c{i} {{ background: linear-gradient({c}, shade({c}, 0.62)); }}" for i, c in enumerate(COVER_COLOURS))
    cfg = config.load()
    doc = system_font()
    return CSS % {"serif": SERIF, "reader": SERIF if cfg.curoread_font == "literata" else doc,
                  "size": max(9, min(28, int(cfg.curoread_size or 14))), "covers": covers,
                  "letters": layout_value(cfg, "letters")}


# the reading layout, as Foliate's: (title, low, high, step, default, how it reads)
LAYOUT = {"line": ("Line Height", 1.0, 2.4, 0.1, 1.5, lambda v: f"{v:.1f}×"),
          "letters": ("Letter Spacing", -1.0, 4.0, 0.5, 0.0, lambda v: f"{v:+.1f} px" if v else "Normal"),
          "paragraph": ("Paragraph Spacing", 0, 40, 3, 9, lambda v: f"{int(v)} px"),
          "width": ("Text Width", 420, 1200, 60, 720, lambda v: f"{int(v)} px")}


def layout_value(cfg: Any, key: str) -> float:
    _t, lo, hi, _s, default, _f = LAYOUT[key]
    try:
        v = float(getattr(cfg, "curoread_" + key))
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def clear(box: Gtk.Widget) -> None:
    while (c := box.get_first_child()) is not None:
        box.remove(c)


def texture(data: bytes | None) -> Gdk.Texture | None:
    if not data:
        return None
    try:
        return Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
    except GLib.Error:
        return None


def menu_at(widget: Gtk.Widget, items: list[tuple[str, Callable[[], None]]], x: float = 0, y: float = 0) -> None:
    """A row's menu, at the pointer: right-click and ⋯ open the same one."""
    pop = Gtk.Popover(has_arrow=False)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    for label, fn in items:
        b = Gtk.Button(label=label, css_classes=["flat"])
        b.get_child().set_xalign(0)
        b.connect("clicked", lambda _b, f=fn: (pop.popdown(), f()))
        box.append(b)
    pop.set_child(box)
    pop.set_parent(widget)
    if x or y:
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
    pop.connect("closed", lambda p: GLib.idle_add(lambda: (p.unparent(), False)[1]))
    pop.popup()


# Covers ----------------------------------------------------------------------------------------------------------------


def button_held(widget: Gtk.Widget) -> bool:
    """Whether the mouse button is still down (a selection still being dragged)."""
    seat = widget.get_display().get_default_seat()
    pointer = seat.get_pointer() if seat else None
    return bool(pointer and pointer.get_modifier_state() & Gdk.ModifierType.BUTTON1_MASK)

class Cover(Gtk.Widget):
    """A cover of a set size whatever the picture's own: a plain tile in one of the cover colours with the title (none on the
    small ones), replaced by the picture once it comes."""

    def __init__(self, win: "Win", item: dict[str, Any], width: int, height: int):
        super().__init__(overflow=Gtk.Overflow.HIDDEN, halign=Gtk.Align.START, valign=Gtk.Align.CENTER, hexpand=False, vexpand=False)
        self.add_css_class("cr-cover")
        self.w, self.h = width, height
        n = sum(map(ord, str(item.get("uid") or ""))) % len(COVER_COLOURS)
        self.child: Gtk.Widget = Gtk.Label(label=item.get("title") or "" if width >= 90 else "", wrap=True, xalign=0, yalign=1,
                                           css_classes=["cr-cover-plain", f"cr-c{n}"], lines=4, ellipsize=Pango.EllipsizeMode.END,
                                           wrap_mode=Pango.WrapMode.WORD_CHAR)
        self.child.set_parent(self)
        if item.get("cover"):
            win.cover(item["uid"], self.got)

    def do_measure(self, orientation: Gtk.Orientation, _for_size: int) -> tuple[int, int, int, int]:
        n = self.w if orientation == Gtk.Orientation.HORIZONTAL else self.h
        return n, n, -1, -1

    def do_size_allocate(self, width: int, height: int, baseline: int) -> None:
        self.child.allocate(width, height, baseline, None)

    def do_dispose(self) -> None:
        if self.child is not None:
            self.child.unparent()
            self.child = None

    def got(self, tex: Gdk.Texture | None) -> None:
        if tex is None or self.child is None:
            return
        self.child.unparent()
        self.child = Gtk.Picture(paintable=tex, content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        self.child.set_parent(self)
        self.queue_allocate()


def progress_bar(value: float, width: int = -1) -> Gtk.ProgressBar:
    bar = Gtk.ProgressBar(fraction=max(0.0, min(1.0, value)), valign=Gtk.Align.CENTER, hexpand=width < 0)
    if width > 0:
        bar.set_size_request(width, -1)
    return bar


# The library pages -----------------------------------------------------------------------------------------------------

STEP = 120  # covers or rows a page builds at a time


class Page(Gtk.ScrolledWindow):
    """A page of the library: its title first, then what it shows, at most 1200 px wide."""

    def __init__(self, win: "Win", key: str, title: str):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.win, self.key, self.title = win, key, title
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=36, margin_start=24, margin_end=24)
        self.set_child(Adw.Clamp(child=self.box, maximum_size=1200, tightening_threshold=900))

    def head(self, title: str, extra: Gtk.Widget | None = None) -> None:
        row = Gtk.Box(spacing=12)
        row.append(Gtk.Label(label=title, xalign=0, hexpand=True, css_classes=["cr-page-title"], ellipsize=Pango.EllipsizeMode.END))
        if extra is not None:
            row.append(extra)
        self.box.append(row)

    def fill(self) -> None:
        raise NotImplementedError


class Grid(Page):
    """Covers: Browse, Reading, a collection. A series stands as one cover with its count on the corner."""

    def __init__(self, win: "Win", key: str, title: str, items: Callable[[], list[dict[str, Any]]], sortable: bool = False,
                 empty: str = "Nothing Here"):
        super().__init__(win, key, title)
        self.items, self.sortable, self.empty = items, sortable, empty

    def fill(self) -> None:
        clear(self.box)
        sort = None
        if self.sortable:
            sort = Gtk.MenuButton(icon_name="view-sort-descending-symbolic", tooltip_text="Order", css_classes=["flat"])
            m = Gio.Menu()
            for key, label in (("added", "Recently Added"), ("title", "Title"), ("year", "Year"), ("recent", "Recently Read")):
                m.append(label, f"win.order::{key}")
            sort.set_menu_model(m)
        self.head(self.title, sort)
        query = self.win.query()
        got = [i for i in self.items() if not query or shelf.matches(i, query)]
        got = shelf.order(got, self.win.order_by) if self.sortable else got
        if not got:
            self.box.append(empty_state("system-search-symbolic" if query else "accessories-dictionary-symbolic",
                                        "No Results" if query else self.empty))
            return
        units = shelf.units(got, on("series") and not query)
        grid = config.load().curoread_grid
        # a shelf of thousands built at once took seconds before the page showed: the first covers come now, the rest as
        # the page is scrolled near its end
        first, self.rest = units[:STEP], units[STEP:]
        self.holder = self.win.tiles(first) if grid else self.win.rows(first)
        self.box.append(self.holder)
        if self.rest:
            adj = self.get_vadjustment()
            adj.connect("value-changed", self.more)
            adj.connect("changed", self.more)

    def more(self, adj: Gtk.Adjustment) -> None:
        if not self.rest or adj.get_value() + adj.get_page_size() < adj.get_upper() - 900:
            return
        batch, self.rest = self.rest[:STEP], self.rest[STEP:]
        if isinstance(self.holder, Gtk.FlowBox):
            self.win.add_tiles(self.holder, batch)
        else:
            self.win.add_rows(self.holder, batch)


class Home(Page):
    def fill(self) -> None:
        clear(self.box)
        s = self.win.shelf
        if not s.here() and not s.reading():
            self.box.append(empty_state("accessories-dictionary-symbolic", "Nothing to Read Here Yet"))
            return
        going = s.continuing(3)
        if going:
            self.box.append(Gtk.Label(label="Continue Reading", xalign=0, css_classes=["cr-section"]))
            cards = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=1, max_children_per_line=3, homogeneous=True,
                                column_spacing=12, row_spacing=12)  # three side by side, one under another in a narrow window
            for i in going:
                cards.append(self.continue_card(i))
            self.box.append(cards)
        cols = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=1, max_children_per_line=2, homogeneous=False,
                           column_spacing=24, row_spacing=18, valign=Gtk.Align.START)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, hexpand=True, width_request=280)
        shown = {i["uid"] for i in going}
        rest = shelf.units([i for i in s.reading() if i["uid"] not in shown], on("series"))
        fresh = shelf.units(s.recently_added(), on("series"))
        if rest and on("reading"):
            left.append(self.block("Reading", rest[:6], "reading" if len(rest) > 6 else ""))
        if fresh:
            left.append(self.block("Recently Added", fresh[:8], "browse" if len(fresh) > 8 else ""))
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, width_request=280)
        if on("figures"):
            right.append(self.figures())
        if on("collections") and s.collections:
            right.append(self.collections())
        cols.append(left)
        if right.get_first_child() is not None:
            cols.append(right)
        self.box.append(cols)

    def continue_card(self, i: dict[str, Any]) -> Gtk.Widget:
        box = Gtk.Box(spacing=12, css_classes=["cr-card"])
        box.append(Cover(self.win, i, 64, 94))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER, hexpand=True)
        text.append(Gtk.Label(label=i.get("title") or "", xalign=0, ellipsize=Pango.EllipsizeMode.END, lines=2, wrap=True,
                              wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=["cr-tile-title"]))
        text.append(Gtk.Label(label=", ".join(list(map(str, i.get("authors") or []))[:1]), xalign=0, ellipsize=Pango.EllipsizeMode.END,
                              css_classes=["cr-dim"]))
        text.append(progress_bar(shelf.fraction(i)))
        text.append(Gtk.Label(label=shelf.progress_text(i), xalign=0, css_classes=["cr-dim"]))
        box.append(text)
        btn = Gtk.Button(child=box, css_classes=["flat"], tooltip_text=i.get("title") or "")
        btn.connect("clicked", lambda _b: self.win.open_item(i))
        return btn

    def block(self, title: str, units: list[dict[str, Any]], more: str) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        head = Gtk.Box()
        head.append(Gtk.Label(label=title, xalign=0, hexpand=True, css_classes=["cr-section"]))
        if more:
            b = Gtk.Button(label="See All", css_classes=["flat"])
            b.connect("clicked", lambda _b: self.win.go(more))
            head.append(b)
        box.append(head)
        box.append(self.win.rows(units))
        return box

    def figures(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.append(Gtk.Label(label="Figures", xalign=0, css_classes=["cr-section"]))
        grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=1, max_children_per_line=2, homogeneous=True,
                           column_spacing=8, row_spacing=8, css_classes=["cr-card"])
        for n, label in self.win.shelf.figures():
            fig = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, margin_top=4, margin_bottom=4, margin_start=4)
            fig.append(Gtk.Label(label=str(n), xalign=0, css_classes=["cr-fig-n"]))
            fig.append(Gtk.Label(label=label, xalign=0, css_classes=["cr-dim"]))
            grid.append(fig)
        box.append(grid)
        return box

    def collections(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(Gtk.Label(label="Collections", xalign=0, css_classes=["cr-section"]))
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        for c in self.win.shelf.collections:
            r = Adw.ActionRow(title=esc(c.get("name") or ""), activatable=True)
            r.add_prefix(Gtk.Image(icon_name="view-grid-symbolic"))
            r.add_suffix(Gtk.Label(label=str(len(self.win.shelf.in_collection(c["uid"]))), css_classes=["cr-dim"]))
            r.connect("activated", lambda _r, uid=c["uid"]: self.win.go("collection:" + uid))
            lb.append(r)
        box.append(lb)
        return box


class Series(Page):
    """A series as an album: a compact head with a small cover and the actions beside it, then one table (#, Title, Year,
    Progress) with ⋯ on each row (István 10:47)."""

    def __init__(self, win: "Win", key: str, name: str):
        super().__init__(win, key, name)
        self.name = name

    def fill(self) -> None:
        clear(self.box)
        items = self.win.shelf.series(self.name)
        if not items:
            self.box.append(empty_state("accessories-dictionary-symbolic", "Nothing Here"))
            return
        lead = shelf.lead({"items": items})
        head = Gtk.Box(spacing=20)
        head.append(Cover(self.win, lead, 112, 166))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.END, hexpand=True)
        text.append(Gtk.Label(label="Series", xalign=0, css_classes=["cr-series-kind"]))
        text.append(Gtk.Label(label=self.name, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=["cr-series-name"]))
        _value, progress = shelf.series_progress(items)
        who = ", ".join(list(map(str, lead.get("authors") or []))[:2])
        years = sorted({str(i.get("year")) for i in items if i.get("year")})
        span = f"{years[0]}–{years[-1]}" if len(years) > 1 else (years[0] if years else "")
        text.append(Gtk.Label(label=" · ".join(x for x in (who, span, progress) if x), xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=["cr-dim"]))
        acts = Gtk.Box(spacing=8, margin_top=10)
        nxt = shelf.next_up(items)
        go = Gtk.Button(label="Read Next" if any(shelf.started(i) or shelf.done(i) for i in items) else "Read",
                        css_classes=["pill", "suggested-action"], sensitive=nxt is not None)
        go.connect("clicked", lambda _b: nxt and self.win.open_item(nxt))
        acts.append(go)
        more = Gtk.Button(icon_name="view-more-symbolic", css_classes=["circular", "flat"], tooltip_text="More", valign=Gtk.Align.CENTER)
        more.connect("clicked", lambda b: menu_at(b, self.series_menu(items)))
        acts.append(more)
        text.append(acts)
        head.append(text)
        self.box.append(head)
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        kept = files.kept_all()
        for n, i in enumerate(items, 1):
            row = Gtk.Box(spacing=12, css_classes=["cr-row"])
            num = str(int(shelf.volume_of(i))) if shelf.volume_of(i) and shelf.volume_of(i).is_integer() else (i.get("volume") or str(n))
            row.append(Gtk.Label(label=str(num), css_classes=["cr-num"], xalign=1))
            row.append(Gtk.Label(label=i.get("title") or "", xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            if i["uid"] in kept:
                row.append(Gtk.Image(icon_name="folder-download-symbolic", tooltip_text="Kept Offline", css_classes=["dim-label"]))
            row.append(Gtk.Label(label=str(i.get("year") or ""), css_classes=["cr-dim"], width_chars=5))
            prog = Gtk.Box(spacing=8)
            bar = progress_bar(1.0 if shelf.done(i) else shelf.fraction(i), 110)
            bar.set_opacity(1 if shelf.fraction(i) > 0 or shelf.done(i) else 0)
            prog.append(bar)
            prog.append(Gtk.Label(label=shelf.progress_text(i), css_classes=["cr-dim"], width_chars=8, xalign=0))
            row.append(prog)
            dots = Gtk.Button(icon_name="view-more-symbolic", css_classes=["flat", "circular"], valign=Gtk.Align.CENTER)
            dots.connect("clicked", lambda b, i=i: menu_at(b, self.win.item_menu(i)))
            row.append(dots)
            r = Gtk.ListBoxRow(child=row)
            r.item = i
            self.win.right_click(r, lambda i=i: self.win.item_menu(i))
            lb.append(r)
        lb.connect("row-activated", lambda _l, r: self.win.open_item(r.item))
        self.box.append(lb)

    def series_menu(self, items: list[dict[str, Any]]) -> list[tuple[str, Callable[[], None]]]:
        out = []
        if on("offline"):
            out.append(("Keep All Offline", lambda: self.win.keep_many(items)))
        return out or [("Refresh", self.win.refresh)]


# Readers ---------------------------------------------------------------------------------------------------------------

def common_key(page: Adw.NavigationPage, keyval: int, state: Gdk.ModifierType) -> bool:
    """Keys both readers share (István, 2026-12-27: read from the keyboard): F11 or f for full screen, Escape to leave it or
    go back to the shelf, Ctrl+plus/minus/0 for size."""
    win = page.get_root()
    ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
    if ctrl and keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
        page.bigger(1)
    elif ctrl and keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
        page.bigger(-1)
    elif ctrl and keyval in (Gdk.KEY_0, Gdk.KEY_KP_0):
        page.bigger(0)
    elif ctrl:
        return False
    elif keyval in (Gdk.KEY_F11, Gdk.KEY_f) and isinstance(win, Gtk.Window):
        win.unfullscreen() if win.is_fullscreen() else win.fullscreen()
    elif keyval == Gdk.KEY_Escape and isinstance(win, Gtk.Window):
        if win.is_fullscreen():
            win.unfullscreen()
        else:
            nav = page.get_parent()
            while nav is not None and not isinstance(nav, Adw.NavigationView):
                nav = nav.get_parent()
            if nav is not None:
                nav.pop()
    else:
        return False
    return True


def keys_first(page: Adw.NavigationPage) -> None:
    """The reader hears its keys before the text or picture inside it does, so arrows turn pages wherever focus is."""
    keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
    keys.connect("key-pressed", page.key)
    page.add_controller(keys)
    page.connect("hidden", lambda *_a: (w := page.get_root()) and isinstance(w, Gtk.Window) and w.is_fullscreen() and w.unfullscreen())


class Win(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Library", default_width=1100, default_height=760)
        self.set_size_request(360, 480)
        self.library = library.Library()
        self.shelf = Shelf(self.library)
        self.loaded = False
        self.order_by = "added"
        self.history: list[str] = []
        self.where = "home"
        self.covers: dict[str, Gdk.Texture | None] = {}
        self.waiting_covers: dict[str, list[Callable[[Gdk.Texture | None], None]]] = {}
        self.reread_timer = 0
        self.narrow = False
        self.progress_boxes: list[Gtk.Widget] = []

        self.toasts = Adw.ToastOverlay()
        self.nav = Adw.NavigationView()
        self.toasts.set_child(self.nav)
        self.set_content(self.toasts)

        head = Adw.HeaderBar()
        self.side_button = Gtk.ToggleButton(icon_name="sidebar-show-symbolic", tooltip_text="Sidebar", active=True)
        head.pack_start(self.side_button)
        self.back_button = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Back", visible=False)
        self.back_button.connect("clicked", lambda _b: self.back())
        head.pack_start(self.back_button)
        self.search = Gtk.SearchEntry(placeholder_text="Search Library", width_chars=6, max_width_chars=36)
        self.search.connect("search-changed", lambda *_a: self.searched())
        head.set_title_widget(self.search)
        menu = Gio.Menu()
        view = Gio.Menu()
        view.append("Covers", "win.grid(true)")
        view.append("List", "win.grid(false)")
        menu.append_section(None, view)
        more = Gio.Menu()
        more.append("Refresh", "win.refresh")
        more.append("Preferences", "win.prefs")
        more.append("Keyboard Shortcuts", "win.keys")
        more.append("About Library", "win.about")
        menu.append_section(None, more)
        head.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text="Main Menu", primary=True))
        self.board = board_of(app)
        head.pack_end(BellButton(self.board))  # refreshing, offline and downloads live here (István 2026-12-26)
        toast_failures(self.board, self.toasts)
        for name, fn in (("refresh", self.refresh), ("prefs", self.prefs), ("keys", self.keys), ("about", self.about),
                         ("find", self.find_key), ("back", self.back)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_a, f=fn: f())
            self.add_action(a)
        order = Gio.SimpleAction.new_stateful("order", GLib.VariantType.new("s"), GLib.Variant("s", "added"))
        order.connect("activate", self.ordered)
        self.add_action(order)
        grid = Gio.SimpleAction.new_stateful("grid", GLib.VariantType.new("b"), GLib.Variant("b", config.load().curoread_grid))
        grid.connect("activate", self.gridded)
        self.add_action(grid)
        app.set_accels_for_action("win.find", ["<Control>f"])
        app.set_accels_for_action("win.refresh", ["<Control>r", "F5"])
        app.set_accels_for_action("win.prefs", ["<Control>comma"])
        app.set_accels_for_action("win.back", ["<Alt>Left"])

        self.banner = Adw.Banner(button_label="Take the New List")
        self.banner.connect("button-clicked", lambda *_a: self.accept_held())
        self.places = Gtk.ListBox(css_classes=["navigation-sidebar"], selection_mode=Gtk.SelectionMode.SINGLE)
        self.places.set_header_func(self.place_header)
        self.places.connect("row-activated", lambda _l, r: self.go(r.key))
        self.pages = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self.split = Adw.OverlaySplitView(sidebar=Gtk.ScrolledWindow(child=self.places, hscrollbar_policy=Gtk.PolicyType.NEVER, width_request=220),
                                          content=self.pages, min_sidebar_width=200, max_sidebar_width=260)
        self.side_button.bind_property("active", self.split, "show-sidebar", BOTH)
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        bp.add_setter(self.split, "collapsed", True)
        bp.add_setter(self.side_button, "active", False)
        self.add_breakpoint(bp)
        small = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 480sp"))  # a phone-wide window: the search slims
        small.connect("apply", lambda *_a: self.set_narrow(True))
        small.connect("unapply", lambda *_a: self.set_narrow(False))
        for target, prop, value in ((self.split, "collapsed", True), (self.side_button, "active", False),
                                    (self.search, "width-chars", 1), (self.search, "placeholder-text", "Search")):
            small.add_setter(target, prop, value)
        self.add_breakpoint(small)
        self.body = Gtk.Stack()
        self.body.add_named(Adw.Spinner(), "wait")
        self.body.add_named(self.split, "main")
        tv = Adw.ToolbarView(content=self.body)
        tv.add_top_bar(head)
        tv.add_top_bar(self.banner)
        self.nav.add(Adw.NavigationPage(title="Library", tag="main", child=tv))
        self.body.set_visible_child_name("wait")
        self.refresh()
        GLib.timeout_add_seconds(REFRESH_S, lambda: (self.refresh(quiet=True), True)[1])

    # Loading -----------------------------------------------------------------------------------------------------------

    def refresh(self, quiet: bool = False) -> None:
        run = self.board.start("Refreshing the shelves", key="refresh")

        def done(_s, err) -> None:
            if err is not None and not self.loaded:
                run.fail(str(err)[:120] or "Server not reached")
            else:
                run.finish()
            self.loaded_shelf(err, quiet)

        background(lambda: self.shelf.load(), done)

    def loaded_shelf(self, err: Exception | None, quiet: bool = False) -> None:
        if err is not None:
            if self.loaded:  # what is shown stays
                self.board.note("Offline", "Library shows the list it kept and refreshes once Curodesk answers.", key="offline")
                return
            if isinstance(err, library.NotConnected):
                self.say("network-offline-symbolic", "Not Connected", "Open Curodesk", self.open_curo)
            elif isinstance(err, library.ConnectAgain):
                self.say("dialog-password-symbolic", "Connect This Computer Again", "Open Curodesk", self.open_curo)
            else:
                self.say("network-offline-symbolic", "Server Not Reached", "Try Again", self.refresh)
            return
        self.loaded = True
        if not self.shelf.fresh:  # one card in the bell, not a toast each time (DESIGN.md 30)
            self.board.note("Offline", "Library shows the list it kept and refreshes once Curodesk answers.", key="offline")
        else:
            self.board.drop("offline")
        self.banner.set_title(f"{self.shelf.held} entries are gone from the server" if self.shelf.held else "")
        self.banner.set_revealed(bool(self.shelf.held))
        self.body.set_visible_child_name("main")
        self.fill_places()
        self.show_page(self.where, remember=False)

    def say(self, icon: str, title: str, button: str = "", fn: Callable[[], None] | None = None) -> None:
        old = self.body.get_child_by_name("status")
        if old is not None:
            self.body.remove(old)
        self.body.add_named(status_page(icon, title, "", button, fn), "status")
        self.body.set_visible_child_name("status")

    def open_curo(self) -> None:
        try:
            subprocess.Popen(["curo", "secretary"], start_new_session=True)
        except OSError:
            pass

    def accept_held(self) -> None:
        self.shelf.accept()
        self.banner.set_revealed(False)
        self.fill_places()
        self.show_page(self.where, remember=False)

    def reread_soon(self) -> None:
        """After reading: the shelves again (how far, Reading), from the server when it answers."""
        if self.reread_timer:
            GLib.source_remove(self.reread_timer)
        self.reread_timer = GLib.timeout_add_seconds(PLACE_AFTER_S + 1, lambda: (setattr(self, "reread_timer", 0), self.refresh(quiet=True), False)[2])

    def cover(self, uid: str, then: Callable[[Gdk.Texture | None], None]) -> None:
        """A cover, fetched once (kept on disk by the library) and shared by every tile that shows it."""
        if uid in self.covers:
            then(self.covers[uid])
            return
        waiting = self.waiting_covers.setdefault(uid, [])
        waiting.append(then)
        if len(waiting) > 1:
            return

        def got(data, _err) -> None:
            tex = texture(data)
            self.covers[uid] = tex
            for fn in self.waiting_covers.pop(uid, []):
                fn(tex)

        background(lambda: self.library.cover(uid, 300), got)

    # Places ------------------------------------------------------------------------------------------------------------

    def place_rows(self) -> list[tuple[str, str, str, int, str]]:
        """(key, label, icon, count, section) for the sidebar: Home, Browse, then Reading and the collections."""
        rows = []
        if on("home"):
            rows.append(("home", "Home", "go-home-symbolic", -1, ""))
        rows.append(("browse", "Browse", "view-grid-symbolic", -1, ""))
        icons = {"book": "accessories-dictionary-symbolic", "article": "x-office-document-symbolic", "comic": "image-x-generic-symbolic",
                 "manga": "image-x-generic-symbolic"}
        for kind, label in shelf.PLACES:  # a kind with nothing on the server has no place
            if self.shelf.of_kind(kind):
                rows.append(("kind:" + kind, label, icons[kind], -1, ""))
        if on("reading"):
            rows.append(("reading", "Reading", "accessories-dictionary-symbolic", len(self.shelf.reading()), "Collections"))
        if on("collections"):
            for c in self.shelf.collections:
                rows.append(("collection:" + c["uid"], c.get("name") or "", "view-grid-symbolic", -1, "Collections"))
        return rows

    def fill_places(self) -> None:
        self.places.remove_all()
        for key, label, icon, count, section in self.place_rows():
            box = Gtk.Box(spacing=10, margin_top=2, margin_bottom=2)
            box.append(Gtk.Image(icon_name=icon))
            box.append(Gtk.Label(label=label, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            if count > 0:
                box.append(Gtk.Label(label=str(count), css_classes=["cr-dim"]))
            row = Gtk.ListBoxRow(child=box)
            row.key, row.section = key, section
            self.places.append(row)
            if key == self.where:
                self.places.select_row(row)

    def place_header(self, row: Gtk.ListBoxRow, before: Gtk.ListBoxRow | None) -> None:
        if row.section and (before is None or before.section != row.section):
            head = Gtk.Box(margin_top=14, margin_start=12, margin_end=6)
            head.append(Gtk.Label(label=row.section, xalign=0, hexpand=True, css_classes=["cr-dim"]))
            if on("collections"):
                add = Gtk.Button(icon_name="list-add-symbolic", css_classes=["flat", "circular"], tooltip_text="New Collection")
                add.connect("clicked", lambda _b: self.new_collection())
                head.append(add)
            row.set_header(head)
        else:
            row.set_header(None)

    def set_narrow(self, narrow: bool) -> None:
        self.narrow = narrow
        self.progress_boxes = [b for b in self.progress_boxes if b.get_parent() is not None and b.get_root() is self]
        for b in self.progress_boxes:
            b.set_visible(not narrow)

    def go(self, key: str) -> None:
        if key != self.where:
            self.history.append(self.where)
        self.show_page(key)

    def back(self) -> None:
        if self.nav.get_visible_page().get_tag() == "reader":
            self.nav.pop()
            return
        if self.history:
            self.show_page(self.history.pop(), remember=False)

    def show_page(self, key: str, remember: bool = True) -> None:
        if key == "home" and not on("home"):
            key = "browse"
        if key == "reading" and not on("reading"):
            key = "browse"
        self.where = key
        page = self.make_page(key)
        old = self.pages.get_child_by_name(key)
        if old is not None:
            self.pages.remove(old)
        self.pages.add_named(page, key)
        page.fill()
        self.pages.set_visible_child(page)
        for child in list(self.pages):
            if child is not page:
                self.pages.remove(child)
        self.back_button.set_visible(bool(self.history))
        for r in self.places:
            if getattr(r, "key", "") == key:
                self.places.select_row(r)
                break
        else:
            self.places.unselect_all()
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)

    def make_page(self, key: str) -> Page:
        s = self.shelf
        if key == "home":
            return Home(self, "home", "Home")
        if key == "reading":
            return Grid(self, key, "Reading", s.reading, empty="Nothing Started")
        if key.startswith("collection:"):
            uid = key.split(":", 1)[1]
            c = s.collection(uid) or {}
            return Grid(self, key, c.get("name") or "Collection", lambda: s.in_collection(uid))
        if key.startswith("series:"):
            return Series(self, key, key.split(":", 1)[1])
        if key.startswith("kind:"):
            kind = key.split(":", 1)[1]
            label = dict(shelf.PLACES).get(kind, "Browse")
            return Grid(self, key, label, lambda: s.of_kind(kind), sortable=True, empty=f"No {label}")
        return Grid(self, "browse", "Browse", s.here, sortable=True, empty="Nothing to Read Here Yet")

    def query(self) -> str:
        return self.search.get_text().strip()

    def searched(self) -> None:
        if self.query() and self.where not in ("browse", "reading") and not self.where.startswith("collection:"):
            self.history.append(self.where)
            self.where = "browse"
        self.show_page(self.where, remember=False)

    def ordered(self, action: Gio.SimpleAction, value: GLib.Variant) -> None:
        action.set_state(value)
        self.order_by = value.get_string()
        self.show_page(self.where, remember=False)

    def gridded(self, action: Gio.SimpleAction, value: GLib.Variant) -> None:
        action.set_state(value)
        cfg = config.load()
        cfg.curoread_grid = value.get_boolean()
        config.save(cfg)
        self.show_page(self.where, remember=False)

    # Tiles and rows ----------------------------------------------------------------------------------------------------

    def tiles(self, units: list[dict[str, Any]]) -> Gtk.Widget:
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=1, max_children_per_line=10,
                           column_spacing=20, row_spacing=24, valign=Gtk.Align.START, activate_on_single_click=True)
        flow.connect("child-activated", lambda _f, c: self.open_unit(c.unit))
        self.add_tiles(flow, units)
        return flow

    def add_tiles(self, flow: Gtk.FlowBox, units: list[dict[str, Any]]) -> None:
        kept = files.kept_all()
        for u in units:
            i = shelf.lead(u)
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, width_request=136, halign=Gtk.Align.START)
            art = Gtk.Overlay(halign=Gtk.Align.START)
            art.set_child(Cover(self, i, 136, 200))
            if "series" in u:
                badge = Gtk.Box(spacing=4, css_classes=["cr-count"], halign=Gtk.Align.END, valign=Gtk.Align.START)
                badge.append(Gtk.Image(icon_name="view-dual-symbolic", pixel_size=12))
                badge.append(Gtk.Label(label=str(len(u["items"]))))
                art.add_overlay(badge)
            elif i["uid"] in kept and on("offline"):
                mark = Gtk.Image(icon_name="folder-download-symbolic", css_classes=["cr-count"], halign=Gtk.Align.END, valign=Gtk.Align.START,
                                 tooltip_text="Kept Offline")
                art.add_overlay(mark)
            tile.append(art)
            title = u.get("series") or i.get("title") or "Untitled"
            # WORD_CHAR: one title with no spaces (a file name, a broken encoding) would otherwise set every cover's width,
            # since the grid is homogeneous, and the covers fell to one per row
            tile.append(Gtk.Label(label=title, xalign=0, wrap=True, lines=2, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14, width_request=136,
                                  wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=["cr-tile-title"], margin_top=4))
            if "series" in u:
                sub = shelf.series_progress(u["items"])[1]
                value = shelf.series_progress(u["items"])[0]
            else:
                sub = ", ".join(list(map(str, i.get("authors") or []))[:1])
                value = 1.0 if shelf.done(i) else shelf.fraction(i)
            if sub:
                tile.append(Gtk.Label(label=sub, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14, width_request=136,
                                      css_classes=["cr-dim"]))
            if value > 0:
                tile.append(progress_bar(value, 136))
            child = Gtk.FlowBoxChild(child=tile, tooltip_text=title)
            child.unit = u
            self.right_click(child, lambda u=u: self.unit_menu(u))
            flow.append(child)

    def rows(self, units: list[dict[str, Any]]) -> Gtk.Widget:
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        lb.connect("row-activated", lambda _l, r: self.open_unit(r.unit))
        self.add_rows(lb, units)
        return lb

    def add_rows(self, lb: Gtk.ListBox, units: list[dict[str, Any]]) -> None:
        for u in units:
            i = shelf.lead(u)
            row = Gtk.Box(spacing=12, css_classes=["cr-row"])
            row.append(Cover(self, i, 40, 58))
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
            text.append(Gtk.Label(label=u.get("series") or i.get("title") or "", xalign=0, ellipsize=Pango.EllipsizeMode.END))
            sub = shelf.counted(u["items"]) if "series" in u else shelf.facts(i)
            text.append(Gtk.Label(label=sub, xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["cr-dim"]))
            row.append(text)
            value, label = (shelf.series_progress(u["items"]) if "series" in u else
                            (1.0 if shelf.done(i) else shelf.fraction(i), shelf.progress_text(i)))
            # in a phone-wide window the progress steps aside, or the title shrank to "..." beside it
            prog = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER, visible=not self.narrow)
            if len(self.progress_boxes) > 4000:  # rows of pages long gone
                self.progress_boxes = [b for b in self.progress_boxes if b.get_root() is self]
            self.progress_boxes.append(prog)
            row.append(prog)
            bar = progress_bar(value, 80)  # narrow enough that a row fits a phone-wide window
            bar.set_opacity(1 if value > 0 else 0)
            prog.append(bar)
            prog.append(Gtk.Label(label=(label if "series" not in u else f"{round(value * 100)}%") if value > 0 else "", css_classes=["cr-dim"],
                                  width_chars=5, xalign=0))
            r = Gtk.ListBoxRow(child=row)
            r.unit = u
            self.right_click(r, lambda u=u: self.unit_menu(u))
            lb.append(r)

    def right_click(self, widget: Gtk.Widget, items: Callable[[], list[tuple[str, Callable[[], None]]]]) -> None:
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda _g, _n, x, y: menu_at(widget, items(), x, y))
        widget.add_controller(click)

    def unit_menu(self, u: dict[str, Any]) -> list[tuple[str, Callable[[], None]]]:
        if "series" in u:
            out = [("Open", lambda: self.open_unit(u))]
            if on("offline"):
                out.append(("Keep All Offline", lambda: self.keep_many(u["items"])))
            return out
        return self.item_menu(u["item"])

    def item_menu(self, i: dict[str, Any]) -> list[tuple[str, Callable[[], None]]]:
        out = [("Read", lambda: self.open_item(i))]
        have = files.kept(i["uid"])
        if on("offline"):
            if have:
                out.append(("Remove Download", lambda: self.remove_download(i)))
            else:
                out.append(("Keep Offline", lambda: self.keep_many([i])))
        if have:
            out.append(("Open in Another App", lambda: self.open_outside(have)))
        if on("collections"):
            for c in self.shelf.collections:
                if not c.get("rules") and i["uid"] not in (c.get("entries") or []):
                    out.append((f"Add to {c.get('name')}", lambda c=c: self.add_to_collection(c, i)))
        series = str(i.get("series") or "").strip()
        if series and len(self.shelf.series(series)) > 1 and not self.where.startswith("series:"):
            out.append(("Go to Series", lambda: self.go("series:" + series)))
        return out

    # Opening -----------------------------------------------------------------------------------------------------------

    def open_unit(self, u: dict[str, Any]) -> None:
        if "series" in u:
            self.go("series:" + u["series"])
        else:
            self.open_item(u["item"])

    def open_item(self, i: dict[str, Any]) -> None:
        page = ComicReader(self, i) if shelf.is_comic(i) else BookReader(self, i)
        self.nav.push(page)

    def open_uid(self, uid: str) -> None:
        got = self.shelf.get(uid)
        if got:
            self.open_item(got)

    def open_outside(self, path: Path) -> None:
        Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(self, None, None, None)

    # Offline copies and collections -----------------------------------------------------------------------------------

    def keep_many(self, items: list[dict[str, Any]]) -> None:
        todo = [i for i in items if not files.kept(i["uid"]) and shelf.has_file(i)]
        if not todo:
            self.toast("Already kept")
            return

        run = self.board.start(f"Keeping {len(todo)} offline" if len(todo) != 1 else f"Keeping {todo[0].get('title') or 'it'} offline",
                               total=len(todo), keep=True)

        def work() -> int:
            n = 0
            for i in todo:
                run.step(note=str(i.get("title") or ""))
                files.download(i)
                if not shelf.is_comic(i):  # a book reads from its chapters: those are kept too
                    try:
                        for s in self.library.contents(i["uid"]).get("items") or []:
                            self.library.section(i["uid"], s["section"])
                    except Exception:  # noqa: BLE001  the file is kept; chapters come when read
                        pass
                n += 1
                run.step(done=n)
            return n

        def done(n, err) -> None:
            if err is not None:
                run.fail(str(err)[:120])
            else:
                run.finish(f"{n} kept offline" if n != 1 else "Kept offline")
            self.downloads_changed()

        background(work, done)

    def remove_download(self, i: dict[str, Any]) -> None:
        files.remove(i["uid"])
        self.downloads_changed()
        self.toast("Download removed")

    def downloads_changed(self) -> None:
        if self.nav.get_visible_page().get_tag() == "main":
            self.show_page(self.where, remember=False)

    def add_to_collection(self, c: dict[str, Any], i: dict[str, Any]) -> None:
        def work():
            from ..api import connect

            return connect(timeout=12).t.request("POST", f"/api/v1/media/collections/{c['uid']}/add", {}, body={"uids": [i["uid"]]})

        background(work, lambda _r, err: self.toast("Needs the server" if err else f"Added to {c.get('name')}") or (not err and self.refresh(quiet=True)))

    def new_collection(self) -> None:
        d = Adw.AlertDialog(heading="New Collection")
        entry = Gtk.Entry(activates_default=True)
        d.set_extra_child(entry)
        d.add_response("cancel", "Cancel")
        d.add_response("ok", "Create")
        d.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("ok")
        d.set_close_response("cancel")

        def answered(_d, r) -> None:
            name = entry.get_text().strip()
            if r != "ok" or not name:
                return

            def work():
                from ..api import connect

                return connect(timeout=12).t.request("POST", "/api/v1/media/collections", {}, body={"name": name, "part": "read"})

            background(work, lambda _r, err: self.toast("Needs the server") if err else self.refresh(quiet=True))

        d.connect("response", answered)
        d.present(self)
        entry.grab_focus()

    # Text size, dialogs ------------------------------------------------------------------------------------------------

    def find_key(self) -> None:
        """Ctrl+F: inside a book it finds in the book (István, 2026-12-27), on the shelves it searches the library."""
        page = self.nav.get_visible_page()
        if hasattr(page, "find_in_book"):
            page.find_in_book()
        else:
            self.search.grab_focus()

    def resize_text(self, step: int) -> None:
        cfg = config.load()
        cfg.curoread_size = max(9, min(28, int(cfg.curoread_size or 14) + step))
        config.save(cfg)
        self.get_application().restyle()

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=esc(text), timeout=3))

    def prefs(self) -> None:
        Prefs(self).present(self)

    def keys(self) -> None:
        shortcuts_dialog([("Library", [("Search", "<Control>f"), ("Refresh", "<Control>r"), ("Back", "<Alt>Left")]),
                          ("Reading", [("A screen on, into the next chapter", "space Page_Down Right"),
                                       ("A screen back", "<Shift>space Page_Up Left"), ("A few lines", "Up Down"),
                                       ("Next or previous chapter", "bracketright bracketleft"), ("Start or end of the chapter", "Home End"),
                                       ("Contents", "F9"), ("Full screen", "F11"), ("Leave full screen, or back to the shelf", "Escape"),
                                       ("Text bigger, smaller, as it was", "<Control>plus <Control>minus <Control>0")]),
                          ("Comics", [("Turn as the page reads", "Right Left"), ("Next page, scrolling first in Fit Width", "space"),
                                      ("Fit width or page", "w p"), ("First or last page", "Home End")]),
                          ("General", [("Preferences", "<Control>comma"), ("Quit", "<Control>q")])]).present(self)

    def about(self) -> None:
        from .. import __version__

        Adw.AboutDialog(application_name="Library", application_icon=APP_ID, version=__version__).present(self)


class Prefs(Adw.PreferencesDialog):
    """Titles only: Reading (look, comics), Offline (folder, size, remove all), Parts (every part a switch)."""

    def __init__(self, win: Win):
        super().__init__(title="Preferences")
        self.win = win
        cfg = config.load()
        page = Adw.PreferencesPage(title="General", icon_name="preferences-system-symbolic")
        reading = Adw.PreferencesGroup(title="Reading")
        reading.add(self.combo("Background", [("system", "System"), ("light", "Light"), ("sepia", "Sepia"), ("dark", "Dark")],
                               cfg.curoread_theme, "curoread_theme"))
        reading.add(self.combo("Font", [("system", "System"), ("literata", "Literata")], cfg.curoread_font, "curoread_font", restyle=True))
        size = Adw.SpinRow.new_with_range(9, 28, 1)
        size.set_title("Text Size")
        size.set_value(cfg.curoread_size)
        size.connect("notify::value", lambda r, _p: self.set("curoread_size", int(r.get_value()), restyle=True))
        reading.add(size)
        for key, (title, lo, hi, step, _d, _f) in LAYOUT.items():
            spin = Adw.SpinRow.new_with_range(lo, hi, step)
            spin.set_title(title)
            spin.set_digits(1 if key in ("line", "letters") else 0)
            spin.set_value(layout_value(cfg, key))
            spin.connect("notify::value", lambda r, _p, k=key: self.set("curoread_" + k, round(r.get_value(), 2) if k in ("line", "letters")
                                                                         else int(r.get_value()), restyle=True))
            reading.add(spin)
        justify = Adw.SwitchRow(title="Justify", active=bool(cfg.curoread_justify))
        justify.connect("notify::active", lambda r, _p: self.set("curoread_justify", r.get_active(), restyle=True))
        reading.add(justify)
        reading.add(self.combo("Comics", [("auto", "Manga Right to Left"), ("ltr", "Left to Right"), ("rtl", "Right to Left")],
                               cfg.curoread_direction, "curoread_direction"))
        page.add(reading)
        offline = Adw.PreferencesGroup(title="Offline")
        self.folder_row = Adw.ActionRow(title="Folder", subtitle=esc(str(files.folder())), activatable=True)
        # back to Curo's own folder in one click, as Sound and Notes (István, 2026-12-27: a custom folder never reset)
        self.folder_reset = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Use Curodesk's Own Folder", valign=Gtk.Align.CENTER,
                                       css_classes=["flat"], visible=bool(config.load().curoread_folder))
        self.folder_reset.connect("clicked", lambda _b: self.use_folder(""))
        self.folder_row.add_suffix(self.folder_reset)
        self.folder_row.add_suffix(Gtk.Image(icon_name="folder-open-symbolic"))
        self.folder_row.connect("activated", lambda *_a: self.pick_folder())
        offline.add(self.folder_row)
        kept = files.kept_all()
        used = files.size_of_kept()
        offline.add(Adw.ActionRow(title="Kept", subtitle=f"{len(kept)} · {used / (1024 * 1024):.0f} MB"))
        if kept:
            b = Adw.ButtonRow(title="Remove All Downloads")
            b.add_css_class("destructive-action")
            b.connect("activated", lambda *_a: confirm(self, "Remove All Downloads?", "", "Remove", self.remove_all))
            offline.add(b)
        page.add(offline)
        parts = Adw.PreferencesGroup(title="Parts")
        for key, label in shelf.PARTS.items():
            parts.add(switch(label, cfg.curoread.get(key, True), lambda v, k=key: self.part(k, v)))
        page.add(parts)
        self.add(page)

    def combo(self, title: str, choices: list[tuple[str, str]], current: str, key: str, restyle: bool = False) -> Adw.ComboRow:
        values = [v for v, _ in choices]
        r = Adw.ComboRow(title=title, model=Gtk.StringList.new([lbl for _, lbl in choices]))
        r.set_selected(values.index(current) if current in values else 0)
        r.connect("notify::selected", lambda c, _p: self.set(key, values[c.get_selected()], restyle))
        return r

    def set(self, key: str, value: Any, restyle: bool = False) -> None:
        cfg = config.load()
        setattr(cfg, key, value)
        config.save(cfg)
        if restyle:
            self.win.get_application().restyle()

    def part(self, key: str, value: bool) -> None:
        cfg = config.load()
        cfg.curoread[key] = value
        config.save(cfg)
        self.win.fill_places()
        self.win.show_page(self.win.where, remember=False)

    def pick_folder(self) -> None:
        def done(dialog, res) -> None:
            try:
                f = dialog.select_folder_finish(res)
            except GLib.Error:
                return
            self.use_folder(f.get_path())

        Gtk.FileDialog(title="Offline Folder", initial_folder=Gio.File.new_for_path(str(files.folder()))).select_folder(self.win, None, done)

    def use_folder(self, path: str) -> None:
        files.move_to(path)
        self.folder_row.set_subtitle(esc(str(files.folder())))
        self.folder_reset.set_visible(bool(path))
        self.win.downloads_changed()

    def remove_all(self) -> None:
        for uid in list(files.kept_all()):
            files.remove(uid)
        self.win.downloads_changed()
        self.close()


# The application -------------------------------------------------------------------------------------------------------

class App(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.provider: Gtk.CssProvider | None = None
        a = Gio.SimpleAction.new("quit", None)
        a.connect("activate", lambda *_a: self.quit())
        self.add_action(a)
        self.set_accels_for_action("app.quit", ["<Control>q"])

    def restyle(self) -> None:
        display = Gdk.Display.get_default()
        if display is None:
            return
        if self.provider is not None:
            Gtk.StyleContext.remove_provider_for_display(display, self.provider)
        self.provider = Gtk.CssProvider()
        from .curodemic import CSS as CD_CSS  # the highlight dots

        self.provider.load_from_string(css() + "\n".join(line for line in CD_CSS.splitlines() if "cd-dot" in line))
        Gtk.StyleContext.add_provider_for_display(display, self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        for w in self.get_windows():
            nav = getattr(w, "nav", None)
            page = nav.get_visible_page() if nav is not None else None
            if hasattr(page, "layout") and hasattr(page, "clamp"):
                page.layout()

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        register_fonts()
        self.restyle()
        app_icon(APP_ID)

    def win(self) -> Win:
        return next((w for w in self.get_windows() if isinstance(w, Win)), None) or Win(self)

    def do_command_line(self, line: Gio.ApplicationCommandLine) -> int:
        w = self.win()
        w.present()
        uids = [a for a in line.get_arguments()[1:] if not a.startswith("-")]
        if uids:
            def try_open() -> bool:
                if not w.loaded:
                    return True
                w.open_uid(uids[0])
                return False

            GLib.timeout_add(300, try_open)
        return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not new_enough():
        raise SystemExit(f"Library needs libadwaita 1.7 or newer (this system has {Adw.MAJOR_VERSION}.{Adw.MINOR_VERSION}).")
    return App().run([sys.argv[0], *argv])


if __name__ == "__main__":
    raise SystemExit(main())


# Kept in curoread_readers.py (files stay under about 2,000 lines); imported here last, as they use what is above.
from .curoread_readers import BookReader, ComicReader  # noqa: E402,F401
