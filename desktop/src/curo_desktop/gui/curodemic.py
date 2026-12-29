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
from ..curodemic import bookmaker, library, pdf, reading, sources  # noqa: E402
from ..curodemic import markdown as md  # noqa: E402
from ..curodemic.store import JOURNAL, KINDS, QUICK, UNFILED, Note, Store, TooMany  # noqa: E402
from .bell import BellButton, board_of, toast_failures  # noqa: E402
from .widgets import background, esc, new_enough, status_page  # noqa: E402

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


class NoteView(View):
    kind = "note"

    def __init__(self, win: "Win", note: Note):
        super().__init__(win)
        self.note = note
        self.pending = 0
        self.dirty = False
        self.saved_digest = note.digest
        self.reading_mode = False

        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.title_entry = Gtk.Text(text=note.title, css_classes=["cd-title"])
        self.title_entry.connect("activate", lambda _e: (self.rename_to(self.title_entry.get_text()), self.editor.view.grab_focus()))
        focus = Gtk.EventControllerFocus()
        focus.connect("leave", lambda _c: self.rename_to(self.title_entry.get_text()))
        self.title_entry.add_controller(focus)
        head.append(self.title_entry)
        # the details drawn one by one under the title, each its own control, not one menu (István, 2026-12-27): the type,
        # the tags (Secretary's picker), the date, and the rest in a Details dialog
        self.meta = Gtk.Box(spacing=2, halign=Gtk.Align.START, margin_bottom=14, css_classes=["cd-meta-row"])
        head.append(self.meta)
        self.editor = Editor(self.edited, self.open_link, page=True)
        self.editor.set_header(head)
        self.reader = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR, css_classes=["cd-write"],
                                   pixels_below_lines=6, pixels_inside_wrap=3)
        text_tags(self.reader.get_buffer())
        self.links: list[tuple[int, int, str]] = []
        click = Gtk.GestureClick()
        click.connect("released", self.reader_clicked)
        self.reader.add_controller(click)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.stack.add_named(self.editor, "write")
        self.read_title = Gtk.Label(xalign=0, wrap=True, css_classes=["cd-title"], margin_bottom=14)
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=28, margin_bottom=40, margin_start=28, margin_end=28)
        page.append(self.read_title)
        page.append(self.reader)
        self.stack.add_named(Gtk.ScrolledWindow(child=Adw.Clamp(maximum_size=720, tightening_threshold=560, child=page),
                                                hscrollbar_policy=Gtk.PolicyType.NEVER), "read")
        scroll = self.stack
        self.stats = Gtk.Label(css_classes=["cd-stats"], halign=Gtk.Align.END, valign=Gtk.Align.END, margin_end=14, margin_bottom=12)
        overlay = Gtk.Overlay(child=scroll)
        overlay.add_overlay(self.stats)
        self.panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        self.split = Adw.OverlaySplitView(content=overlay, sidebar=Gtk.ScrolledWindow(child=self.panel, hscrollbar_policy=Gtk.PolicyType.NEVER),
                                          sidebar_position=Gtk.PackType.END, show_sidebar=False, min_sidebar_width=220, max_sidebar_width=280)
        self.append(self.split)
        shortcut(self, [("<Control>e", self.toggle_read), ("<Control>s", self.save_now), ("<Control><Shift>c", self.cite),
                        ("<Control>b", lambda: self.wrap("**")), ("<Control>i", lambda: self.wrap("*")),
                        ("<Control>k", lambda: self.wrap("[", "](https://)"))])
        self.editor.set_text(note.body)
        self.fill_meta()
        self.count("Saved")

    def wrap(self, left: str, right: str | None = None) -> None:
        """Markdown around the selection (Ctrl+B bold, Ctrl+I italic, Ctrl+K a link), or an empty pair with the cursor inside;
        pressing it again on a wrapped selection unwraps it."""
        if self.reading_mode:
            return
        right = left if right is None else right
        buf = self.editor.view.get_buffer()
        got = buf.get_selection_bounds()
        buf.begin_user_action()
        if got:
            a, b = got
            text = buf.get_text(a, b, True)
            if text.startswith(left) and text.endswith(right) and len(text) >= len(left) + len(right):
                new = text[len(left):len(text) - len(right)]
            else:
                new = left + text + right
            off = a.get_offset()
            buf.delete(a, b)
            buf.insert(buf.get_iter_at_offset(off), new)
            buf.select_range(buf.get_iter_at_offset(off), buf.get_iter_at_offset(off + len(new)))
        else:
            buf.insert_at_cursor(left + right)
            at = buf.get_iter_at_mark(buf.get_insert())
            at.backward_chars(len(right))
            buf.place_cursor(at)
        buf.end_user_action()

    @property
    def key(self) -> str:
        return "note:" + self.note.rel

    @property
    def title(self) -> str:
        return self.note.title

    @property
    def subtitle(self) -> str:
        return self.note.folder

    # saving

    def edited(self) -> None:
        self.dirty = True
        if self.stats.get_label().endswith("Saved"):  # the word count waits for the save: counting a long note every key was slow
            self.stats.set_label(self.stats.get_label().rsplit("·", 1)[0] + "· Saving…")
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(SAVE_AFTER_MS, self._save_tick)

    def _save_tick(self) -> bool:
        self.pending = 0
        self.save_now()
        return False

    def count(self, state: str) -> None:
        words = len(re.findall(r"\w+", md.split(self.editor.text())[1]))
        self.stats.set_label(f"{words} words · {state}")

    def cite(self) -> None:
        """Insert Citation…: a source from sources.bib, or a Library entry (added to sources.bib), as [@handle, page] at the cursor."""
        if self.win.store is not None:
            CitePicker(self).present(self.get_root())

    def put_citation(self, text: str) -> None:
        b = self.editor.buffer
        b.insert_at_cursor(text)
        self.editor.view.grab_focus()

    def save_now(self) -> None:
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = 0
        if not self.dirty:
            return
        try:
            self.note = self.win.store.save(self.note, body=self.editor.text())
            self.saved_digest = self.note.digest
            self.dirty = False
            self.count("Saved")
            self.win.saved_note()
            if self.split.get_show_sidebar():
                self.fill_panel()
        except OSError as exc:
            self.count("Not saved")
            self.win.toast(f"Not saved: {exc.strerror or exc}")

    def leaving(self) -> None:
        self.save_now()

    def disk_changed(self, fresh: Note) -> None:
        """The file changed outside: taken in when nothing waits to be saved here; else ours wins at the next save and theirs
        is kept in the Bin (Store.save)."""
        if self.dirty or fresh.digest == self.saved_digest:
            return
        self.note = fresh
        self.saved_digest = fresh.digest
        self.editor.set_text(fresh.body)
        self.fill_meta()
        if self.reading_mode:
            self.render()

    # the quiet details line and its popover

    def fill_meta(self) -> None:
        n = self.note
        while (c := self.meta.get_first_child()) is not None:
            self.meta.remove(c)
        kinds = [(k, lambda k=k: self.set_meta("type", k)) for k in KINDS] + \
            [("Other…", self.kind_other), ("None", lambda: self.set_meta("type", ""))]
        self.meta.append(Gtk.MenuButton(label=n.kind or "Note", popover=popover_list(kinds), css_classes=["flat", "cd-meta"],
                                        tooltip_text="Type"))
        tags = TagPicker(self.win, n.tags, lambda tags: self.set_meta("tags", tags)).button
        tags.add_css_class("cd-meta")
        tags.set_tooltip_text("Tags")
        self.meta.append(tags)
        self.meta.append(Gtk.Label(label=when(n.mtime), css_classes=["cd-meta", "cd-dim"], tooltip_text=str(n.meta.get("created") or "")[:10]))
        more = Gtk.Button(icon_name="view-more-horizontal-symbolic", css_classes=["flat", "cd-meta"], tooltip_text="Details")
        more.connect("clicked", lambda _b: self.details_dialog())
        self.meta.append(more)

    def meta_text(self) -> str:
        n = self.note
        return "  ·  ".join([n.kind or "Note"] + [f"#{t}" for t in n.tags] + [when(n.mtime)])

    def details_dialog(self) -> None:
        """The note's other details, in a dialog: when it was made, its own properties, and adding one."""
        n = self.note
        dialog = Adw.Dialog(title="Details", content_width=420)
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], valign=Gtk.Align.START,
                         margin_top=12, margin_bottom=18, margin_start=18, margin_end=18)

        def row(title: str, child: Gtk.Widget) -> None:
            r = Adw.ActionRow(title=title)
            child.set_valign(Gtk.Align.CENTER)
            r.add_suffix(child)
            lb.append(r)

        row("File", Gtk.Label(label=n.rel, css_classes=["cd-dim"], ellipsize=Pango.EllipsizeMode.START, max_width_chars=28))
        made = str(n.meta.get("created") or "")[:10]
        if made:
            row("Made", Gtk.Label(label=made, css_classes=["cd-dim"]))
        for k, v in n.properties.items():
            if k in ("chapters", "book"):
                continue
            shown = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
            b = Gtk.Button(label=shown[:30] or "—", css_classes=["flat"])
            b.connect("clicked", lambda _b, k=k, v=shown: (dialog.close(), ask_text(self.win, k, "Save", lambda val, k=k: self.set_meta(k, val), v)))
            row(k, b)
        plus = Gtk.Button(icon_name="list-add-symbolic", css_classes=["flat"])
        plus.connect("clicked", lambda _b: (dialog.close(), self.add_property()))
        row("Add a Property", plus)
        tv = Adw.ToolbarView(content=lb)
        tv.add_top_bar(Adw.HeaderBar())
        dialog.set_child(tv)
        dialog.present(self.get_root())

    def kind_other(self) -> None:
        ask_text(self.win, "Type", "Save", lambda k: self.set_meta("type", k), self.note.kind)

    def add_property(self) -> None:
        def got(text: str) -> None:
            key, _, value = text.partition(":")
            key = re.sub(r"[^A-Za-z0-9_ .-]", "", key).strip()
            if key and key.lower() not in md.RESERVED:
                self.set_meta(key, value.strip() or "yes")

        ask_text(self.win, "Add a Property", "Add", got, hint="name: value")

    def set_meta(self, key: str, value: Any) -> None:
        self.save_now()
        self.note = self.win.store.set_meta(self.note, key, value)
        self.saved_digest = self.note.digest
        self.fill_meta()
        self.win.changed()

    def move_to(self, folder: str) -> None:
        self.save_now()
        self.note = self.win.store.move(self.note, folder)
        self.saved_digest = self.note.digest
        self.fill_meta()
        self.retitle()
        self.win.changed()

    # reading without marks: citations become endnotes in the chosen style

    def toggle_read(self) -> None:
        if not on("reading"):
            return
        self.save_now()
        self.reading_mode = not self.reading_mode
        if self.reading_mode:
            self.read_title.set_label(self.title_entry.get_text())
            self.render()
        self.stack.set_visible_child_name("read" if self.reading_mode else "write")
        (self.reader if self.reading_mode else self.editor.view).grab_focus()

    def render(self) -> None:
        b = self.reader.get_buffer()
        b.set_text("")
        self.links = []
        got = reading.render(self.editor.text(), sources.load(self.win.store.root), self.win.style())
        for run in got.runs:
            start = b.get_end_iter().get_offset()
            if run.tags:
                b.insert_with_tags_by_name(b.get_end_iter(), run.text, *run.tags)
            else:
                b.insert(b.get_end_iter(), run.text)
            if run.link:
                self.links.append((start, b.get_end_iter().get_offset(), run.link))
        if got.endnotes:
            b.insert_with_tags_by_name(b.get_end_iter(), "\nNotes\n", "notes-head")
            for i, text in enumerate(got.endnotes, 1):
                start = b.get_end_iter().get_offset()
                b.insert_markup(b.get_end_iter(), f"{i}. {text}\n", -1)
                b.apply_tag_by_name("endnote", b.get_iter_at_offset(start), b.get_end_iter())

    def reader_clicked(self, _g, _n, x: float, y: float) -> None:
        if self.reader.get_buffer().get_has_selection():
            return
        bx, by = self.reader.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(x), int(y))
        ok, it = self.reader.get_iter_at_location(bx, by)
        if not ok:
            return
        for a, z, target in self.links:
            if a <= it.get_offset() < z:
                if re.match(r"^[a-z]+://", target):
                    Gtk.UriLauncher(uri=target).launch(self.get_root(), None, None, None)
                else:
                    self.open_link(target)
                return

    # the outline panel

    def toggle_panel(self) -> None:
        if not on("panel"):
            return
        show = not self.split.get_show_sidebar()
        if show:
            self.fill_panel()
        self.split.set_show_sidebar(show)

    def panel_button(self, label: str, fn: Callable[[], None], indent: int = 0) -> Gtk.Button:
        b = Gtk.Button(label=label, css_classes=["flat", "cd-panel-item"], margin_start=indent)
        b.get_child().set_xalign(0)
        b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
        b.connect("clicked", lambda _b: fn())
        return b

    def fill_panel(self) -> None:
        while (c := self.panel.get_first_child()) is not None:
            self.panel.remove(c)
        body = self.editor.text()
        heads = md.outline(body)
        if heads:
            self.panel.append(Gtk.Label(label="Outline", xalign=0, css_classes=["cd-panel-head"]))
            low = min(h[0] for h in heads)
            for level, text, offset in heads:
                self.panel.append(self.panel_button(re.sub(r"[*_`]", "", text), lambda o=offset: self.editor.scroll_to(o), (level - low) * 14))
        links = md.links(body)
        if links:
            self.panel.append(Gtk.Label(label="Links", xalign=0, css_classes=["cd-panel-head"]))
            for name in links:
                self.panel.append(self.panel_button(f"→ {name}", lambda n=name: self.open_link(n)))
        back = self.win.store.backlinks(self.note)
        if back:
            self.panel.append(Gtk.Label(label="Linked here", xalign=0, css_classes=["cd-panel-head"]))
            for n in back:
                self.panel.append(self.panel_button(f"← {n.title}", lambda n=n: self.win.open_note(n)))
        cites = md.citations(body)
        if cites:
            known = sources.load(self.win.store.root)
            self.panel.append(Gtk.Label(label="Sources", xalign=0, css_classes=["cd-panel-head"]))
            for h in cites:
                title = (known.get(h) or {}).get("title") or h
                self.panel.append(Gtk.Label(label=title, xalign=0, margin_start=10, wrap=True, selectable=True, tooltip_text=f"@{h}"))

    # actions

    def open_link(self, name: str) -> None:
        self.save_now()
        there = self.win.store.by_title(name)
        if there is None:  # a link to a note not written yet makes it, beside this one
            there = self.win.store.create(name, self.note.folder or UNFILED)
            self.win.changed()
        self.win.open_note(there)

    def rename_to(self, title: str, sure: bool = False) -> None:
        title = " ".join(title.split())
        if not title or title == self.note.title:
            self.title_entry.set_text(self.note.title)
            return
        self.save_now()
        try:
            self.note = self.win.store.rename(self.note, title, sure=sure)
        except TooMany as err:
            ask_many(self.win, err, "Rename", lambda: self.rename_to(title, sure=True))
            return
        except OSError as exc:
            self.win.toast(f"Not renamed: {exc.strerror or exc}")
            return
        self.saved_digest = self.note.digest
        self.title_entry.set_text(self.note.title)
        self.retitle()
        self.win.changed()

    def remove(self) -> None:
        self.dirty = False
        self.win.store.remove(self.note)
        self.win.toast(f"{self.note.title} is in the Curodesk Bin")
        self.win.changed()
        self.win.close_view(self)


class ReaderView(View):
    """A book or article read here, a chapter at a time, in the desktop's font (or Literata) on the system's light or dark (or light, sepia, dark from
    the Aa menu). A selection offers highlight colours, a note, To Note and Copy; highlights are marked in the text, listed in
    the side panel, and can be dragged into a note."""

    kind = "book"

    def __init__(self, win: "Win", item: dict[str, Any]):
        super().__init__(win)
        self.item, self.uid = item, item["uid"]
        self.sections: list[dict[str, Any]] = []
        self.pages = False
        self.n = 0
        self.place_tick = 0
        top = Gtk.Box(spacing=4, css_classes=["cd-reader-bar"])
        self.contents = Gtk.MenuButton(icon_name="view-list-symbolic", tooltip_text="Contents", css_classes=["flat"])
        top.append(self.contents)
        self.where = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END, css_classes=["cd-dim"])
        top.append(self.where)
        aa = Gtk.MenuButton(label="Aa", tooltip_text="Text and Background", css_classes=["flat"])
        aa.set_popover(self.look_menu())
        top.append(aa)
        self.marks_button = Gtk.ToggleButton(icon_name="starred-symbolic", tooltip_text="Highlights", css_classes=["flat"],
                                             visible=on("highlights"))
        top.append(self.marks_button)
        self.append(top)
        self.buffer = Gtk.TextBuffer()
        for colour, rgba in HL.items():
            self.buffer.create_tag("hl-" + colour, background=rgba)
        self.view = Gtk.TextView(buffer=self.buffer, editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                 css_classes=["cd-reader"], top_margin=28, bottom_margin=48, left_margin=12, right_margin=12,
                                 pixels_below_lines=9, pixels_inside_wrap=2)
        self.buffer.connect("notify::has-selection", self.selection)
        self.page_scroll = Gtk.ScrolledWindow(child=Adw.Clamp(maximum_size=700, child=self.view), hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.stack = Gtk.Stack(vexpand=True)
        self.stack.add_named(self.page_scroll, "text")
        self.stack.add_named(Adw.Spinner(), "wait")
        self.status_holder = Gtk.Box()
        self.stack.add_named(self.status_holder, "status")
        nav = Gtk.Box(spacing=8, css_classes=["cd-reader-bar"], margin_start=6, margin_end=6)
        self.prev = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Previous Chapter", css_classes=["flat"])
        self.next = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Next Chapter", css_classes=["flat"])
        self.prev.connect("clicked", lambda _b: self.show(self.n - 1))
        self.next.connect("clicked", lambda _b: self.show(self.n + 1))
        self.progress = Gtk.Scale(hexpand=True, draw_value=False, adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=1))
        self.progress.connect("change-value", lambda _s, _t, v: (self.show(int(round(v))), True)[1])
        self.percent = Gtk.Label(css_classes=["cd-dim"], width_chars=4)
        for w in (self.prev, self.progress, self.percent, self.next):
            nav.append(w)
        self.main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.main.append(self.stack)
        self.main.append(nav)
        self.marks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        split = Adw.OverlaySplitView(content=self.main, sidebar=Gtk.ScrolledWindow(child=self.marks, hscrollbar_policy=Gtk.PolicyType.NEVER),
                                     sidebar_position=Gtk.PackType.END, min_sidebar_width=240, max_sidebar_width=300, show_sidebar=False)
        self.marks_button.bind_property("active", split, "show-sidebar", BOTH)
        self.append(split)
        self.reading: dict[str, Any] = {"highlights": []}
        self.popup = self.make_popup()
        self.theme(config.load().curodemic_theme)
        self.stack.set_visible_child_name("wait")
        background(lambda: (self.win.library.contents(self.uid), self.win.library.reading(self.uid)), self.loaded)

    @property
    def key(self) -> str:
        return "book:" + self.uid

    @property
    def title(self) -> str:
        return self.item.get("title") or "Untitled"

    @property
    def subtitle(self) -> str:
        return self.sections[self.n].get("title", "") if self.sections else ""

    def toggle_panel(self) -> None:
        self.marks_button.set_active(not self.marks_button.get_active())

    # the Aa menu: size and background

    def look_menu(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        size = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        for icon, step in (("zoom-out-symbolic", -1), ("zoom-in-symbolic", 1)):
            b = Gtk.Button(icon_name=icon, css_classes=["circular"])
            b.connect("clicked", lambda _b, s=step: self.win.resize_text(s))
            size.append(b)
        box.append(size)
        themes = Gtk.Box(spacing=6, homogeneous=True, css_classes=["linked"])
        first = None
        for key, label in (("system", "System"), ("light", "Light"), ("sepia", "Sepia"), ("dark", "Dark")):
            t = Gtk.ToggleButton(label=label, active=(config.load().curodemic_theme or "system") == key)
            if first is None:
                first = t
            else:
                t.set_group(first)
            t.connect("toggled", lambda b, k=key: b.get_active() and self.set_theme(k))
            themes.append(t)
        box.append(themes)
        fonts = Gtk.Box(spacing=6, homogeneous=True, css_classes=["linked"])
        first = None
        for key, label in (("system", "System Font"), ("literata", "Literata")):
            t = Gtk.ToggleButton(label=label, active=(config.load().curodemic_reader_font or "system") == key)
            if first is None:
                first = t
            else:
                t.set_group(first)
            t.connect("toggled", lambda b, k=key: b.get_active() and self.set_font(k))
            fonts.append(t)
        box.append(fonts)
        pop.set_child(box)
        return pop

    def set_font(self, key: str) -> None:
        cfg = config.load()
        cfg.curodemic_reader_font = key
        config.save(cfg)
        self.win.get_application().restyle()

    def set_theme(self, key: str) -> None:
        cfg = config.load()
        cfg.curodemic_theme = key
        config.save(cfg)
        for v in self.win.views():
            if isinstance(v, ReaderView):
                v.theme(key)

    def theme(self, key: str) -> None:
        """System follows libadwaita's light or dark; the others are fixed backgrounds."""
        for k in ("light", "sepia", "dark"):
            self.main.remove_css_class(f"cd-theme-{k}")
            self.view.remove_css_class(f"cd-theme-{k}")
        if key in ("light", "sepia", "dark"):
            self.main.add_css_class(f"cd-theme-{key}")
            self.view.add_css_class(f"cd-theme-{key}")

    # loading

    def say(self, icon: str, title: str) -> None:
        while (c := self.status_holder.get_first_child()) is not None:
            self.status_holder.remove(c)
        page = status_page(icon, title, "")
        page.set_hexpand(True)
        self.status_holder.append(page)
        self.stack.set_visible_child_name("status")

    def loaded(self, got, err) -> None:
        if err is not None:
            if isinstance(err, library.NotConnected):
                self.say("network-offline-symbolic", "Not Connected")
            elif isinstance(err, library.Offline):
                self.say("network-offline-symbolic", "Server Not Reached")
            else:
                self.say("dialog-warning-symbolic", str(err)[:80] or "Can't Read This")
            return
        contents, self.reading = got
        self.pages = contents.get("kind") == "pages"
        if self.pages:
            self.sections = [{"section": i, "title": f"p. {i + 1}"} for i in range(int(contents.get("sections") or 0))]
        else:
            self.sections = list(contents.get("items") or [])
        if not self.sections:
            self.say("accessories-dictionary-symbolic", "Nothing to Read")
            return
        self.contents.set_popover(popover_list([(s.get("title") or f"Section {s['section'] + 1}", lambda i=i: self.show(i))
                                                for i, s in enumerate(self.sections[:400])]))
        self.progress.get_adjustment().set_upper(max(1, len(self.sections) - 1))
        self.fill_marks()
        place = (self.reading.get("position") or {}).get("fraction") or 0
        self.show(self.section_at(float(place)), at=float(place))
        self.page_scroll.get_vadjustment().connect("value-changed", lambda *_: self.moved())

    def weights(self) -> list[float]:
        """How long each section is (its passages, where known), so a fraction means the same in every reader."""
        return [float(s.get("passages") or 1) for s in self.sections]

    def section_at(self, fraction: float) -> int:
        w = self.weights()
        goal, run = fraction * sum(w), 0.0
        for i, x in enumerate(w):
            if run + x > goal:
                return i
            run += x
        return max(0, len(w) - 1)

    def fraction(self) -> float:
        w = self.weights()
        adj = self.page_scroll.get_vadjustment()
        span = adj.get_upper() - adj.get_page_size()
        within = adj.get_value() / span if span > 0 else 0.0
        return (sum(w[:self.n]) + within * w[self.n]) / (sum(w) or 1)

    def moved(self) -> None:
        if self.stack.get_visible_child_name() != "text":
            return
        if self.place_tick:
            GLib.source_remove(self.place_tick)
        self.place_tick = GLib.timeout_add_seconds(4, self.send_place)

    def send_place(self) -> bool:
        self.place_tick = 0
        if self.sections:
            frac = self.fraction()
            background(lambda: self.win.library.place(self.uid, frac))
        return False

    def leaving(self) -> None:
        if self.place_tick:
            GLib.source_remove(self.place_tick)
            self.send_place()

    def show(self, i: int, at: float | None = None) -> None:
        if not self.sections:
            return
        self.resume = None
        if at is not None:  # opened at the place read last, maybe partway into the section
            w = self.weights()
            j = max(0, min(len(self.sections) - 1, i))
            self.resume = max(0.0, min(1.0, (at * sum(w) - sum(w[:j])) / (w[j] or 1)))
        self.n = max(0, min(len(self.sections) - 1, i))
        self.prev.set_sensitive(self.n > 0)
        self.next.set_sensitive(self.n < len(self.sections) - 1)
        self.progress.set_value(self.n)
        self.percent.set_label(f"{round(100 * (self.n + 1) / len(self.sections))}%")
        s = self.sections[self.n]
        self.where.set_label(s.get("title") or "")
        self.retitle()
        self.stack.set_visible_child_name("wait")
        background(lambda: self.win.library.section(self.uid, s["section"]), self.got_text)

    def got_text(self, text, err) -> None:
        if err is not None:
            self.say("network-offline-symbolic", "Server Not Reached" if isinstance(err, library.Offline) else str(err)[:80])
            return
        self.buffer.set_text(text or "")
        self.paint()
        self.stack.set_visible_child_name("text")
        adj = self.page_scroll.get_vadjustment()
        adj.set_value(0)
        resume = getattr(self, "resume", None)
        if resume:
            GLib.timeout_add(80, lambda: (adj.set_value(resume * max(0, adj.get_upper() - adj.get_page_size())), False)[1])
        self.moved()

    def paint(self) -> None:
        for colour in HL:
            self.buffer.remove_tag_by_name("hl-" + colour, self.buffer.get_start_iter(), self.buffer.get_end_iter())
        text = self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), True)
        sec = self.sections[self.n]["section"] if self.sections else None
        for h in self.reading.get("highlights") or []:
            if h.get("section") not in (None, sec):
                continue
            q = (h.get("quote") or "").strip()
            at = text.find(q) if q else -1
            if at >= 0:
                colour = h.get("color") if h.get("color") in HL else "yellow"
                self.buffer.apply_tag_by_name("hl-" + colour, self.buffer.get_iter_at_offset(at), self.buffer.get_iter_at_offset(at + len(q)))

    def page_of(self, section: Any) -> str:
        """The page a citation names: known for a PDF; a chapter of an EPUB has none."""
        return str(int(section) + 1) if self.pages and section is not None else ""

    def fill_marks(self) -> None:
        while (c := self.marks.get_first_child()) is not None:
            self.marks.remove(c)
        hs = self.reading.get("highlights") or []
        for h in hs:
            colour = h.get("color") if h.get("color") in HL else "yellow"
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, css_classes=["cd-mark", colour])
            box.append(Gtk.Label(label=(h.get("quote") or "")[:240], xalign=0, wrap=True, css_classes=["cd-mark-quote"]))
            if h.get("note"):
                box.append(Gtk.Label(label=h["note"], xalign=0, wrap=True, css_classes=["cd-dim"]))
            sec = h.get("section")
            if sec is not None and 0 <= int(sec) < len(self.sections):
                box.append(Gtk.Label(label=self.sections[int(sec)].get("title") or "", xalign=0, css_classes=["cd-date"]))
            click = Gtk.GestureClick()
            click.connect("released", lambda *_a, h=h: self.go_to(h))
            box.add_controller(click)
            drag = Gtk.DragSource(actions=Gdk.DragAction.COPY)  # dropped in a note: the quote with its citation
            drag.connect("prepare", lambda _s, _x, _y, h=h: Gdk.ContentProvider.new_for_value(
                self.cited(h.get("quote") or "", self.page_of(h.get("section")))))
            box.add_controller(drag)
            self.marks.append(box)
        note = self.win.store.by_title(f"Highlights: {self.title}") if self.win.store else None
        if note is not None:
            b = Gtk.Button(label="Open Highlights Note", halign=Gtk.Align.CENTER, css_classes=["pill"])
            b.connect("clicked", lambda _b: self.win.open_note(note))
            self.marks.append(b)
        if not hs and note is None:
            self.marks.append(status_page("starred-symbolic", "No Highlights", ""))

    def go_to(self, h: dict[str, Any]) -> None:
        sec = h.get("section")
        idx = next((i for i, s in enumerate(self.sections) if s.get("section") == sec), None)
        if idx is not None and idx != self.n:
            self.show(idx)

    # the selection

    def make_popup(self) -> Gtk.Popover:
        pop = Gtk.Popover(has_arrow=False, autohide=False, position=Gtk.PositionType.TOP)
        box = Gtk.Box(spacing=4, css_classes=["cd-popup"])
        for colour in HL:
            b = Gtk.Button(css_classes=["cd-dot", colour], tooltip_text=f"Highlight ({colour.title()})", valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, c=colour: (pop.popdown(), self.mark(colour=c)))
            box.append(b)
        for label, fn in (("Note", self.mark_with_note), ("To Note", self.to_note), ("Copy", self.copy)):
            b = Gtk.Button(label=label, css_classes=["flat"])
            b.connect("clicked", lambda _b, f=fn: (pop.popdown(), f()))
            box.append(b)
        pop.set_child(box)
        pop.set_parent(self.view)
        return pop

    def selected(self) -> str:
        got = self.buffer.get_selection_bounds()
        return self.buffer.get_text(got[0], got[1], True).strip() if got else ""

    def selection(self, *_a) -> bool:
        got = self.buffer.get_selection_bounds()
        if not got:
            self.popup.popdown()
            return False
        if button_held(self.view):  # the popup waits for the drag to end: shown at the first letter, it took the mouse and
            if not getattr(self, "waiting_pick", 0):  # a selection could not go past one line (István, 2026-12-27)
                self.waiting_pick = GLib.timeout_add(120, self.picked_up)
            return False
        rect = self.view.get_iter_location(got[0])
        x, y = self.view.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, rect.x, rect.y)
        r = Gdk.Rectangle()
        r.x, r.y, r.width, r.height = x, y, max(rect.width, 1), rect.height
        self.popup.set_pointing_to(r)
        self.popup.popup()
        return False

    def picked_up(self) -> bool:
        if button_held(self.view):
            return True
        self.waiting_pick = 0
        self.selection()
        return False

    def mark(self, note: str = "", colour: str = "yellow") -> None:
        quote = self.selected()
        if not quote:
            return
        sec = self.sections[self.n]["section"] if self.sections else None
        try:
            h = self.win.library.highlight(self.uid, quote, sec, note, colour)
        except LookupError as exc:
            self.win.toast(str(exc)[:120])
            return
        self.reading.setdefault("highlights", []).append(h)
        self.paint()
        self.fill_marks()

    def mark_with_note(self) -> None:
        if self.selected():
            ask_text(self.win, "Note", "Highlight", lambda t: self.mark(t))

    def cited(self, quote: str, page: str) -> str:
        """A passage with its citation; the book's source is found or added in sources.bib (canon 6.4)."""
        if self.win.store is None:
            return quote
        try:
            handle, _src = sources.for_item(self.win.store.root, self.item)
        except OSError:
            return sources.quote(quote, "", "").rsplit(" [@", 1)[0]
        return sources.quote(quote, handle, page)

    def to_note(self) -> None:
        """The passage goes to the note in the other half of this tab, at its cursor; with no note beside it, to the book's
        reading note."""
        quote = self.selected()
        if not quote or self.win.store is None:
            return
        text = self.cited(quote, self.page_of(self.sections[self.n]["section"] if self.sections else None))
        ws = self.workspace()
        other = ws.other(self) if ws else None
        if isinstance(other, NoteView):
            other.editor.insert_block(text)
            return
        note = self.win.reading_note(self.item)
        body = note.body.rstrip("\n") + ("\n\n" if note.body.strip() else "") + text + "\n"
        self.win.store.save(note, body=body)
        self.win.toast(f"Added to {note.title}")
        self.win.changed()

    def copy(self) -> None:
        self.get_clipboard().set(self.selected())


class CitePicker(Adw.Dialog):
    """Insert Citation: type to find a source (title, author, year or handle), a page if wanted, Enter or a click puts it in.
    Sources come from sources.bib first, then Library entries not cited yet; picking one of those adds it to sources.bib."""

    def __init__(self, view: "NoteView"):
        super().__init__(title="Insert Citation", content_width=520, content_height=520)
        self.view = view
        self.root = view.win.store.root
        self.known = sources.load(self.root)
        self.items = self.library_items()
        head = Adw.HeaderBar()
        self.search = Gtk.SearchEntry(placeholder_text="Title, author, year or handle", hexpand=True)
        self.page = Gtk.Entry(placeholder_text="Page", width_chars=6, max_width_chars=8)
        bar = Gtk.Box(spacing=6, margin_start=12, margin_end=12, margin_top=6, margin_bottom=6)
        bar.append(self.search)
        bar.append(self.page)
        self.list = Gtk.ListBox(css_classes=["navigation-sidebar"], selection_mode=Gtk.SelectionMode.BROWSE)
        self.list.connect("row-activated", lambda _l, r: self.pick(r))
        tv = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=self.list, vexpand=True))
        tv.add_top_bar(head)
        tv.add_top_bar(bar)
        self.set_child(tv)
        self.search.connect("search-changed", lambda _e: self.fill())
        self.search.connect("activate", lambda _e: self.pick(self.list.get_selected_row() or self.list.get_row_at_index(0)))
        self.page.connect("activate", lambda _e: self.pick(self.list.get_selected_row() or self.list.get_row_at_index(0)))
        self.fill()
        self.search.grab_focus()

    @staticmethod
    def library_items() -> list[dict[str, Any]]:
        from ..curoread import shelf

        kept = (library._read(shelf.KEPT) or {}).get("items") or []
        theirs = [i for i in kept if shelf.type_of(i.get("type")) in ("book", "article")]
        return [*(library._read("items.json") or []), *theirs]

    def fill(self) -> None:
        self.list.remove_all()
        for kind, value, text in sources.find(self.known, self.items, self.search.get_text()):
            r = Gtk.ListBoxRow()
            box = Gtk.Box(spacing=10, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
            box.append(Gtk.Image(icon_name="x-office-address-book-symbolic" if kind == "source" else "list-add-symbolic"))
            box.append(Gtk.Label(label=text, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END))
            r.set_child(box)
            r.pick = (kind, value)
            self.list.append(r)
        first = self.list.get_row_at_index(0)
        if first is not None:
            self.list.select_row(first)

    def pick(self, row: Gtk.ListBoxRow | None) -> None:
        if row is None:
            return
        kind, value = row.pick
        handle = value if kind == "source" else sources.for_item(self.root, value)[0]
        self.view.put_citation(sources.citation(handle, self.page.get_text().strip()))
        self.close()


class ChooserView(View):
    """The empty half of a split tab, or a new tab: what to put there."""

    kind = "chooser"

    def __init__(self, win: "Win"):
        super().__init__(win)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=24, margin_bottom=24, margin_start=18, margin_end=18)
        for title, rows in win.choices():
            if not rows:
                continue
            group = Adw.PreferencesGroup(title=title)
            for label, icon, make in rows:
                r = Adw.ActionRow(title=esc(label), activatable=True)
                r.add_prefix(Gtk.Image(icon_name=icon))
                r.connect("activated", lambda _r, m=make: self.workspace().replace(self, m()))
                group.add(r)
            box.append(group)
        if box.get_first_child() is None:
            box.append(status_page("view-dual-symbolic", "Nothing Open", ""))
        self.append(Gtk.ScrolledWindow(child=Adw.Clamp(maximum_size=520, child=box), vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))

    @property
    def key(self) -> str:
        return f"chooser:{id(self)}"

    @property
    def title(self) -> str:
        return "Open…"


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


class LibraryView(View):
    """The first tab: the place picked in the sidebar. Notes as a calm list (a folder's subfolders as tabs above it); books and
    articles as covers with how far you have read, or as a list."""

    kind = "library"

    def __init__(self, win: Win):
        super().__init__(win)
        self.query = ""
        # a calm top (István, 2026-12-27): the place is the window's title, the search a wide field in the middle
        top = Gtk.Box(spacing=6, margin_top=10, margin_start=18, margin_end=18, margin_bottom=4)
        self.heading = Gtk.Label(xalign=0, visible=False)
        self.heading.connect("notify::label", lambda *_a: self.headed())
        top.append(self.heading)
        top.append(Gtk.Box(width_request=34))  # balances the sort button, so the search sits in the middle
        self.search = Gtk.SearchEntry(placeholder_text="Search Notes", width_chars=8)
        self.search.connect("search-changed", lambda e: self.searched(e.get_text()))
        top.append(Adw.Clamp(maximum_size=460, hexpand=True, child=self.search))
        sort = Gio.Menu()
        for key, label in (("changed", "Last Changed"), ("name", "Name"), ("created", "Date Made")):
            sort.append(label, f"win.sort::{key}")
        self.sort_button = Gtk.MenuButton(icon_name="view-sort-descending-symbolic", menu_model=sort, tooltip_text="Sort", css_classes=["flat"])
        top.append(self.sort_button)
        self.grid_button = Gtk.ToggleButton(icon_name="view-grid-symbolic", tooltip_text="Covers", css_classes=["flat"],
                                            active=config.load().curodemic_grid)
        self.grid_button.connect("toggled", self.grid_toggled)
        top.append(self.grid_button)
        self.append(top)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        self.append(self.body)

    def headed(self) -> None:
        name = self.heading.get_label()
        self.search.set_placeholder_text(f"Search in {name}" if name and name != "Search" else "Search Notes")
        if self.win.__dict__.get("head_title") is not None:
            self.win.sync_header()

    @property
    def key(self) -> str:
        return "library"

    @property
    def title(self) -> str:
        return "Library"

    def grid_toggled(self, b: Gtk.ToggleButton) -> None:
        cfg = config.load()
        cfg.curodemic_grid = b.get_active()
        config.save(cfg)
        self.refresh()

    def searched(self, text: str) -> None:
        if text.strip() != self.query:
            self.query = text.strip()
            self.refresh()

    def rows(self) -> list[Gtk.Widget]:
        """Every row and button now shown (for tests)."""
        def walk(w: Gtk.Widget) -> list[Gtk.Widget]:
            out, c = [w], w.get_first_child()
            while c is not None:
                out += walk(c)
                c = c.get_next_sibling()
            return out

        return walk(self.body)

    def refresh(self) -> None:
        while (c := self.body.get_first_child()) is not None:
            self.body.remove(c)
        win, s = self.win, self.win.store
        kind, value = win.place
        self.grid_button.set_visible(kind in ("books", "articles") and not self.query)
        self.sort_button.set_visible(kind not in ("books", "articles") or bool(self.query))
        if s is None:
            self.heading.set_label("")
            self.body.append(status_page("folder-documents-symbolic", "No Notes Folder", "", "Choose Folder…", win.choose_folder))
            return
        if not s.root.is_dir():
            self.heading.set_label("")
            self.body.append(status_page("folder-documents-symbolic", "Notes Folder Missing", "", "Choose Folder…", win.choose_folder))
            return
        if self.query:
            self.heading.set_label("Search")
            self.show_notes(s.search(self.query), ("search", "No Results"))
            return
        if kind in ("books", "articles"):
            self.heading.set_label("Books" if kind == "books" else "Articles")
            self.show_library(kind)
            return
        if kind == "space":
            self.heading.set_label(value)
            self.show_notes(s.in_space(value, win.tag_space()), ("space", "No Notes"), new=lambda: win.new_note())
            return
        if kind == "tag":
            self.heading.set_label(f"#{value}")
            self.show_notes(s.tagged(value), ("tag", "No Notes"))
            return
        if kind == "highlights":
            self.heading.set_label("Highlights")
            self.show_notes(s.highlight_notes(), ("highlights", "No Highlights"))
            return
        if kind == "unfiled":
            self.heading.set_label("Unfiled")
            self.show_notes(s.without_space(win.tag_space(), (QUICK, JOURNAL)), ("unfiled", "No Notes"), new=lambda: win.new_note(UNFILED))
            return
        self.heading.set_label({"quick": "Quick Notes", "journal": "Journal"}.get(kind, value or "Notes"))
        folder = value + ("/" + win.sub if win.sub else "")
        book = bookmaker.book_in(s, folder) if on("bookmaker") else None
        if book is not None:
            self.show_book(book)
            return
        new = (lambda: win.open_note(s.journal())) if kind == "journal" else (lambda: win.new_note(folder))
        self.show_notes(s.in_folder(folder), (kind, "No Notes"), new=new)

    def scrolled(self, child: Gtk.Widget, width: int = 820) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=12, margin_bottom=28, margin_start=18, margin_end=18)
        box.append(child)
        return Gtk.ScrolledWindow(child=Adw.Clamp(maximum_size=width, child=box), vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)

    def note_row(self, n: Note) -> Gtk.Widget:
        r = Adw.ActionRow(title=esc(n.title), subtitle=esc(md.excerpt(n.body)), activatable=True, subtitle_lines=1)
        if n.tags:  # its tags as Secretary shows them: each icon in its colour, a dot when it has none
            marks = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)
            looks = self.win.tag_looks()
            for tag in n.tags[:3]:
                m = self.win.mark(looks.get(tag.lower(), {"name": tag}), "", False)
                m.set_tooltip_text(tag)
                marks.append(m)
            r.add_suffix(marks)
        if n.kind:
            r.add_suffix(Gtk.Label(label=n.kind, css_classes=["cd-dim"], valign=Gtk.Align.CENTER))
        r.add_suffix(Gtk.Label(label=when(n.mtime), css_classes=["cd-date"], valign=Gtk.Align.CENTER))
        r.connect("activated", lambda _r, n=n: self.win.open_note(n))
        return r

    def show_notes(self, notes: list[Note], empty: tuple[str, str], new: Callable[[], None] | None = None) -> None:
        if not notes:
            self.body.append(status_page(PLACE_ICONS.get(empty[0], "folder-symbolic"), empty[1], "", "New Note" if new else "", new))
            return
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], valign=Gtk.Align.START)
        for n in Store.sort(notes, config.load().curodemic_sort)[:2000]:
            lb.append(self.note_row(n))
        self.body.append(self.scrolled(lb))

    def show_library(self, kind: str) -> None:
        holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        holder.append(Adw.Spinner(vexpand=True))
        self.body.append(holder)
        place = self.win.place
        grid = config.load().curodemic_grid
        run = self.win.board.start("Loading books" if kind == "books" else "Loading articles", key="library")

        def work():
            items, fresh = self.win.library.items(kind)
            links: Any = []
            if kind == "articles":
                try:
                    links = self.win.library.links()[0]
                except library.ConnectAgain:
                    links = None  # paired before saved links were allowed
                except library.Offline:
                    links = []
            if items and not config.load().curodemic_style and fresh:
                self.win.library.style(items[0]["uid"])  # the server's citation style, kept for endnotes offline
            return items, fresh, links

        def done(got, err) -> None:
            if err is not None:
                run.fail("Not connected" if isinstance(err, library.NotConnected) else "Server not reached")
            else:
                run.finish()
                if got[1]:
                    self.win.board.drop("offline")
                else:
                    self.win.board.note("Offline", "Books and articles come from what this computer kept.", key="offline")
            if self.win.place != place or holder.get_parent() is None:
                return
            while (c := holder.get_first_child()) is not None:
                holder.remove(c)
            if err is not None:
                title = "Not Connected" if isinstance(err, library.NotConnected) else "Server Not Reached"
                holder.append(status_page("network-offline-symbolic", title, ""))
                return
            items, fresh, links = got
            if not items and links == []:
                holder.append(status_page(PLACE_ICONS[kind], "No Books" if kind == "books" else "No Articles", ""))
                return
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22)
            if items:
                box.append(self.covers(items) if grid else self.item_list(items))
            if links != []:
                box.append(self.links_group(links))
            holder.append(self.scrolled(box, 1100))

        background(work, done)

    def covers(self, items: list[dict[str, Any]]) -> Gtk.Widget:
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=2, max_children_per_line=8,
                           column_spacing=20, row_spacing=24, valign=Gtk.Align.START, activate_on_single_click=True)
        for k, i in enumerate(items):
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, width_request=132)
            art = Gtk.Box(width_request=132, height_request=196)
            plain = Gtk.Label(label=i.get("title") or "", wrap=True, xalign=0, yalign=1, vexpand=True, hexpand=True,
                              css_classes=["cd-cover-plain", f"cd-c{k % len(COVER_COLOURS)}"], max_width_chars=12, lines=5,
                              ellipsize=Pango.EllipsizeMode.END, wrap_mode=Pango.WrapMode.WORD_CHAR, width_request=132)
            art.append(plain)
            tile.append(art)
            # WORD_CHAR and a fixed width: one title with no spaces (a file name) set every tile's width in the homogeneous grid,
            # and the covers fell to one per row (István, 2026-12-27; the Library app had the same fix)
            tile.append(Gtk.Label(label=i.get("title") or "Untitled", xalign=0, wrap=True, lines=2, ellipsize=Pango.EllipsizeMode.END,
                                  max_width_chars=14, width_request=132, wrap_mode=Pango.WrapMode.WORD_CHAR, css_classes=["cd-book-title"],
                                  margin_top=4))
            who = ", ".join(map(str, i.get("authors") or []))
            if who:
                tile.append(Gtk.Label(label=who, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=14, width_request=132,
                                      css_classes=["cd-dim"]))
            frac = float(i.get("read_fraction") or 0)
            if frac > 0:
                tile.append(Gtk.ProgressBar(fraction=min(1.0, frac), margin_top=2))
            child = Gtk.FlowBoxChild(child=tile, tooltip_text=i.get("title") or "")
            child.item = i
            flow.append(child)
            background(lambda uid=i["uid"]: self.win.library.cover(uid), lambda data, _e, art=art, plain=plain: self.cover_in(art, plain, data))
        flow.connect("child-activated", lambda _f, c: self.win.open_book(c.item))
        return flow

    def cover_in(self, art: Gtk.Box, plain: Gtk.Widget, data: bytes | None) -> None:
        if not data or plain.get_parent() is not art:
            return
        try:
            texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
        except GLib.Error:
            return
        art.remove(plain)
        art.append(Gtk.Picture(paintable=texture, content_fit=Gtk.ContentFit.COVER, hexpand=True, vexpand=True, css_classes=["cd-cover"],
                               overflow=Gtk.Overflow.HIDDEN))

    def item_list(self, items: list[dict[str, Any]]) -> Gtk.Widget:
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"], valign=Gtk.Align.START)
        for i in items:
            who = ", ".join(map(str, i.get("authors") or []))
            sub = " · ".join(x for x in (who, str(i.get("year") or "")) if x)
            r = Adw.ActionRow(title=esc(i.get("title") or "Untitled"), subtitle=esc(sub), activatable=True)
            frac = float(i.get("read_fraction") or 0)
            if frac > 0:
                r.add_suffix(Gtk.Label(label=f"{round(frac * 100)}%", css_classes=["cd-date"]))
            r.connect("activated", lambda _r, i=i: self.win.open_book(i))
            lb.append(r)
        return lb

    def links_group(self, links: list[dict[str, Any]] | None) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Saved Links")
        if links is None:
            r = Adw.ActionRow(title="Connect This Computer Again to See Saved Links", activatable=True)
            r.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            r.connect("activated", lambda _r: self.connect_again())
            group.add(r)
            return group
        for link in links[:500]:
            url = link.get("url") or ""
            site = link.get("site") or (url.split("/")[2] if "://" in url else url)
            r = Adw.ActionRow(title=esc(link.get("title") or url), subtitle=esc(site), activatable=True, subtitle_lines=1)
            r.add_suffix(Gtk.Image(icon_name="adw-external-link-symbolic"))
            r.connect("activated", lambda _r, u=url: u and Gtk.UriLauncher(uri=u).launch(self.win, None, None, None))
            group.add(r)
        return group

    def connect_again(self) -> None:
        """Curo's own window holds Connect; it opens there."""
        import subprocess

        try:
            subprocess.Popen(["curo", "secretary"], start_new_session=True)  # noqa: S603,S607
        except OSError:
            self.win.toast("Open Curodesk, then Settings, to connect again")

    def show_book(self, book: Note) -> None:
        s, win = self.win.store, self.win
        assert s is not None
        self.heading.set_label(book.title)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        top = Adw.ActionRow(title=esc(book.title), subtitle="Book", activatable=True)
        top.add_prefix(Gtk.Image(icon_name="accessories-dictionary-symbolic"))
        top.connect("activated", lambda _r: win.open_note(book))
        lb0 = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        lb0.append(top)
        box.append(lb0)
        head = Gtk.Box(spacing=6)
        head.append(Gtk.Label(label="Chapters", xalign=0, hexpand=True, css_classes=["heading"]))
        for icon, tip, fn in (("list-add-symbolic", "New Chapter", lambda: win.open_note(bookmaker.add_chapter(s, s.get(book.rel) or book))),
                              ("document-save-as-symbolic", "Export…", lambda: self.export_book(book)),
                              ("x-office-document-symbolic", "Build PDF", lambda: self.build_book(book))):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, css_classes=["flat"])
            b.connect("clicked", lambda _b, f=fn: f())
            head.append(b)
        box.append(head)
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        chs = bookmaker.chapters(s, book)
        for k, ch in enumerate(chs):
            r = Adw.ActionRow(title=esc(ch.title), subtitle=esc(md.excerpt(ch.body)), activatable=True, subtitle_lines=1)
            r.add_prefix(Gtk.Label(label=str(k + 1), css_classes=["cd-count"], width_chars=2))
            up = Gtk.Button(icon_name="go-up-symbolic", tooltip_text="Earlier", css_classes=["flat"], valign=Gtk.Align.CENTER, sensitive=k > 0)
            down = Gtk.Button(icon_name="go-down-symbolic", tooltip_text="Later", css_classes=["flat"], valign=Gtk.Align.CENTER, sensitive=k < len(chs) - 1)
            up.connect("clicked", lambda _b, ch=ch: self.move_chapter(book, ch, -1))
            down.connect("clicked", lambda _b, ch=ch: self.move_chapter(book, ch, 1))
            r.add_suffix(up)
            r.add_suffix(down)
            r.connect("activated", lambda _r, ch=ch: win.open_note(ch))
            lb.append(r)
        box.append(lb)
        self.body.append(self.scrolled(box))

    def move_chapter(self, book: Note, ch: Note, step: int) -> None:
        s = self.win.store
        if s:
            bookmaker.move_chapter(s, s.get(book.rel) or book, ch, step)
            self.refresh()

    def export_book(self, book: Note) -> None:
        d = Gtk.FileDialog(title="Export Book", initial_name=f"{md.safe_name(book.title)}.md")

        def done(dialog, res) -> None:
            try:
                f = dialog.save_finish(res)
            except GLib.Error:
                return
            s = self.win.store
            if f and f.get_path() and s:
                out = bookmaker.save_export(s, s.get(book.rel) or book, Path(f.get_path()))
                self.win.toast(f"Exported to {out.name}")

        d.save(self.win, None, done)

    def build_book(self, book: Note) -> None:
        s = self.win.store
        if s is None:
            return
        spec = bookmaker.build_spec(s, s.get(book.rel) or book)

        def done(_job, err) -> None:
            from ..api import ApiError

            if err is None:
                self.win.toast("Building in Documents")
            elif isinstance(err, library.NotConnected):
                self.win.toast("Not connected")
            elif isinstance(err, ApiError) and err.status == 403:
                self.win.toast("Connect this computer again to build documents")
            else:
                self.win.toast("Server not reached")

        background(lambda: self.win.library.api().build(body=spec), done)


class Prefs(Adw.PreferencesDialog):
    def __init__(self, win: Win):
        super().__init__(title="Preferences")
        self.win = win
        page = Adw.PreferencesPage()
        notes = Adw.PreferencesGroup(title="Notes")
        cfg = config.load()
        if cfg.paired:  # where the notes come from: Curo's volumes (kept here, both ways) or a folder on this computer
            sources_ = [("curo", "Curodesk's Volumes"), ("folder", "A Folder Here")]
            src = Adw.ComboRow(title="Notes Come From", model=Gtk.StringList.new([s[1] for s in sources_]),
                               selected=0 if cfg.curodemic_source == "curo" else 1)
            src.connect("notify::selected", lambda r, _p: self.source(sources_[r.get_selected()][0]))
            notes.add(src)
        if wants_curo(cfg):
            page.add(self.volumes_group(cfg))
        else:
            folder_row = Adw.ActionRow(title="Folder", subtitle=esc(str(win.root or "")), activatable=True)
            if cfg.curodemic_folder:  # one click back to Curo's Notes folder
                reset = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Use Curodesk's Notes Folder", valign=Gtk.Align.CENTER,
                                   css_classes=["flat"])
                reset.connect("clicked", lambda _b: self.forget_folder())
                folder_row.add_suffix(reset)
            folder_row.add_suffix(Gtk.Image(icon_name="document-open-symbolic"))
            folder_row.connect("activated", lambda _r: (self.close(), win.choose_folder()))
            notes.add(folder_row)
        styles = [("", "As on the Server"), ("chicago", "Chicago"), ("romanian", "Academia Română")]
        style = Adw.ComboRow(title="Citation Style", model=Gtk.StringList.new([s[1] for s in styles]),
                             selected=next((i for i, s in enumerate(styles) if s[0] == cfg.curodemic_style), 0))
        style.connect("notify::selected", lambda r, _p: self.set("curodemic_style", styles[r.get_selected()][0]))
        notes.add(style)
        size = Adw.SpinRow.new_with_range(9, 24, 1)
        size.set_title("Text Size")
        size.set_value(cfg.curodemic_size or 13)
        size.connect("notify::value", lambda r, _p: (self.set("curodemic_size", int(r.get_value())), win.resize_text(0)))
        notes.add(size)
        page.add(notes)
        parts = Adw.PreferencesGroup(title="Parts")
        for key, label in config.CURODEMIC_PARTS.items():
            r = Adw.SwitchRow(title=label, active=cfg.curodemic.get(key, True))
            r.connect("notify::active", lambda row, _p, k=key: self.part(k, row.get_active()))
            parts.add(r)
        page.add(parts)
        menu = Adw.PreferencesGroup(title="Menu", description="The header menu keeps what is used most; these join it when on.")
        for key, (label, _action, _where) in MENU_EXTRAS.items():
            r = Adw.SwitchRow(title=label.rstrip("…"), active=bool(cfg.curodemic.get("menu:" + key)))
            r.connect("notify::active", lambda row, _p, k=key: self.menu_extra(k, row.get_active()))
            menu.add(r)
        page.add(menu)
        quick = Adw.PreferencesGroup(title="Quick Note")
        r = Adw.SwitchRow(title="Ctrl+Alt+N Everywhere", active=quick_shortcut_on())
        r.connect("notify::active", lambda row, _p: set_quick_shortcut(row.get_active()) or None)
        quick.add(r)
        page.add(quick)
        self.add(page)

    def set(self, key: str, value: Any) -> None:
        cfg = config.load()
        setattr(cfg, key, value)
        config.save(cfg)

    def volumes_group(self, cfg: config.Config) -> Adw.PreferencesGroup:
        """Which volumes Notes shows (every Markdown note in them, kept here), and where new notes go."""
        from ..curodemic import remote

        offered = remote.volumes()
        g = Adw.PreferencesGroup(title="Volumes", description="Every note in the volumes on, kept on this computer to read and "
                                 "write offline. Changes go both ways.")
        if not offered:
            g.add(Adw.ActionRow(title="Looking at Curodesk…", subtitle="The volumes show here after the first sync."))
            return g
        picked = [v for v in cfg.curodemic_volumes if any(o["id"] == v for o in offered)] or [o["id"] for o in offered]
        for v in offered:
            r = Adw.SwitchRow(title=esc(v.get("name") or v["id"]), active=v["id"] in picked)
            r.connect("notify::active", lambda row, _p, vid=v["id"]: self.pick_volume(vid, row.get_active()))
            g.add(r)
        names = [o for o in offered if o["id"] in picked]
        first = Adw.ComboRow(title="New Notes Go To", model=Gtk.StringList.new([o.get("name") or o["id"] for o in names]), selected=0)
        first.connect("notify::selected", lambda r, _p: self.default_volume(names[r.get_selected()]["id"]) if names else None)
        g.add(first)
        return g

    def pick_volume(self, vid: str, on_: bool) -> None:
        from ..curodemic import remote

        cfg = config.load()
        picked = [v for v in cfg.curodemic_volumes] or [o["id"] for o in remote.volumes()]
        if on_ and vid not in picked:
            picked.append(vid)
        elif not on_:
            picked = [v for v in picked if v != vid]
        if not picked:
            self.win.toast("Notes need at least one volume")
            return
        cfg.curodemic_volumes = picked
        config.save(cfg)
        self.win.sync_notes()

    def default_volume(self, vid: str) -> None:
        from ..curodemic import remote

        cfg = config.load()
        picked = [v for v in cfg.curodemic_volumes] or [o["id"] for o in remote.volumes()]
        cfg.curodemic_volumes = [vid] + [v for v in picked if v != vid]  # the first lies at the top and takes new notes
        config.save(cfg)
        self.win.sync_notes()

    def forget_folder(self) -> None:
        cfg = config.load()
        cfg.curodemic_folder = ""
        config.save(cfg)
        self.win.refresh()
        self.close()

    def source(self, key: str) -> None:
        cfg = config.load()
        if cfg.curodemic_source == key:
            return
        cfg.curodemic_source = key
        if key == "curo":
            cfg.curodemic_folder = ""  # back to Curo: a folder picked here before doesn't linger (István, 2026-12-27)
        config.save(cfg)
        self.win.root = notes_root()
        self.win.store = Store(self.win.root) if self.win.root else None
        self.win.reload()
        if key == "curo":
            self.win.sync_notes()
        self.close()

    def menu_extra(self, key: str, value: bool) -> None:
        cfg = config.load()
        cfg.curodemic["menu:" + key] = value
        config.save(cfg)
        self.win.menu_button.set_menu_model(main_menu())

    def part(self, key: str, value: bool) -> None:
        cfg = config.load()
        cfg.curodemic[key] = value
        config.save(cfg)
        self.win.split_button.set_visible(on("split"))
        self.win.reload()


# GNOME's own shortcut for a quick note (only when switched on in Preferences)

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
