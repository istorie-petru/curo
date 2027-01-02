"""Curodemic, the window (GTK 4, libadwaita 1.7+, GtkSourceView 5), inspired by Foliate and Apostrophe (István 2026-12-25).

A sidebar you open and close holds every place (Quick Notes, Journal, your folders, Unfiled, Books, Articles, Highlights, Tags).
What you open becomes a tab: a note (in the desktop's document font, the title as the first line, one quiet line of details under it that opens a
Details popover, the Markdown faint while writing; Ctrl+E reads it with citations as endnotes in the chosen style), or a book or
article (a chapter at a time on the system's light or dark, sepia in the Aa menu, highlights in a side panel). The Library tab
stays first: notes as a list, books and articles as covers with progress. A tab can be split: a note in one half and a book in the
other, so a passage goes to the note with To Note as a quote with its citation `[@handle, page]`, or a highlight is dragged across.

Files inside the notes folder open here; any other .md, .txt, .tex or .bib opens in Curodemic Text (curodemic_text.py).
Every part can be switched off in Preferences (config.CURODEMIC_PARTS). Nothing here explains itself in the interface.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Graphene, Gtk, Pango, PangoCairo  # noqa: E402

try:
    gi.require_version("GtkSource", "5")
    from gi.repository import GtkSource  # noqa: E402
except (ValueError, ImportError):  # the editor still works as a plain text view
    GtkSource = None

from .. import config  # noqa: E402
from ..curodemic import bookmaker, library, pdf  # noqa: E402
from ..curodemic import markdown as md  # noqa: E402
from ..curodemic.store import JOURNAL, QUICK, UNFILED, Note, Store, TooMany  # noqa: E402
from .bell import BellButton, board_of, toast_failures  # noqa: E402
from .widgets import background, esc, new_enough  # noqa: E402

APP_ID = "org.curo.Notes"
SAVE_AFTER_MS = 700
CHECK_DISK_S = 3
OFFLINE_NOTICE_S = 600
READING_NOTE = "Reading note: {}"
FONTS = Path(__file__).resolve().parent.parent / "curodemic" / "fonts"
SERIF = "Literata, 'Noto Serif', 'DejaVu Serif', serif"
BOTH = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE
COVER_COLOURS = ["#8a5a2b", "#2a6f8a", "#6b4c9a", "#3f8a4e", "#a33a3a", "#b07a22", "#4a5a6a"]

CSS = """
.cd-write, .cd-write text { font-family: %(doc)s; font-size: %(size)spt; background: none; }
.cd-title { font-family: %(doc)s; font-size: 22pt; font-weight: 700; }
.cd-meta { font-size: 0.9em; padding: 2px 6px; min-height: 0; font-weight: normal; opacity: 0.6; }
.cd-meta:hover { opacity: 1; }
.cd-stats { font-size: 0.85em; color: alpha(currentColor, 0.6); padding: 3px 10px; border-radius: 999px;
            background-color: alpha(@window_bg_color, 0.92); box-shadow: 0 0 0 1px alpha(currentColor, 0.1); }
.cd-pane-bar { padding: 2px 6px 2px 14px; border-bottom: 1px solid alpha(currentColor, 0.1); min-height: 34px; }
.cd-reader-bar { padding: 2px 6px; min-height: 36px; }
.cd-reader, .cd-reader text { font-family: %(reader)s; font-size: %(size)spt; }
.cd-theme-light, .cd-theme-light text { background-color: #fdfdfc; color: #2b2b30; }
.cd-theme-sepia, .cd-theme-sepia text { background-color: #f6efdf; color: #3b3326; }
.cd-theme-dark, .cd-theme-dark text { background-color: #1f1f22; color: #dddad4; }
.cd-mark { border-left: 3px solid #f6d32d; padding-left: 10px; }
.cd-mark.blue { border-color: #3584e4; } .cd-mark.orange { border-color: #e66100; } .cd-mark.purple { border-color: #9141ac; }
.cd-mark-quote { font-family: %(reader)s; }
.cd-panel-head { font-size: 0.85em; font-weight: 700; color: alpha(currentColor, 0.6); margin-top: 12px; }
.cd-panel-item { font-weight: normal; padding: 4px 8px; min-height: 0; }
.cd-cover { border-radius: 6px; box-shadow: 0 2px 8px alpha(black, 0.25); }
.cd-cover-plain { border-radius: 6px; color: white; font-family: %(serif)s; font-weight: 600; padding: 12px;
                  box-shadow: 0 2px 8px alpha(black, 0.25); }
%(covers)s
.cd-book-title { font-weight: 600; font-size: 0.92em; }
.cd-dim { color: alpha(currentColor, 0.6); font-size: 0.88em; }
.cd-count { color: alpha(currentColor, 0.55); font-feature-settings: "tnum"; }
.cd-date { color: alpha(currentColor, 0.55); font-size: 0.9em; font-feature-settings: "tnum"; }
.cd-chip { padding: 1px 10px; min-height: 24px; border-radius: 999px; font-size: 0.9em; font-weight: normal;
           box-shadow: inset 0 0 0 1px alpha(currentColor, 0.2); background: none; }
.cd-popup { padding: 4px; }
.cd-dot { min-width: 20px; min-height: 20px; padding: 0; border-radius: 999px; }
.cd-dot.yellow { background: #f6d32d; } .cd-dot.blue { background: #3584e4; } .cd-dot.orange { background: #e66100; }
.cd-dot.purple { background: #9141ac; }
.cd-sub { padding: 4px 14px; font-weight: 600; }
.cd-crumb { padding: 2px 8px; min-height: 24px; font-weight: 600; }
.cd-crumb-here { opacity: 1; }
.cd-side-head { font-size: 0.8em; font-weight: 700; color: alpha(currentColor, 0.55); margin: 12px 12px 2px 12px; }
.cd-tag-row { margin-left: 22px; }
.cd-expander { min-width: 16px; min-height: 16px; padding: 0; margin: 0; background: none; box-shadow: none; opacity: 0.6; }
.cd-space-mark { min-width: 10px; min-height: 10px; border-radius: 999px; margin: 3px; }
tabbar.cd-head-tabs, tabbar.cd-head-tabs > revealer > box { background: none; box-shadow: none; border: none; padding: 0; }
tabbar.cd-head-tabs tab { min-height: 28px; font-size: 0.92em; }
.cd-head { min-height: 46px; padding: 0 6px; }
.cd-head > box.toolbar { padding-top: 0; padding-bottom: 0; min-height: 46px; }
.cd-head > box > windowcontrols { margin: 0 3px; }
"""

HL = {"yellow": "rgba(246,211,45,0.45)", "blue": "rgba(53,132,228,0.30)", "orange": "rgba(230,97,0,0.30)", "purple": "rgba(145,65,172,0.28)"}
PLACE_ICONS = {"quick": "document-edit-symbolic", "journal": "x-office-calendar-symbolic", "folder": "folder-symbolic",
               "unfiled": "folder-documents-symbolic", "books": "accessories-dictionary-symbolic",
               "articles": "text-x-generic-symbolic", "highlights": "starred-symbolic", "tags": "bookmark-new-symbolic",
               "tag": "bookmark-new-symbolic", "search": "system-search-symbolic"}


# Off unless switched on: since Curo 6 the shelves of books and articles are the Library app's; Notes opens a book beside a note
# from the Open… chooser (Win.choices), from the lists either app keeps.
OFF_BY_DEFAULT = {"books", "articles"}


def on(part: str) -> bool:
    return config.load().curodemic.get(part, part not in OFF_BY_DEFAULT)


def register_fonts() -> None:
    """Literata, which Curodemic ships (OFL), for the reader when picked in its Aa menu, whether or not the system has it."""
    fm = PangoCairo.FontMap.get_default()
    if not hasattr(fm, "add_font_file"):
        return
    for f in sorted(FONTS.glob("*.ttf")):
        try:
            fm.add_font_file(str(f))
        except GLib.Error:
            pass


def system_font() -> str:
    """The desktop's document font family (GNOME's document-font-name), the font the rest of the desktop's text uses."""
    try:
        src = Gio.SettingsSchemaSource.get_default()
        if src is not None and src.lookup("org.gnome.desktop.interface", True) is not None:
            name = Gio.Settings(schema_id="org.gnome.desktop.interface").get_string("document-font-name")
            family = Pango.FontDescription.from_string(name).get_family() if name else ""
            if family:
                return f"'{family}', sans-serif"
    except Exception:  # noqa: BLE001
        pass
    return "sans-serif"


def css() -> str:
    covers = "\n".join(f".cd-c{i} {{ background: linear-gradient({c}, shade({c}, 0.62)); }}" for i, c in enumerate(COVER_COLOURS))
    cfg = config.load()
    doc = system_font()
    return CSS % {"serif": SERIF, "doc": doc, "reader": SERIF if cfg.curodemic_reader_font == "literata" else doc,
                  "size": max(9, min(24, int(cfg.curodemic_size or 13))), "covers": covers}


def wants_curo(cfg: config.Config | None = None) -> bool:
    """Notes are to come from Curo's volumes (kept on this computer, synced both ways) rather than a folder here."""
    cfg = cfg or config.load()
    return cfg.curodemic_source == "curo" and cfg.paired


def from_curo(cfg: config.Config | None = None) -> bool:
    """...and they do: the server has answered with its notes once. Until then (an older server, the first start offline)
    the folder here shows, so no note seems gone."""
    if not wants_curo(cfg):
        return False
    from ..curodemic import remote

    return bool(remote.load_index().get("at"))


def notes_root() -> Path | None:
    """The folder Notes works in: Curo's volumes kept here (the default once paired), else the one picked in Preferences,
    else the synced Notes folder when it syncs here, else Curonote's."""
    cfg = config.load()
    if from_curo(cfg):
        from ..curodemic import remote

        return remote.root()
    if cfg.curodemic_folder:
        return Path(cfg.curodemic_folder)
    try:
        from ..files import folders

        if folders.has_place("notes") or cfg.folders.get("notes") == "keep":
            return folders.local_path("notes")
    except Exception:  # noqa: BLE001
        pass
    if cfg.curonote_folder:  # the folder picked in Curonote, before it became part of Notes (Curo 6)
        return Path(cfg.curonote_folder).expanduser()
    return None


def inside_notes(path: Path) -> bool:
    root = notes_root()
    try:
        return bool(root) and Path(path).resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def when(ts: float) -> str:
    from datetime import date, datetime

    d = datetime.fromtimestamp(ts).date()
    today = date.today()
    if d == today:
        return "Today"
    if (today - d).days == 1:
        return "Yesterday"
    return d.strftime("%-d %b") if d.year == today.year else d.strftime("%-d %b %Y")


def popover_list(items: list[tuple[str, Callable[[], None]]]) -> Gtk.Popover:
    pop = Gtk.Popover(has_arrow=False)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    for label, fn in items:
        b = Gtk.Button(label=label, css_classes=["flat"], halign=Gtk.Align.FILL)
        b.get_child().set_xalign(0)
        b.connect("clicked", lambda _b, f=fn: (pop.popdown(), f()))
        box.append(b)
    pop.set_child(Gtk.ScrolledWindow(child=box, propagate_natural_height=True, max_content_height=420,
                                     hscrollbar_policy=Gtk.PolicyType.NEVER))
    return pop


def ask_text(parent: Gtk.Widget, heading: str, action: str, then: Callable[[str], None], value: str = "", hint: str = "") -> None:
    d = Adw.AlertDialog(heading=heading)
    entry = Gtk.Entry(text=value, placeholder_text=hint, activates_default=True)
    d.set_extra_child(entry)
    d.add_response("cancel", "Cancel")
    d.add_response("ok", action)
    d.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
    d.set_default_response("ok")
    d.set_close_response("cancel")
    d.connect("response", lambda _d, r: r == "ok" and entry.get_text().strip() and then(entry.get_text().strip()))
    d.present(parent)
    entry.grab_focus()


def ask_many(parent: Gtk.Widget, err: TooMany, action: str, then: Callable[[], None]) -> None:
    """The urgency numbers met by one of Curodemic's own bulk changes: asked once."""
    d = Adw.AlertDialog(heading=f"{action} {err.count}?", body=f"{err.count} {err.what}.")
    d.add_response("cancel", "Cancel")
    d.add_response("go", action)
    d.set_response_appearance("go", Adw.ResponseAppearance.SUGGESTED)
    d.set_close_response("cancel")
    d.connect("response", lambda _d, r: r == "go" and then())
    d.present(parent)


def accent_colour() -> str:
    try:
        return Adw.StyleManager.get_default().get_accent_color_rgba().to_string()
    except (AttributeError, TypeError):
        return "#3584e4"


def text_tags(buffer: Gtk.TextBuffer) -> None:
    accent = accent_colour()
    for n, scale in ((1, 1.6), (2, 1.35), (3, 1.2), (4, 1.1), (5, 1.05), (6, 1.0)):
        buffer.create_tag(f"h{n}", scale=scale, weight=Pango.Weight.BOLD, pixels_above_lines=12 if n <= 2 else 8)
    buffer.create_tag("bold", weight=Pango.Weight.BOLD)
    buffer.create_tag("italic", style=Pango.Style.ITALIC)
    buffer.create_tag("strike", strikethrough=True)
    buffer.create_tag("code", family="monospace", scale=0.9)
    buffer.create_tag("quote", style=Pango.Style.ITALIC, left_margin=22, foreground="#888a85")
    buffer.create_tag("link", foreground=accent, underline=Pango.Underline.SINGLE)
    buffer.create_tag("cite", foreground="#9141ac")
    buffer.create_tag("sup", rise=6 * Pango.SCALE, scale=0.72, foreground=accent)
    buffer.create_tag("mark", foreground="#a9a9b0")
    buffer.create_tag("notes-head", weight=Pango.Weight.BOLD, scale=1.1, pixels_above_lines=24)
    buffer.create_tag("endnote", scale=0.9, pixels_below_lines=4)


def shortcut(widget: Gtk.Widget, pairs: list[tuple[str, Callable[[], Any]]], scope: Gtk.ShortcutScope = Gtk.ShortcutScope.LOCAL) -> None:
    keys = Gtk.ShortcutController(scope=scope)
    for trigger, fn in pairs:
        keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string(trigger),
                                       action=Gtk.CallbackAction.new(lambda *_a, f=fn: (f(), True)[1])))
    widget.add_controller(keys)


# The editor ----------------------------------------------------------------------------------------------------------

STYLES = [
    (re.compile(r"^(#{1,6}[ \t]+)(.+)$", re.M), "heading"),
    (re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1"), "bold"),
    (re.compile(r"(?<![*\w])(\*|_)(?=[^\s*_])(.+?)(?<=[^\s*_])\1(?![*\w])"), "italic"),
    (re.compile(r"(`)([^`\n]+)(`)"), "code"),
    (re.compile(r"(~~)(.+?)(~~)"), "strike"),
    (re.compile(r"^(>[ \t]?)(.*)$", re.M), "quote"),
    (re.compile(r"(?<!!)\[\[([^\[\]\n]+)\]\]"), "wikilink"),
    (re.compile(r"(?<![!\[])\[([^\[\]\n]+)\]\(([^)\n]+)\)"), "mdlink"),
    (md.CITE, "cite"),
    (re.compile(r"^```.*?^```[ \t]*$", re.M | re.S), "fence"),
]


def _page_of(base: type) -> type:
    """A text view that scrolls itself and sets its own margins: a column of at most 720 px in the middle, and the note's
    title above the text, scrolling with it. Growing to the note's whole height instead made GTK measure all of a long note
    on each key, and a split tab twice (István, 2026-12-27: Notes unusable in split view)."""

    class Page(base):
        __gtype_name__ = "CurodemicPage" + base.__name__

        def __init__(self, **kw):
            super().__init__(**kw)
            self.header: Gtk.Widget | None = None

        def do_measure(self, orientation: Gtk.Orientation, for_size: int) -> tuple[int, int, int, int]:
            got = base.do_measure(self, orientation, for_size)
            if orientation != Gtk.Orientation.HORIZONTAL:
                return got
            # the wide margins follow the width, and a long title or details line ellipsizes: neither holds the window wide
            extra = self.get_left_margin() + self.get_right_margin() - 56
            return min(max(0, got[0] - extra), 240), max(0, got[1] - extra), got[2], got[3]

        def do_size_allocate(self, width: int, height: int, baseline: int) -> None:
            side = max(28, (width - 720) // 2)
            if self.get_left_margin() != side:
                self.set_left_margin(side)
                self.set_right_margin(side)
                quote = self.get_buffer().get_tag_table().lookup("quote")
                if quote is not None:  # a tag's margin counts from the edge, not from the view's margin
                    quote.set_property("left-margin", side + 22)
            if self.header is not None:
                inner = max(1, width - 2 * side)  # no size request: a child's width would hold the view (and the window) wide
                top = 28 + self.header.measure(Gtk.Orientation.VERTICAL, inner)[1]
                if self.get_top_margin() != top:
                    self.set_top_margin(top)
                self.move_overlay(self.header, side, 28 - top)
            base.do_size_allocate(self, width, height, baseline)

    return Page


_PAGES: dict[type, type] = {}


def page_class(base: type) -> type:
    if base not in _PAGES:  # a GType is registered once
        _PAGES[base] = _page_of(base)
    return _PAGES[base]



def button_held(widget: Gtk.Widget) -> bool:
    """Whether the mouse button is still down (a selection still being dragged)."""
    seat = widget.get_display().get_default_seat()
    pointer = seat.get_pointer() if seat else None
    return bool(pointer and pointer.get_modifier_state() & Gdk.ModifierType.BUTTON1_MASK)

class Editor(Gtk.Box):
    """A note's text: GtkSourceView (undo, search) in the desktop's document font, with its Markdown marks faint as you type. Ctrl-click opens a
    [[link]] or an address."""

    def __init__(self, on_change: Callable[[], None], on_link: Callable[[str], None], page: bool = False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        self.on_change, self.on_link = on_change, on_link
        self.loading = False
        self.styling = 0
        self.page = page
        if GtkSource is not None:
            self.buffer = GtkSource.Buffer(highlight_matching_brackets=False)
            kind = page_class(GtkSource.View) if page else GtkSource.View
            self.view = kind(buffer=self.buffer, show_line_numbers=False, auto_indent=True, indent_on_tab=True)
            self.scheme()
            Adw.StyleManager.get_default().connect("notify::dark", lambda *_: self.scheme())
        else:
            self.buffer = Gtk.TextBuffer()
            self.view = (page_class(Gtk.TextView) if page else Gtk.TextView)(buffer=self.buffer)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.view.set_pixels_below_lines(6)
        self.view.set_pixels_inside_wrap(3)
        self.view.add_css_class("cd-write")
        self.view.set_vexpand(True)
        text_tags(self.buffer)
        self.buffer.connect("changed", self.changed)
        self.touched: list[int] = []  # where typing happened since the last styling: only those paragraphs are styled again
        self.buffer.connect("insert-text", lambda _b, it, s, _n: self.touched.extend((it.get_offset(), it.get_offset() + len(s))))
        self.buffer.connect("delete-range", lambda _b, a, _z: self.touched.append(a.get_offset()))
        self.outer: Gtk.ScrolledWindow | None = None  # the page's scroller when the view grows instead of scrolling itself
        click = Gtk.GestureClick(button=1)
        click.connect("released", self.clicked)
        self.view.add_controller(click)
        if page:
            self.view.set_bottom_margin(40)
            self.append(Gtk.ScrolledWindow(child=self.view, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))
        else:
            self.append(self.view)

    def set_header(self, header: Gtk.Widget) -> None:
        """Widgets above the text that scroll with it (a page's title)."""
        self.view.add_overlay(header, 0, 0)
        self.view.header = header

    def scheme(self) -> None:
        if GtkSource is None:
            return
        dark = Adw.StyleManager.get_default().get_dark()
        found = GtkSource.StyleSchemeManager.get_default().get_scheme("Adwaita-dark" if dark else "Adwaita")
        if found:
            self.buffer.set_style_scheme(found)

    def set_text(self, text: str) -> None:
        self.loading = True
        if GtkSource is not None:
            self.buffer.begin_irreversible_action()
            self.buffer.set_text(text)
            self.buffer.end_irreversible_action()
        else:
            self.buffer.set_text(text)
        self.buffer.place_cursor(self.buffer.get_start_iter())
        self.loading = False
        self.touched = []
        self.restyle()

    def text(self) -> str:
        return self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), True)

    def changed(self, _b) -> None:
        if self.loading:
            return
        if not self.styling:
            self.styling = GLib.timeout_add(120, self._styled)
        self.on_change()

    def _styled(self) -> bool:
        self.styling = 0
        touched, self.touched = self.touched, []
        text = self.text()
        if not touched or len(text) > 400_000:
            self.restyle(text)
            return False
        a = max(0, min(touched) - 1)
        z = min(len(text), max(touched) + 1)
        a = text.rfind("\n\n", 0, a) + 1  # whole paragraphs, so a ** or a heading keeps its whole span
        nxt = text.find("\n\n", z)
        z = len(text) if nxt < 0 else nxt + 1
        if z - a > 20_000 or text.count("```", 0, a) % 2 or "```" in text[a:z]:
            self.restyle(text)  # a code fence opened or closed: it changes what follows, so all of it
        else:
            self.restyle(text, a, z)
        return False

    def _tag(self, name: str, a: int, z: int) -> None:
        if z > a:
            self.buffer.apply_tag_by_name(name, self.buffer.get_iter_at_offset(a), self.buffer.get_iter_at_offset(z))

    def restyle(self, text: str | None = None, lo: int = 0, hi: int | None = None) -> None:
        """Markdown styling, of all the text or of [lo, hi) only: taking every tag off a long note and putting it back made GTK
        measure the whole note again on each pause in typing (István, 2026-12-27: Notes very slow)."""
        b = self.buffer
        text = self.text() if text is None else text
        hi = len(text) if hi is None else hi
        start, end = b.get_iter_at_offset(lo), b.get_iter_at_offset(hi)
        for name in ("h1", "h2", "h3", "h4", "h5", "h6", "bold", "italic", "strike", "code", "quote", "link", "cite", "mark"):
            b.remove_tag_by_name(name, start, end)
        if len(text) > 400_000:  # a huge file stays plain: styling it would make typing slow
            return
        part = text[lo:hi]
        for rx, kind in STYLES:
            for m in rx.finditer(part):
                a, z = m.span()
                a, z = a + lo, z + lo
                if kind == "heading":
                    self._tag(f"h{min(len(m.group(1).strip()), 6)}", a, z)
                    self._tag("mark", a, a + len(m.group(1)))
                elif kind in ("bold", "italic", "strike"):
                    w = len(m.group(1))
                    self._tag(kind, a + w, z - w)
                    self._tag("mark", a, a + w)
                    self._tag("mark", z - w, z)
                elif kind == "code":
                    self._tag("code", a + 1, z - 1)
                    self._tag("mark", a, a + 1)
                    self._tag("mark", z - 1, z)
                elif kind == "quote":
                    self._tag("quote", a, z)
                    self._tag("mark", a, a + len(m.group(1)))
                elif kind == "wikilink":
                    self._tag("link", a + 2, z - 2)
                    self._tag("mark", a, a + 2)
                    self._tag("mark", z - 2, z)
                elif kind == "mdlink":
                    self._tag("link", a + 1, a + 1 + len(m.group(1)))
                    self._tag("mark", a, a + 1)
                    self._tag("mark", a + 1 + len(m.group(1)), z)
                elif kind == "cite":
                    self._tag("cite", a, z)
                elif kind == "fence":
                    self._tag("code", a, z)

    def clicked(self, gesture: Gtk.GestureClick, _n: int, x: float, y: float) -> None:
        if not gesture.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK or self.buffer.get_has_selection():
            return
        bx, by = self.view.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(x), int(y))
        ok, it = self.view.get_iter_at_location(bx, by)
        if not ok:
            return
        offset, text = it.get_offset(), self.text()
        for m in md.LINK.finditer(text):
            if m.start() <= offset <= m.end():
                self.on_link(m.group(1).strip())
                return
        for m in re.finditer(r"(?<![!\[])\[([^\[\]\n]+)\]\(([^)\n]+)\)", text):
            if m.start() <= offset <= m.end() and re.match(r"^[a-z]+://", m.group(2)):
                Gtk.UriLauncher(uri=m.group(2)).launch(self.get_root(), None, None, None)
                return

    def insert_block(self, text: str) -> None:
        """A passage put in after the cursor's line as its own paragraph (what To Note does)."""
        b = self.buffer
        it = b.get_iter_at_mark(b.get_insert())
        if not it.ends_line():
            it.forward_to_line_end()
        before = b.get_text(b.get_start_iter(), it, True)
        lead = "" if not before.strip() else ("\n" if before.endswith("\n") else "\n\n")
        b.place_cursor(it)
        b.insert_at_cursor(lead + text + "\n")
        self.view.scroll_mark_onscreen(b.get_insert())

    def scroll_to(self, offset: int) -> None:
        """To a place, also far down a long note: scroll_to_iter gives up on lines GTK hasn't measured yet (the outline did
        nothing, István 2026-12-27), a mark waits for them."""
        it = self.buffer.get_iter_at_offset(offset)
        self.buffer.place_cursor(it)
        self.view.grab_focus()
        if self.outer is not None:  # the view is as tall as the note; the page around it scrolls
            def go() -> bool:
                rect = self.view.get_iter_location(self.buffer.get_iter_at_offset(offset))
                ok, p = self.view.compute_point(self.outer.get_child(), Graphene.Point().init(0, rect.y))
                if ok:
                    adj = self.outer.get_vadjustment()
                    adj.set_value(min(max(0, p.y - 60), adj.get_upper() - adj.get_page_size()))
                return False
            go()
            GLib.idle_add(go)
            return
        mark = self.buffer.get_mark("cd-goto") or self.buffer.create_mark("cd-goto", it, True)
        self.buffer.move_mark(mark, it)
        self.view.scroll_to_mark(mark, 0, True, 0, 0.1)
        for wait in (60, 250):  # again once GTK has measured the lines on the way: the first guess lands short on a long note
            GLib.timeout_add(wait, lambda: (self.view.scroll_to_mark(mark, 0, True, 0, 0.1), False)[1])


# Views: what a tab (or one half of it) shows -------------------------------------------------------------------------

class View(Gtk.Box):
    """Shared by the note, the book, the chooser and the library: a key (so one item opens once), a title for the tab, and the
    small bar shown above it when its tab is split."""

    kind = ""

    def __init__(self, win: "Win"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True)
        self.win = win
        self.bar = Gtk.Box(spacing=2, css_classes=["cd-pane-bar"], visible=False)
        self.bar_title = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["heading"])
        self.bar.append(self.bar_title)
        for icon, tip, fn in (("object-flip-horizontal-symbolic", "Swap Sides", lambda: self.workspace().swap()),
                              ("view-more-horizontal-symbolic", "Put Something Else Here", lambda: self.workspace().change(self)),
                              ("window-close-symbolic", "Close This Half", lambda: self.workspace().close_half(self))):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, css_classes=["flat", "circular"])
            b.connect("clicked", lambda _b, f=fn: f())
            self.bar.append(b)
        self.append(self.bar)
        focus = Gtk.EventControllerFocus()
        focus.connect("enter", lambda *_: self.workspace() and self.workspace().focused(self))
        self.add_controller(focus)

    @property
    def key(self) -> str:
        return ""

    @property
    def title(self) -> str:
        return ""

    @property
    def subtitle(self) -> str:
        return ""

    def workspace(self) -> "Workspace | None":
        w = self.get_parent()
        while w is not None and not isinstance(w, Workspace):
            w = w.get_parent()
        return w

    def retitle(self) -> None:
        self.bar_title.set_label(self.title)
        ws = self.workspace()
        if ws is not None:
            ws.retitle()

    def toggle_panel(self) -> None:
        pass

    def leaving(self) -> None:
        pass


# the header menu: a short list, and what else may join it, picked in Preferences > Menu (István, 2026-12-27: "too many")
MENU_EXTRAS = {"overview": ("All Tabs", "win.overview", "view"), "cite": ("Insert Citation…", "win.cite", "note"),
               "files": ("Show in Files", "win.files", "note"), "refresh": ("Refresh", "win.refresh", "general"),
               "text": ("Text Window", "app.text", "general")}


def main_menu() -> Gio.Menu:
    extra = config.load().curodemic
    sections = {"view": [("Side by Side", "win.split-toggle"), ("Outline or Highlights", "win.panel")],
                "note": [("Read Without Marks", "win.read"), ("Export PDF", "win.export-pdf"), ("Move to Bin", "win.remove")],
                "general": [("Preferences", "win.prefs"), ("Keyboard Shortcuts", "win.keys"), ("About Notes", "win.about")]}
    for key, (label, action, where) in MENU_EXTRAS.items():
        if extra.get("menu:" + key):
            sections[where].insert(len(sections[where]) - (3 if where == "general" else 1) if where != "view" else 2, (label, action))
    menu = Gio.Menu()
    for items in sections.values():
        sec = Gio.Menu()
        for label, action in items:
            sec.append(label, action)
        menu.append_section(None, sec)
    return menu


class TagPicker:
    """Tags as Secretary picks them: a button showing the chosen ones with their icons, a drop-down with a search box, each
    tag with its mark, its space and a tick; a click adds or removes it and the list stays open; Enter picks the first match
    or makes the typed tag (István, 2026-12-27)."""

    def __init__(self, win: "Win", chosen: list[str], on_change: Callable[[list[str]], None]):
        self.win, self.chosen, self.on_change = win, list(chosen), on_change
        self.button = Gtk.MenuButton(css_classes=["flat"], always_show_arrow=True)
        self.pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        self.search = Gtk.SearchEntry(placeholder_text="Search or add a tag")
        self.search.connect("search-changed", lambda *_: self.fill())
        self.search.connect("activate", lambda *_: self.pick_first())
        box.append(self.search)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        self.list.connect("row-activated", lambda _l, r: self.toggle(r.tag))
        box.append(Gtk.ScrolledWindow(child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                      max_content_height=340, width_request=280))
        self.pop.set_child(box)
        self.pop.connect("show", lambda *_: (self.search.set_text(""), self.fill(), self.search.grab_focus()))
        self.pop.connect("closed", lambda *_: self.on_change(self.chosen) if self.dirty else None)
        self.button.set_popover(self.pop)
        self.dirty = False
        self.show()

    def show(self) -> None:
        """The chosen tags on the button, each with its mark; "None" when there are none."""
        line = Gtk.Box(spacing=6)
        looks = self.win.tag_looks()
        for name in self.chosen[:4]:
            line.append(self.win.mark(looks.get(name.lower(), {"name": name}), "", False))
            line.append(Gtk.Label(label=name))  # whole: the page lays its header out at its least width
        if len(self.chosen) > 4:
            line.append(Gtk.Label(label=f"+{len(self.chosen) - 4}", css_classes=["cd-dim"]))
        if not self.chosen:
            line.append(Gtk.Label(label="None", css_classes=["cd-dim"]))
        self.button.set_child(line)

    def matches(self) -> list[dict[str, Any]]:
        q = self.search.get_text().strip().lstrip("#").lower()
        return [x for x in self.win.known_tags() if not q or q in str(x["name"]).lower() or q in str(x.get("space") or "").lower()]

    def fill(self) -> None:
        while (r := self.list.get_first_child()) is not None:
            self.list.remove(r)
        typed = self.search.get_text().strip().lstrip("#")
        found = self.matches()
        if typed and not any(str(x["name"]).lower() == typed.lower() for x in found):
            r = Gtk.ListBoxRow()
            line = Gtk.Box(spacing=8, margin_start=6, margin_end=6, margin_top=4, margin_bottom=4)
            line.append(Gtk.Image(icon_name="list-add-symbolic"))
            line.append(Gtk.Label(label=f"Add “{typed}”", xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            r.set_child(line)
            r.tag = typed
            self.list.append(r)
        for x in found:
            name = str(x["name"])
            r = Gtk.ListBoxRow()
            line = Gtk.Box(spacing=8, margin_start=6, margin_end=6, margin_top=4, margin_bottom=4)
            holder = Gtk.CenterBox(width_request=16)
            holder.set_center_widget(self.win.mark(x, "", False))
            line.append(holder)
            line.append(Gtk.Label(label=name, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            if x.get("space"):
                line.append(Gtk.Label(label=str(x["space"]), css_classes=["cd-dim"]))
            chosen = any(c.lower() == name.lower() for c in self.chosen)
            line.append(Gtk.Image(icon_name="object-select-symbolic", opacity=1 if chosen else 0))
            r.set_child(line)
            r.tag = name
            self.list.append(r)

    def pick_first(self) -> None:
        r = self.list.get_row_at_index(0)
        if r is not None:
            self.toggle(r.tag)
            self.search.set_text("")

    def toggle(self, name: str) -> None:
        had = [c for c in self.chosen if c.lower() == name.lower()]
        self.chosen = [c for c in self.chosen if c.lower() != name.lower()] if had else self.chosen + [name]
        self.dirty = True
        self.show()
        self.fill()


class Workspace(Gtk.Box):
    """A tab's content: one view, or two side by side with a handle between them (one above the other when narrow)."""

    def __init__(self, win: "Win", view: View):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win = win
        self.paned = Gtk.Paned(orientation=win.orientation, wide_handle=True, shrink_start_child=False, shrink_end_child=False,
                               resize_start_child=True, resize_end_child=True, vexpand=True)
        self.append(self.paned)
        self.views: list[View] = []
        self.active: View | None = None
        self.page: Adw.TabPage | None = None
        self.set_views([view])

    def set_views(self, views: list[View]) -> None:
        self.paned.set_start_child(None)
        self.paned.set_end_child(None)
        self.views = views
        self.paned.set_start_child(views[0])
        if len(views) > 1:
            self.paned.set_end_child(views[1])
        for v in views:
            v.bar.set_visible(len(views) > 1)
            v.bar_title.set_label(v.title)
        if self.active not in views:
            self.active = views[0]
        self.retitle()

    @property
    def split(self) -> bool:
        return len(self.views) > 1

    def other(self, view: View) -> View | None:
        return next((v for v in self.views if v is not view), None)

    def focused(self, view: View) -> None:
        if view in self.views and self.active is not view:
            self.active = view
            self.win.sync_header()

    def retitle(self) -> None:
        if self.page is None:
            return
        titles = [v.title for v in self.views if not isinstance(v, ChooserView)] or ["Open…"]
        self.page.set_title("  ·  ".join(titles))
        self.page.set_tooltip(esc(self.page.get_title()))
        self.page.set_icon(Gio.ThemedIcon.new("view-dual-symbolic") if self.split else None)
        self.win.sync_header()

    def open_beside(self, view: View) -> None:
        if self.split:
            self.replace(self.views[1], view)
            return
        self.set_views([self.views[0], view])
        self.active = view
        GLib.idle_add(lambda: (self.halve(), False)[1])

    def size(self) -> int:
        vertical = self.paned.get_orientation() == Gtk.Orientation.VERTICAL
        return (self.get_height() if vertical else self.get_width()) or 1000

    def halve(self) -> None:
        self.paned.set_position(self.size() // 2)

    def replace(self, old: View, new: View) -> None:
        old.leaving()
        self.active = new
        self.set_views([new if v is old else v for v in self.views])

    def change(self, view: View) -> None:
        self.replace(view, ChooserView(self.win))

    def swap(self) -> None:
        if self.split:
            pos = self.paned.get_position()
            self.set_views([self.views[1], self.views[0]])
            self.paned.set_position(max(0, self.size() - pos))

    def close_half(self, view: View) -> None:
        view.leaving()
        rest = [v for v in self.views if v is not view]
        if rest:
            self.active = rest[0]
            self.set_views(rest)


# The main window -----------------------------------------------------------------------------------------------------

class HeadRow(Gtk.WindowHandle):
    """The one header bar row of the window: the sidebar button, then the open tabs taking every bit of room left (or the
    title when only the Library is open), then the few buttons and the window's own controls. A plain row rather than an
    AdwHeaderBar, whose centred title would leave the tabs only a sliver."""

    def __init__(self):
        super().__init__(css_classes=["cd-head"])
        self.box = Gtk.Box(spacing=6, css_classes=["toolbar"])  # flat buttons, as in a header bar
        self.set_child(self.box)
        self.left_controls = Gtk.WindowControls(side=Gtk.PackType.START)
        # buttons sit in the middle of the bar at their own size, as in a header bar, never stretched to its height
        self.start = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        self.middle = Gtk.Box(hexpand=True, valign=Gtk.Align.CENTER)
        self.end = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        for w in (self.left_controls, self.start, self.middle, self.end, Gtk.WindowControls(side=Gtk.PackType.END)):
            self.box.append(w)

    def pack_start(self, w: Gtk.Widget) -> None:
        self.start.append(w)

    def pack_end(self, w: Gtk.Widget) -> None:
        self.end.prepend(w)

    def set_title_widget(self, w: Gtk.Widget) -> None:
        self.middle.append(w)


class Win(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Notes", default_width=1100, default_height=740, width_request=360,
                         height_request=400)
        self.library = library.Library()
        self.root = notes_root()
        self.store: Store | None = Store(self.root) if self.root else None
        self.place = ("quick", QUICK) if on("quick") else ("unfiled", UNFILED)
        self.sub = ""
        self.org = self.library.kept_organisation()
        self.open_spaces: set[str] = set()
        self.last_note: Note | None = None
        self.orientation = Gtk.Orientation.HORIZONTAL
        self.library_page: Adw.TabPage | None = None
        self.toasts = Adw.ToastOverlay()

        # the sidebar
        side_head = Adw.HeaderBar()
        side_head.set_title_widget(Adw.WindowTitle(title="Notes"))
        add = Gio.Menu()
        add.append("New Note", "win.new-note")
        add.append("Quick Note", "app.quick")
        if on("bookmaker"):
            add.append("New Book…", "win.new-book")
        add.append("Import Files…", "win.import-files")
        add.append("Import a Folder…", "win.import-folder")
        side_head.pack_start(Gtk.MenuButton(icon_name="list-add-symbolic", menu_model=add, tooltip_text="New"))
        self.places = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.places.connect("row-activated", self.picked)
        side_tv = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.places, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))
        side_tv.add_top_bar(side_head)

        # the tabs
        self.tabs = Adw.TabView(vexpand=True)
        self.tabs.connect("notify::selected-page", lambda *_: self.sync_header())
        self.tabs.connect("close-page", self.closing_tab)
        # one header bar (István 2026-12-25): the open tabs sit in it, where the title is, once there is more than the Library
        self.tabbar = Adw.TabBar(view=self.tabs, autohide=False, hexpand=True, expand_tabs=False, css_classes=["cd-head-tabs"])
        self.tabs.connect("notify::n-pages", lambda *_: self.place_tabs())
        self.overview = Adw.TabOverview(view=self.tabs, child=self.tabs, enable_new_tab=True)
        self.overview.connect("create-tab", lambda *_: self.new_tab())

        head = HeadRow()
        self.side_button = Gtk.ToggleButton(icon_name="sidebar-show-symbolic", tooltip_text="Sidebar", active=True)
        head.pack_start(self.side_button)
        self.head_title = Adw.WindowTitle(title="Notes")
        self.title_stack = Gtk.Stack(hexpand=True, hhomogeneous=False, interpolate_size=True)  # the hidden tab bar sets no width
        self.title_stack.add_named(self.head_title, "title")
        self.title_stack.add_named(self.tabbar, "tabs")
        self.narrow = False
        head.set_title_widget(self.title_stack)
        self.menu_button = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=main_menu(), tooltip_text="Menu")
        head.pack_end(self.menu_button)
        self.board = board_of(app)
        head.pack_end(BellButton(self.board))  # loading, offline and waiting highlights live here (István 2026-12-26)
        toast_failures(self.board, self.toasts)
        self.tab_button = Adw.TabButton(view=self.tabs, action_name="win.overview")
        # split, the panel and every tab live in the menu, so the bar keeps room for the tabs (István, 2026-12-27)
        self.split_button = Gtk.ToggleButton(icon_name="view-dual-symbolic", tooltip_text="Split", visible=on("split"))
        self.split_handler = self.split_button.connect("toggled", lambda b: self.toggle_split(b.get_active()))

        self.panel_button = Gtk.Button(icon_name="sidebar-show-right-symbolic", tooltip_text="Outline or Highlights")
        self.panel_button.connect("clicked", lambda _b: self.active_view() and self.active_view().toggle_panel())

        content = Adw.ToolbarView(content=self.overview, top_bar_style=Adw.ToolbarStyle.FLAT)
        content.add_top_bar(head)

        self.split = Adw.OverlaySplitView(sidebar=side_tv, content=content, min_sidebar_width=220, max_sidebar_width=270)
        self.side_button.bind_property("active", self.split, "show-sidebar", BOTH)
        self.head = head
        for prop in ("show-sidebar", "collapsed"):
            self.split.connect(f"notify::{prop}", lambda *_: head.left_controls.set_visible(
                self.split.get_collapsed() or not self.split.get_show_sidebar()))
        head.left_controls.set_visible(False)
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 760sp"))
        bp.add_setter(self.split, "collapsed", True)
        bp.connect("apply", lambda *_: self.side_button.set_active(False))
        self.add_breakpoint(bp)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        narrow.add_setter(self.split, "collapsed", True)  # only one breakpoint applies at a time: this one folds the sidebar too
        narrow.connect("apply", lambda *_: (self.orient(Gtk.Orientation.VERTICAL), setattr(self, "narrow", True), self.place_tabs()))
        narrow.connect("unapply", lambda *_: (self.orient(Gtk.Orientation.HORIZONTAL), setattr(self, "narrow", False), self.place_tabs()))
        self.add_breakpoint(narrow)
        self.toasts.set_child(self.split)
        self.set_content(self.toasts)

        self.library_view = LibraryView(self)
        self.library_page = self.add_tab(Workspace(self, self.library_view))
        self.tabs.set_page_pinned(self.library_page, True)
        self.library_page.set_icon(Gio.ThemedIcon.new("folder-documents-symbolic"))

        for name, fn in (("new-note", self.new_note), ("new-book", self.new_book),
                         ("import-files", lambda: self.import_dialog(False)), ("import-folder", lambda: self.import_dialog(True)),
                         ("prefs", self.prefs), ("keys", self.keys), ("about", self.about), ("overview", lambda: self.overview.set_open(True)),
                         ("read", lambda: isinstance(self.active_view(), NoteView) and self.active_view().toggle_read()),
                         ("files", self.show_in_files), ("export-pdf", self.export_pdf),
                         ("cite", lambda: isinstance(self.active_view(), NoteView) and self.active_view().cite()), ("remove", lambda: isinstance(self.active_view(), NoteView) and self.active_view().remove()),
                         ("close-tab", self.close_tab), ("refresh", self.refresh)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda _a, _p, f=fn: f())
            self.add_action(a)
        self.split_action = Gio.SimpleAction.new_stateful("split-toggle", None, GLib.Variant.new_boolean(False))
        self.split_action.connect("activate", lambda *_a: self.split_button.set_active(not self.split_button.get_active()))
        self.add_action(self.split_action)
        self.panel_action = Gio.SimpleAction.new("panel", None)
        self.panel_action.connect("activate", lambda *_a: self.active_view() and self.active_view().toggle_panel())
        self.add_action(self.panel_action)
        sort_action = Gio.SimpleAction.new_stateful("sort", GLib.VariantType.new("s"), GLib.Variant.new_string(config.load().curodemic_sort))
        sort_action.connect("change-state", self.sorted_by)
        self.add_action(sort_action)
        shortcut(self, [("<Control>n", self.new_note), ("<Control>f", lambda: self.show_library(search=True)),
                        ("<Control>comma", self.prefs), ("<Control>w", self.close_tab), ("<Control>t", self.new_tab),
                        ("<Control>backslash", lambda: self.split_button.set_active(not self.split_button.get_active())),
                        ("F9", lambda: self.side_button.set_active(not self.side_button.get_active())),
                        ("<Control>plus", lambda: self.resize_text(1)), ("<Control>equal", lambda: self.resize_text(1)),
                        ("<Control>minus", lambda: self.resize_text(-1)),
                        ("<Control>0", lambda: self.resize_text(13 - int(config.load().curodemic_size or 13))),
                        ("F11", lambda: self.unfullscreen() if self.is_fullscreen() else self.fullscreen()),
                        ("F5", self.refresh), ("<Control>r", self.refresh),
                        ("<Control><Shift>o", lambda: self.overview.set_open(True))], Gtk.ShortcutScope.GLOBAL)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self.dropped)
        self.library_view.add_controller(drop)

        self.reload()
        self.load_org()
        self.syncing = False
        self.sync_soon = 0
        if wants_curo():
            GLib.idle_add(lambda: (self.sync_notes(), False)[1])
            GLib.timeout_add_seconds(60, lambda: (self.sync_notes(), True)[1])
        GLib.idle_add(lambda: (self.set_focus(None), False)[1])  # nothing typed into the search by surprise
        self.watch = GLib.timeout_add_seconds(CHECK_DISK_S, self.check_disk)
        self.connect("close-request", self.closing)

    def refresh(self) -> None:
        """Looks again at everything: where the notes are (a volume set up since Notes opened), the notes on disk, the
        spaces and tags from Curo, and a sync round with Curo's volumes."""
        root = notes_root()
        if root != self.root:
            self.root = root
            self.store = Store(root) if root else None
            self.reload()
        else:
            self.check_disk()
        self.load_org()
        self.fill_places()
        self.sync_notes()
        self.toast("Refreshed")

    # notes from Curo's volumes

    def sync_notes(self) -> None:
        """A round with Curo in the background; the disk check (check_disk) shows what came in. Offline is no problem:
        the notes are here, and edits go up at the next round that reaches the server."""
        if self.syncing or not wants_curo():
            return
        self.syncing = True
        from ..api import connect
        from ..curodemic import remote

        def done(did, err) -> None:
            self.syncing = False
            if err is not None:
                from ..api.transport import ApiError, Unreachable

                if isinstance(err, ApiError) and not isinstance(err, Unreachable) and getattr(err, "status", 0) == 404:
                    self.board.note("Notes from Curodesk need a newer server", "The folder here shows until then.", key="notes-sync")
                elif not isinstance(err, Unreachable):
                    self.board.note("Notes didn't sync", str(err)[:160], problem=True, key="notes-sync")
                return
            self.board.drop("notes-sync")
            if notes_root() != self.root:  # the first round that reached Curo: its notes show from now on
                self.root = notes_root()
                self.store = Store(self.root) if self.root else None
                self.reload()
                return
            if did and did.get("kept_both"):
                self.toast(f"{did['kept_both']} note(s) changed here and elsewhere: both kept")
            if did and did.get("changed"):
                self.check_disk()

        background(lambda: remote.sync(remote.Remote(connect(timeout=30).t), config.load().curodemic_volumes), done)

    def saved_note(self) -> None:
        """A save goes up a few seconds later (several saves in a row make one round)."""
        if not wants_curo():
            return
        if self.sync_soon:
            GLib.source_remove(self.sync_soon)
        self.sync_soon = GLib.timeout_add_seconds(4, lambda: (setattr(self, "sync_soon", 0), self.sync_notes(), False)[2])

    # tabs and views

    def place_tabs(self) -> None:
        """Tabs in the header bar when more than the Library is open and the window is wide enough; else the title (the
        tab button opens the overview of every tab)."""
        self.title_stack.set_visible_child_name("tabs" if self.tabs.get_n_pages() > 1 and not self.narrow else "title")

    def add_tab(self, ws: Workspace) -> Adw.TabPage:
        page = self.tabs.append(ws)
        ws.page = page
        ws.retitle()
        return page

    def workspaces(self) -> list[Workspace]:
        return [self.tabs.get_nth_page(i).get_child() for i in range(self.tabs.get_n_pages())]

    def views(self) -> list[View]:
        return [v for ws in self.workspaces() for v in ws.views]

    def current(self) -> Workspace | None:
        page = self.tabs.get_selected_page()
        return page.get_child() if page else None

    def active_view(self) -> View | None:
        ws = self.current()
        return ws.active if ws else None

    def is_library(self, ws: Workspace | None) -> bool:
        return ws is not None and self.library_page is not None and ws is self.library_page.get_child()

    def sync_header(self) -> None:
        ws = self.current()
        v = ws.active if ws else None
        plain = v is None or isinstance(v, (LibraryView, ChooserView))
        place = self.library_view.heading.get_label() if plain and self.__dict__.get("library_view") is not None else ""
        self.head_title.set_title((place or "Notes") if plain else v.title)
        self.head_title.set_subtitle(("Notes" if place else "") if plain else v.subtitle)
        if self.__dict__.get("tab_button") is None:
            return
        narrow = self.orientation == Gtk.Orientation.VERTICAL
        self.split_button.set_visible(on("split") and not plain and not narrow)  # side by side only means something beside a note
        self.tab_button.set_visible(not narrow and (not plain or self.tabs.get_n_pages() > 1))
        self.split_button.handler_block(self.split_handler)
        self.split_button.set_active(bool(ws and ws.split))
        self.split_button.handler_unblock(self.split_handler)
        self.split_button.set_sensitive(ws is not None and not self.is_library(ws))
        self.panel_button.set_visible(isinstance(v, ReaderView) or (isinstance(v, NoteView) and on("panel")))
        if self.__dict__.get("split_action") is not None:
            self.split_action.set_state(GLib.Variant.new_boolean(bool(ws and ws.split)))
            self.split_action.set_enabled(on("split") and ws is not None and not self.is_library(ws))
            self.panel_action.set_enabled(self.panel_button.get_visible())
        if isinstance(v, NoteView):
            self.last_note = v.note

    def find_view(self, key: str) -> View | None:
        for ws in self.workspaces():
            for v in ws.views:
                if v.key == key:
                    self.tabs.set_selected_page(ws.page)
                    ws.active = v
                    self.sync_header()
                    return v
        return None

    def open_view(self, key: str, make: Callable[[], View]) -> View:
        """The tab already showing this item, else a new tab."""
        found = self.find_view(key)
        if found is not None:
            return found
        view = make()
        page = self.add_tab(Workspace(self, view))
        self.tabs.set_selected_page(page)
        if self.split.get_collapsed():
            self.side_button.set_active(False)
        return view

    def close_view(self, view: View) -> None:
        ws = view.workspace()
        if ws is None:
            return
        if ws.split:
            ws.close_half(view)
        elif ws.page is not None and not self.is_library(ws):
            self.tabs.close_page(ws.page)

    def close_tab(self) -> None:
        page = self.tabs.get_selected_page()
        if page is not None and page is not self.library_page:
            self.tabs.close_page(page)

    def closing_tab(self, _tabs, page: Adw.TabPage) -> bool:
        if page is self.library_page:
            self.tabs.close_page_finish(page, False)
            return True
        for v in page.get_child().views:
            v.leaving()
        self.tabs.close_page_finish(page, True)
        return True

    def new_tab(self) -> Adw.TabPage:
        page = self.add_tab(Workspace(self, ChooserView(self)))
        self.tabs.set_selected_page(page)
        return page

    def orient(self, orientation: Gtk.Orientation) -> None:
        self.orientation = orientation
        self.sync_header()  # a phone-wide window: no side-by-side, tabs from the overview
        for ws in self.workspaces():
            ws.paned.set_orientation(orientation)
            if ws.split:
                GLib.idle_add(lambda ws=ws: (ws.halve(), False)[1])

    def toggle_split(self, active: bool) -> None:
        ws = self.current()
        if ws is None or self.is_library(ws):
            return
        if not active:
            if ws.split:
                ws.close_half(ws.views[1] if ws.active is ws.views[0] else ws.views[0])
            return
        if ws.split:
            return
        first = ws.views[0]
        partner: View | None = None
        if isinstance(first, ReaderView) and self.store is not None:
            partner = NoteView(self, self.reading_note(first.item))
        elif isinstance(first, NoteView) and first.note.meta.get("book"):
            item = self.library.item(str(first.note.meta["book"]))
            partner = ReaderView(self, item) if item else None
        ws.open_beside(partner or ChooserView(self))

    def choices(self) -> list[tuple[str, list[tuple[str, str, Callable[[], View]]]]]:
        """What a chooser offers: items open in other tabs, recent notes, books from the last list."""
        open_now: list[tuple[str, str, Callable[[], View]]] = []
        seen: set[str] = set()
        for v in self.views():
            if isinstance(v, ReaderView) and v.key not in seen:
                open_now.append((v.title, PLACE_ICONS["books"], lambda v=v: ReaderView(self, v.item)))
            elif isinstance(v, NoteView) and v.key not in seen:
                v.save_now()
                open_now.append((v.title, "text-x-generic-symbolic", lambda v=v: NoteView(self, self.store.get(v.note.rel) or v.note)))
            seen.add(v.key)
        recent: list[tuple[str, str, Callable[[], View]]] = []
        if self.store is not None:
            recent = [(n.title, "text-x-generic-symbolic", lambda n=n: NoteView(self, self.store.get(n.rel) or n))
                      for n in Store.sort(list(self.store.notes.values()), "changed")[:6] if "note:" + n.rel not in seen]
        books = [(i.get("title") or "Untitled", PLACE_ICONS["books"], lambda i=i: ReaderView(self, i))
                 for i in self.readable_items() if "book:" + i["uid"] not in seen][:8]
        return [("Open", open_now), ("Recent Notes", recent), ("Books and Articles", books)]

    def readable_items(self) -> list[dict[str, Any]]:
        """Books and articles to open beside a note: what the Library app reads now first, then Notes' own kept list, then the
        rest the Library keeps; nothing kept yet asks the server once in the background for the next time."""
        from ..curoread import shelf

        kept = library._read(shelf.KEPT) or {}
        theirs = [i for i in kept.get("items") or [] if shelf.type_of(i.get("type")) in ("book", "article") and shelf.has_file(i)]
        reading = [i for i in shelf.order([i for i in theirs if shelf.in_hand(i)], "recent")]
        mine = [i for i in (library._read("items.json") or []) if library.readable(i)]
        out, seen = [], set()
        for i in reading + mine + shelf.order(theirs, "added"):
            if i.get("uid") and i["uid"] not in seen and library.readable(i):
                seen.add(i["uid"])
                out.append(i)
        if not out and not getattr(self, "asked_items", False):
            self.asked_items = True
            background(lambda: self.library.items("book"), lambda *_a: None)
        return out

    def reading_note(self, item: dict[str, Any]) -> Note:
        """The note a book's passages go to when no note is open beside it: the one made for that book, else a new one."""
        assert self.store is not None
        for n in self.store.notes.values():
            if str(n.meta.get("book") or "") == item["uid"]:
                return self.store.get(n.rel) or n
        title = READING_NOTE.format(item.get("title") or "Untitled")
        note = self.store.by_title(title) or self.store.create(title, UNFILED, "Reading note", meta={"book": item["uid"]})
        self.changed()
        return note

    def style(self) -> str:
        """The citation style endnotes are written in: the one picked in Preferences, else the server's."""
        return config.load().curodemic_style or library._read("style.json") or "chicago"

    def resize_text(self, step: int) -> None:
        cfg = config.load()
        cfg.curodemic_size = max(9, min(24, int(cfg.curodemic_size or 13) + step))
        config.save(cfg)
        app = self.get_application()
        if isinstance(app, App):
            app.restyle()

    # model

    def reload(self) -> None:
        if self.store is not None:
            self.bring_waiting_quick_notes()
            self.store.load()
        rows = [r["key"] for r in self.place_rows()]
        if rows and self.place not in rows and self.place[0] not in ("tag", "search", "space", "folder"):
            self.place, self.sub = rows[0], ""  # its part was switched off
        self.fill_places()
        self.library_view.refresh()
        self.sync_header()

    def bring_waiting_quick_notes(self) -> None:
        """Quick notes written before there was a notes folder waited in Curo's data folder: they come in now."""
        from .. import paths

        if self.store is None:
            return
        # quick-notes: this app's own; curonote-waiting: written in Curonote before it became part of Notes (Curo 6)
        waiting = [d for d in (paths.data_dir() / "quick-notes", paths.data_dir() / "curonote-waiting") if d.is_dir()]
        for f in sorted(f for d in waiting for f in d.glob("*.md")):
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
                if not text.strip() or self.store.quick(text) is not None:
                    f.unlink()
            except OSError:
                continue

    def changed(self) -> None:
        self.fill_places()
        self.library_view.refresh()

    def check_disk(self) -> bool:
        self.__dict__["root_look"] = self.__dict__.get("root_look", 0) + 1
        if self.__dict__["root_look"] % 10 == 0 and notes_root() != self.root:  # a Notes volume set up while Notes was open
            self.root = notes_root()
            self.store = Store(self.root) if self.root else None
            self.reload()
            return True
        if self.store is None:
            return True
        if self.store.load():
            for v in self.views():
                if isinstance(v, NoteView):
                    fresh = self.store.get(v.note.rel)
                    if fresh is not None:
                        v.disk_changed(fresh)
                    elif not v.dirty and not v.note.path.exists():  # removed in Files: not written back by a stray save
                        self.toast(f"{v.note.title} was removed")
                        self.close_view(v)
            self.changed()
        return True

    def closing(self, *_a) -> bool:
        for v in self.views():
            v.leaving()
        return False

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=esc(text), timeout=3))

    # places

    def tag_looks(self) -> dict[str, dict[str, Any]]:
        return {str(x.get("name") or "").lower(): x for x in self.org.get("tags") or []}

    def known_tags(self) -> list[dict[str, Any]]:
        """Curo's tags (icon, colour, space) and every tag a note carries, by space then name, as Secretary lists them."""
        out = {str(x.get("name") or "").lower(): x for x in self.org.get("tags") or [] if x.get("name") and not x.get("archived")}
        for name in (self.store.tags() if self.store else {}):
            out.setdefault(name.lower(), {"name": name, "space": "", "color": ""})
        return sorted(out.values(), key=lambda x: (str(x.get("space") or "").lower(), str(x["name"]).lower()))

    def tag_space(self) -> dict[str, str]:
        return {str(t.get("name") or "").lower(): str(t.get("space") or "") for t in self.org.get("tags") or []}

    def load_org(self) -> None:
        """Curo's spaces and tags (with their icons and colours) in the background; the kept copy shows until then."""
        def got(org, _err) -> None:
            if org and (org.get("spaces") or org.get("tags")) and org != self.org:
                self.org = org
                self.changed()

        background(lambda: self.library.organisation(), got)

    def place_rows(self) -> list[dict[str, Any]]:
        """The sidebar, as on the web's Notebook: Quick Notes, Journal and Unfiled; the spaces, each with its tags; the
        folders; Books, Articles and Highlights. A row: key, label, icon or look, count, level, section, open (for a parent)."""
        s = self.store
        rows: list[dict[str, Any]] = []
        if s is None:
            return rows

        def row(key, label, icon="", count=-1, level=0, section="", look=None, parent=None):
            rows.append({"key": key, "label": label, "icon": icon, "count": count, "level": level, "section": section,
                         "look": look, "parent": parent})

        if on("quick"):
            row(("quick", QUICK), "Quick Notes", PLACE_ICONS["quick"], len(s.in_folder(QUICK)))
        if on("journal"):
            row(("journal", JOURNAL), "Journal", PLACE_ICONS["journal"], len(s.in_folder(JOURNAL)))
        ts = self.tag_space()
        row(("unfiled", UNFILED), "Unfiled", PLACE_ICONS["unfiled"], len(s.without_space(ts, (QUICK, JOURNAL))))
        used = s.tags()
        spaces = [sp for sp in self.org.get("spaces") or [] if sp.get("name")]
        names = {sp["name"].lower() for sp in spaces}
        for n in s.notes.values():  # a space named only in a note's header still shows
            own = str(n.meta.get("space") or "").strip()
            if own and own.lower() not in names:
                spaces.append({"name": own, "icon": "", "color": ""})
                names.add(own.lower())
        looks = {str(t.get("name") or "").lower(): t for t in self.org.get("tags") or []}
        placed: set[str] = set()
        for sp in sorted(spaces, key=lambda x: x["name"].lower()):
            key = ("space", sp["name"])
            tags = [(t, c) for t, c in used.items() if ts.get(t.lower(), "").lower() == sp["name"].lower()]
            row(key, sp["name"], count=len(s.in_space(sp["name"], ts)), section="Spaces", look=sp, parent=bool(tags) and on("tags"))
            if on("tags") and sp["name"] in self.open_spaces:
                for t, c in tags:
                    row(("tag", t), t, count=c, level=1, section="Spaces", look=looks.get(t.lower(), {"name": t}))
            placed.update(t.lower() for t, _c in tags)
        loose = [(t, c) for t, c in used.items() if t.lower() not in placed]
        if loose and on("tags"):
            row(("other-tags", ""), "Other Tags" if spaces else "Tags", PLACE_ICONS["tags"], section="Spaces" if spaces else "Tags", parent=True)
            if ("other-tags" in self.open_spaces):
                for t, c in loose:
                    row(("tag", t), t, count=c, level=1, section="Spaces" if spaces else "Tags", look=looks.get(t.lower(), {"name": t}))
        # no folders (István, 2026-12-27: notes are found by space and tag); the books you write are listed by title
        if on("bookmaker"):
            for book in sorted((n for n in s.notes.values() if bookmaker.is_book(n)), key=lambda n: n.title.lower()):
                row(("folder", book.folder), book.title, PLACE_ICONS["books"], section="Writing")
        if on("books"):
            row(("books", ""), "Books", PLACE_ICONS["books"], section="Library")
        if on("articles"):
            row(("articles", ""), "Articles", PLACE_ICONS["articles"], section="Library")
        if on("highlights"):
            row(("highlights", ""), "Highlights", PLACE_ICONS["highlights"], len(s.highlight_notes()), section="Library")
        return rows

    def mark(self, look: dict[str, Any] | None, icon: str, space: bool) -> Gtk.Widget:
        """A space's or tag's icon in its colour, as on the web; a space without one shows its initial, a tag a dot."""
        from .window import TAG_COLORS, tag_icon

        if look is None:
            return Gtk.Image(icon_name=icon)
        texture = tag_icon(look, 16) if look.get("icon") else None
        if texture is not None:
            return Gtk.Image(paintable=texture, pixel_size=16)
        colour = TAG_COLORS.get(look.get("color") or "", TAG_COLORS["gray"])
        if space:
            lab = Gtk.Label(label=(look.get("name") or "?")[:1].upper(), css_classes=["caption-heading"])
            p = Gtk.CssProvider()
            p.load_from_string(f"label {{ color: {colour}; }}")
            lab.get_style_context().add_provider(p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            return lab
        dot = Gtk.Box(css_classes=["cd-space-mark"], valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER, width_request=16)
        inner = Gtk.Box(css_classes=["cd-space-mark"], valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        p = Gtk.CssProvider()
        p.load_from_string(f"box {{ background-color: {colour}; }}")
        inner.get_style_context().add_provider(p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        dot.append(inner)
        return dot

    def fill_places(self) -> None:
        self.places.remove_all()
        chosen = None
        rows = self.place_rows()
        arrows = any(item["parent"] for item in rows)  # then every row keeps the arrow's room, so the counts line up
        for item in rows:
            key = item["key"]
            box = Gtk.Box(spacing=10, margin_top=3, margin_bottom=3, margin_start=4 + 22 * item["level"], margin_end=6)
            # every icon, picture, initial or dot in the same 16 px column, so the names line up (István, 2026-12-27)
            mark = self.mark(item["look"], item["icon"], key[0] == "space")
            mark.set_halign(Gtk.Align.CENTER)
            mark.set_valign(Gtk.Align.CENTER)
            holder = Gtk.CenterBox(width_request=16, height_request=16, valign=Gtk.Align.CENTER)
            holder.set_center_widget(mark)
            box.append(holder)
            box.append(Gtk.Label(label=item["label"], xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            if item["count"] >= 0:
                box.append(Gtk.Label(label=str(item["count"]), css_classes=["cd-count"]))
            room = Gtk.Box(width_request=24, halign=Gtk.Align.END)
            if item["parent"]:
                name = key[1] if key[0] == "space" else key[0]
                opened = name in self.open_spaces
                arrow = Gtk.Button(icon_name="pan-down-symbolic" if opened else "pan-end-symbolic", css_classes=["flat", "cd-expander"],
                                   tooltip_text="Hide" if opened else "Show", valign=Gtk.Align.CENTER)
                arrow.connect("clicked", lambda _b, n=name: self.expand(n))
                room.append(arrow)
            if arrows:
                box.append(room)
            r = Gtk.ListBoxRow(child=box)
            r.key, r.section = key, item["section"]
            self.places.append(r)
            if key == self.place:
                chosen = r
        self.places.set_header_func(self.section_head)
        if chosen is not None:
            self.places.select_row(chosen)
        else:
            self.places.unselect_all()

    @staticmethod
    def section_head(row: Gtk.ListBoxRow, before: Gtk.ListBoxRow | None) -> None:
        if row.section and (before is None or before.section != row.section):
            row.set_header(Gtk.Label(label=row.section, xalign=0, css_classes=["cd-side-head"]))
        else:
            row.set_header(None)

    def expand(self, name: str) -> None:
        self.open_spaces.symmetric_difference_update({name})
        self.fill_places()

    def picked(self, _lb, r) -> None:
        if r.key[0] == "other-tags":
            self.expand(r.key[0])
            return
        if r.key[0] == "space":
            self.open_spaces.add(r.key[1])
        self.place, self.sub = r.key, ""
        self.library_view.query = ""
        self.library_view.search.set_text("")
        self.show_library()

    def show_library(self, search: bool = False) -> None:
        if self.library_page is not None:
            self.tabs.set_selected_page(self.library_page)
        self.library_view.refresh()
        if search:
            self.library_view.search.grab_focus()
        if self.split.get_collapsed():
            self.side_button.set_active(False)

    def sorted_by(self, action: Gio.SimpleAction, value: GLib.Variant) -> None:
        action.set_state(value)
        cfg = config.load()
        cfg.curodemic_sort = value.get_string()
        config.save(cfg)
        self.library_view.refresh()

    # notes

    def open_note(self, note: Note, focus: str = "text") -> NoteView:
        self.last_note = note
        v = self.open_view("note:" + note.rel, lambda: NoteView(self, note))
        if isinstance(v, NoteView):
            target = v.title_entry if focus == "title" else (v.reader if v.reading_mode else v.editor.view)
            GLib.idle_add(lambda: (target.grab_focus(), focus == "title" and v.title_entry.select_region(0, -1), False)[2])
        return v

    def open_book(self, item: dict[str, Any]) -> ReaderView:
        return self.open_view("book:" + item["uid"], lambda: ReaderView(self, item))

    def new_note(self, folder: str | None = None) -> None:
        if self.store is None:
            self.choose_folder()
            return
        kind, value = self.place
        if kind == "journal" and folder is None:
            self.open_note(self.store.journal())
            return
        meta = None
        if folder is None and kind == "space":
            folder, meta = value, {"space": value}
        elif folder is None and kind == "tag":
            space = self.tag_space().get(value.lower(), "")
            folder, meta = (f"{space}/{value}" if space else UNFILED), {"tags": [value]}
        if folder is None:
            folder = {"quick": QUICK, "unfiled": UNFILED}.get(kind, (value + ("/" + self.sub if self.sub else "")) if kind == "folder" else UNFILED)
        note = self.store.create("Untitled", folder or UNFILED, meta=meta)
        self.changed()
        self.open_note(note, focus="title")

    def new_book(self) -> None:
        if self.store is None:
            self.choose_folder()
            return

        def made(title: str) -> None:
            book = bookmaker.make(self.store, title, "")
            self.place, self.sub = ("folder", book.folder), ""
            self.changed()
            self.show_library()

        ask_text(self, "New Book", "Create", made, hint="Title")

    def show_in_files(self) -> None:
        v = self.active_view()
        if isinstance(v, NoteView):
            Gtk.FileLauncher(file=Gio.File.new_for_path(str(v.note.path))).open_containing_folder(self, None, None, None)

    def export_pdf(self) -> None:
        """The open note as a PDF from Documents on the server, saved beside the note and opened (curodemic/pdf.py)."""
        v = self.active_view()
        if not isinstance(v, NoteView):
            return
        v.save_now()  # what is typed reaches the file, so it syncs before the server builds it
        note = v.note
        self.toast("Building the PDF")

        def done(path, err) -> None:
            from ..api import ApiError, Unreachable

            if err is None:
                Gtk.FileLauncher(file=Gio.File.new_for_path(str(path))).launch(self, None, None, None)
            elif isinstance(err, library.NotConnected):
                self.toast("Not connected")
            elif isinstance(err, ApiError) and err.status == 403:
                self.toast("Connect this computer again to build documents")
            elif isinstance(err, Unreachable):
                self.toast("Server not reached")
            else:
                self.toast(str(err))

        background(lambda: pdf.build(self.library.api(), note), done)

    # import

    def import_dialog(self, folder: bool) -> None:
        if self.store is None:
            self.choose_folder()
            return
        d = Gtk.FileDialog(title="Import a Folder" if folder else "Import Files")
        if not folder:
            f = Gtk.FileFilter(name="Markdown")
            for pat in ("*.md", "*.markdown", "*.txt"):
                f.add_pattern(pat)
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(f)
            d.set_filters(filters)

        def done(dialog, res) -> None:
            try:
                got = dialog.select_folder_finish(res) if folder else dialog.open_multiple_finish(res)
            except GLib.Error:
                return
            paths = [Path(got.get_path())] if folder else [Path(got.get_item(i).get_path()) for i in range(got.get_n_items())]
            self.import_paths(paths)

        d.select_folder(self, None, done) if folder else d.open_multiple(self, None, done)

    def import_paths(self, paths: list[Path], sure: bool = False) -> None:
        if self.store is None:
            return
        target = self.place[1] if self.place[0] == "folder" else ""
        try:
            done = self.store.import_paths(paths, target, sure=sure)
        except TooMany as err:
            ask_many(self, err, "Import", lambda: self.import_paths(paths, sure=True))
            return
        added, same = done["added"], done["same"]
        self.toast(f"{added} imported" + (f", {same} already here" if same else ""))
        self.changed()

    def dropped(self, _t, value, _x, _y) -> bool:
        paths = [Path(f.get_path()) for f in value.get_files() if f.get_path()]
        if paths:
            self.import_paths(paths)
        return True

    # folder and preferences

    def choose_folder(self) -> None:
        def done(dialog, res) -> None:
            try:
                f = dialog.select_folder_finish(res)
            except GLib.Error:
                return
            cfg = config.load()
            cfg.curodemic_folder = f.get_path()
            config.save(cfg)
            self.root = Path(f.get_path())
            self.store = Store(self.root)
            self.reload()

        start = self.root or Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) or Path.home())
        Gtk.FileDialog(title="Notes Folder", initial_folder=Gio.File.new_for_path(str(start))).select_folder(self, None, done)

    def prefs(self) -> None:
        Prefs(self).present(self)

    def keys(self) -> None:
        from .widgets import shortcuts_dialog

        shortcuts_dialog([("Notes", [("New note", "<Control>n"), ("Search", "<Control>f"), ("Read without marks", "<Control>e"),
                                     ("Save now", "<Control>s"), ("Insert citation", "<Control><Shift>c")]),
                          ("Writing", [("Bold", "<Control>b"), ("Italic", "<Control>i"), ("Link", "<Control>k"),
                                       ("Text bigger, smaller, as it was", "<Control>plus <Control>minus <Control>0"), ("Full screen", "F11")]),
                          ("Tabs", [("New tab", "<Control>t"), ("Split", "<Control>backslash"), ("All tabs", "<Control><Shift>o"),
                                    ("Close tab", "<Control>w"), ("Sidebar", "F9")]),
                          ("General", [("Refresh", "F5 <Control>r"), ("Preferences", "<Control>comma"), ("Quit", "<Control>q")])]).present(self)

    def about(self) -> None:
        from .. import __version__

        Adw.AboutDialog(application_name="Notes", application_icon=APP_ID, version=__version__).present(self)


KEYS_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
KEY_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/curodemic-quick/"


def _keys() -> Gio.Settings | None:
    src = Gio.SettingsSchemaSource.get_default()
    if src is None or src.lookup(KEYS_SCHEMA, True) is None or src.lookup(KEYS_SCHEMA + ".custom-keybinding", True) is None:
        return None
    return Gio.Settings.new(KEYS_SCHEMA)


def quick_shortcut_on() -> bool:
    s = _keys()
    return bool(s and KEY_PATH in s.get_strv("custom-keybindings"))


def set_quick_shortcut(active: bool) -> bool:
    s = _keys()
    if s is None:
        return False
    paths = [p for p in s.get_strv("custom-keybindings") if p != KEY_PATH]
    if active:
        one = Gio.Settings.new_with_path(KEYS_SCHEMA + ".custom-keybinding", KEY_PATH)
        one.set_string("name", "Curodesk Quick Note")
        one.set_string("command", "curo notes quick")
        one.set_string("binding", "<Control><Alt>n")
        paths.append(KEY_PATH)
    s.set_strv("custom-keybindings", paths)
    return True


# The quick note window ------------------------------------------------------------------------------------------------

class QuickWindow(Adw.Window):
    """A small window: write, Ctrl+Enter or Save. Closing it with text saves too; nothing typed is lost."""

    def __init__(self, app: Adw.Application, store: Store | None):
        super().__init__(application=app, title="Quick Note", default_width=480, default_height=320)
        self.store = store
        head = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _b: self.discard())
        save = Gtk.Button(label="Save", css_classes=["suggested-action"])
        save.connect("clicked", lambda _b: self.finish())
        head.pack_start(cancel)
        head.pack_end(save)
        self.editor = Editor(lambda: None, lambda _n: None)
        self.editor.view.set_top_margin(14)
        self.editor.view.set_left_margin(20)
        self.editor.view.set_right_margin(20)
        tv = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.editor, vexpand=True))
        tv.add_top_bar(head)
        self.set_content(tv)
        shortcut(self, [("<Control>Return", self.finish), ("Escape", self.finish)], Gtk.ShortcutScope.GLOBAL)
        self.connect("close-request", self.keep)
        self.discarded = False
        self.editor.view.grab_focus()

    def discard(self) -> None:
        self.discarded = True
        self.close()

    def finish(self) -> None:
        self.keep()
        self.discarded = True  # kept: closing must not keep it twice
        self.close()

    def keep(self, *_a) -> bool:
        text = self.editor.text()
        if self.discarded or not text.strip():
            return False
        if self.store is None:
            root = notes_root()
            self.store = Store(root) if root else None
        if self.store is None:  # no notes folder yet: the text waits in Curo's data folder, never lost
            from .. import paths

            p = paths.data_dir() / "quick-notes"
            p.mkdir(parents=True, exist_ok=True)
            (p / f"{time.strftime('%Y%m%d-%H%M%S')}.md").write_text(text)
            return False
        self.store.quick(text)
        return False


# The application -------------------------------------------------------------------------------------------------

class App(Adw.Application):
    def __init__(self, app_id: str = APP_ID):
        super().__init__(application_id=app_id, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.quick_only = False
        self.text_only = False
        self.offline_since = 0.0
        self.told = False
        self.provider: Gtk.CssProvider | None = None
        for name, fn in (("quick", self.quick), ("quit", self.quit), ("text", self.text_window)):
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
        from .curodemic_text import CSS as TEXT_CSS

        self.provider.load_from_string(css() + TEXT_CSS)
        Gtk.StyleContext.add_provider_for_display(display, self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        register_fonts()
        self.restyle()
        try:  # the editor follows the desktop's document font when it changes
            src = Gio.SettingsSchemaSource.get_default()
            if src is not None and src.lookup("org.gnome.desktop.interface", True) is not None:
                self.desktop = Gio.Settings(schema_id="org.gnome.desktop.interface")
                self.desktop.connect("changed::document-font-name", lambda *_a: self.restyle())
        except Exception:  # noqa: BLE001
            pass
        if GtkSource is not None:
            GtkSource.init()
        from .widgets import app_icon

        app_icon(APP_ID)
        GLib.timeout_add_seconds(60, self.waiting_check)

    def win(self) -> Win:
        for w in self.get_windows():
            if isinstance(w, Win):
                return w
        return Win(self)

    def do_activate(self) -> None:
        if self.quick_only:
            self.quick_only = False
            self.quick()
            return
        if self.text_only:
            self.text_only = False
            self.text_window()
            return
        self.win().present()

    def quick(self) -> None:
        main = next((w for w in self.get_windows() if isinstance(w, Win)), None)
        QuickWindow(self, main.store if main else None).present()

    def text_window(self, paths: list[Path] | None = None):
        from .curodemic_text import TextWindow

        tw = next((w for w in self.get_windows() if isinstance(w, TextWindow)), None) or TextWindow(self)
        for p in paths or []:
            tw.open_path(p)
        if not paths and not tw.docs():
            tw.new_doc()
        tw.present()
        return tw

    def do_open(self, files, _n, _hint) -> None:
        from .curodemic_text import TEXT_SUFFIXES

        root = notes_root()
        outside: list[Path] = []
        for f in files:
            path = Path(f.get_path() or "")
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if root and path.is_file() and path.suffix.lower() in (".md", ".markdown") and inside_notes(path):
                w = self.win()
                w.present()
                w.store.load()
                note = w.store.get(path.resolve().relative_to(root.resolve()).as_posix())
                if note:
                    w.open_note(note)
            else:
                outside.append(path)
        if outside:
            self.text_window(outside)

    def waiting_check(self) -> bool:
        """Highlights made offline: one calm notification once they have waited ten minutes, then quiet until sent."""
        try:
            waiting = library.Library().waiting()
        except Exception:  # noqa: BLE001
            return True
        board = board_of(self)
        if not waiting:
            self.offline_since, self.told = 0.0, False
            board.drop("waiting")
            return True
        board.note("Highlights wait to be sent", f"{waiting} go to Curodesk once it's reached", key="waiting")
        self.offline_since = self.offline_since or time.time()
        if not self.told and time.time() - self.offline_since >= OFFLINE_NOTICE_S:
            n = Gio.Notification.new("Highlights wait to be sent")
            n.set_body(f"{waiting} go to Curodesk once it's reached")
            self.send_notification("waiting", n)
            self.told = True
        return True


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not new_enough():
        raise SystemExit(f"Notes needs libadwaita 1.7 or newer (this system has {Adw.MAJOR_VERSION}.{Adw.MINOR_VERSION}).")
    app = App()
    if argv[:1] in (["text"], ["--text"]) and not argv[1:]:  # the text window alone, in the one Notes app
        app.register(None)
        if app.get_is_remote():
            app.activate_action("text", None)
            return 0
        app.text_only = True
        return app.run([sys.argv[0]])
    if argv[:1] in (["text"], ["--text"]):
        argv = argv[1:]
    if argv[:1] == ["quick"]:
        app.register(None)
        if app.get_is_remote():
            app.activate_action("quick", None)
            return 0
        app.quick_only = True
        return app.run([sys.argv[0]])
    files = [a for a in argv if not a.startswith("-")]
    return app.run([sys.argv[0], *files])


if __name__ == "__main__":
    raise SystemExit(main())


# Kept in their own files (files stay under about 2,000 lines) and imported here last, as they use what is above: a note's tab,
# then the reader's (which knows a note's), then the Library tab and Preferences.
from .curodemic_note import NoteView  # noqa: E402,F401
from .curodemic_reader import ChooserView, CitePicker, ReaderView  # noqa: E402,F401
from .curodemic_library import LibraryView, Prefs  # noqa: E402,F401
