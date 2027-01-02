"""Curoread for Desktop: the two readers, a book a chapter at a time (BookReader) and a comic or manga a page at a time (ComicReader); split from curoread.py."""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, GObject, Gtk, Pango  # noqa: E402

from .. import config  # noqa: E402
from ..curodemic import library  # noqa: E402
from ..curoread import files, shelf  # noqa: E402
from .curodemic import HL  # noqa: E402
from .widgets import background, status_page  # noqa: E402

from .curoread import Cover, LAYOUT, PLACE_AFTER_S, Win, button_held, clear, common_key, keys_first, layout_value, on, texture  # noqa: E402


class BookReader(Adw.NavigationPage):
    """A book a chapter at a time, as Curodemic reads it, with the Aa menu (size, light, sepia, dark, font) and highlights."""

    def __init__(self, win: "Win", item: dict[str, Any]):
        super().__init__(title=item.get("title") or "Untitled", tag="reader")
        self.win, self.item, self.uid = win, item, item["uid"]
        self.sections: list[dict[str, Any]] = []
        self.reading: dict[str, Any] = {"highlights": []}
        self.n, self.place_tick, self.resume = 0, 0, None
        head = Adw.HeaderBar()
        self.contents = Gtk.ToggleButton(icon_name="sidebar-show-symbolic", tooltip_text="Sidebar (F9)")
        head.pack_start(self.contents)
        aa = Gtk.MenuButton(label="Aa", tooltip_text="Text and Background")
        aa.set_popover(self.look_menu())
        head.pack_end(aa)
        self.title_box = Adw.WindowTitle(title=item.get("title") or "", subtitle="")
        head.set_title_widget(self.title_box)
        self.buffer = Gtk.TextBuffer()
        for colour, rgba in HL.items():
            self.buffer.create_tag("hl-" + colour, background=rgba)
        self.view = Gtk.TextView(buffer=self.buffer, editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                 css_classes=["cr-reader"], top_margin=28, bottom_margin=48, left_margin=16, right_margin=16,
                                 pixels_below_lines=9, pixels_inside_wrap=2)
        self.view.reader_page = self
        self.buffer.connect("notify::has-selection", self.selection)
        # ClampScrollable keeps the text view scrollable itself: inside a plain Clamp it laid out a whole chapter at once
        self.clamp = Adw.ClampScrollable(maximum_size=720, child=self.view)
        self.scroll = Gtk.ScrolledWindow(child=self.clamp, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self.layout()
        self.stack = Gtk.Stack(vexpand=True)
        self.stack.add_named(self.scroll, "text")
        self.stack.add_named(Adw.Spinner(), "wait")
        self.status_box = Gtk.Box()
        self.stack.add_named(self.status_box, "status")
        bar = Gtk.Box(spacing=8, css_classes=["cr-bar"], margin_start=6, margin_end=6)
        self.prev = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Previous Chapter", css_classes=["flat"])
        self.next = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Next Chapter", css_classes=["flat"])
        self.prev.connect("clicked", lambda _b: self.show(self.n - 1))
        self.next.connect("clicked", lambda _b: self.show(self.n + 1))
        self.scale = Gtk.Scale(hexpand=True, draw_value=False, adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=1))
        self.scale.connect("change-value", lambda _s, _t, v: (self.show(int(round(v))), True)[1])
        self.percent = Gtk.Label(css_classes=["cr-dim"], width_chars=5)
        for w in (self.prev, self.scale, self.percent, self.next):
            bar.append(w)
        self.main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.main.append(self.stack)
        self.main.append(bar)
        self.bar = bar
        tv = Adw.ToolbarView(content=self.main)
        tv.add_top_bar(head)
        self.set_sidebar(item, tv)
        for prop in ("show-sidebar", "collapsed"):  # one way back to the shelf: the sidebar's, when it stands beside the text
            self.side.connect(f"notify::{prop}", lambda *_: head.set_show_back_button(
                not self.side.get_show_sidebar() or self.side.get_collapsed()))
        self.set_child(self.side_bin)
        self.popup = self.make_popup()
        self.theme(config.load().curoread_theme)
        keys_first(self)
        self.connect("hidden", lambda *_a: self.leaving())
        self.stack.set_visible_child_name("wait")
        background(lambda: (win.library.contents(self.uid), win.library.reading(self.uid)), self.loaded)

    def key(self, _c, keyval: int, _code: int, state: Gdk.ModifierType) -> bool:
        """Space, Page Down and Right go a screen on, into the next chapter at its end; Shift+Space, Page Up, Backspace and
        Left go back, into the end of the chapter before; Up and Down a few lines; [ and ] or Ctrl+Page Up/Down a chapter;
        Home and End the chapter's start and end; F9 or c the sidebar; Ctrl+F find; Ctrl+D a bookmark."""
        root = self.get_root()
        focus = root.get_focus() if root else None
        if isinstance(focus, Gtk.Text):  # typing in the sidebar's find box: its own keys
            return False
        if self.stack.get_visible_child_name() != "text" and keyval not in (Gdk.KEY_Escape, Gdk.KEY_F11):
            return False
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        if ctrl and keyval in (Gdk.KEY_Page_Down, Gdk.KEY_Next) or not ctrl and keyval == Gdk.KEY_bracketright:
            self.show(self.n + 1)
        elif ctrl and keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Prior) or not ctrl and keyval == Gdk.KEY_bracketleft:
            self.show(self.n - 1)
        elif ctrl and keyval == Gdk.KEY_Home:
            self.show(0)
        elif ctrl and keyval == Gdk.KEY_End:
            self.show(len(self.sections) - 1)
        elif common_key(self, keyval, state):
            pass
        elif ctrl:
            return False
        elif keyval == Gdk.KEY_space:
            self.screen(-1 if shift else 1)
        elif keyval in (Gdk.KEY_Page_Down, Gdk.KEY_Right, Gdk.KEY_KP_Page_Down):
            self.screen(1)
        elif keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Left, Gdk.KEY_BackSpace, Gdk.KEY_KP_Page_Up):
            self.screen(-1)
        elif keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            adj = self.scroll.get_vadjustment()
            adj.set_value(adj.get_value() + (60 if keyval == Gdk.KEY_Down else -60))
        elif keyval == Gdk.KEY_Home:
            self.scroll.get_vadjustment().set_value(0)
        elif keyval == Gdk.KEY_End:
            adj = self.scroll.get_vadjustment()
            adj.set_value(adj.get_upper() - adj.get_page_size())
        elif keyval in (Gdk.KEY_f, Gdk.KEY_F) and state & Gdk.ModifierType.CONTROL_MASK:
            self.find_in_book()
        elif keyval == Gdk.KEY_d and state & Gdk.ModifierType.CONTROL_MASK:
            here = self.bookmark_here()
            self.drop_bookmark(here) if here else self.add_bookmark()
        elif keyval in (Gdk.KEY_F9, Gdk.KEY_c):
            self.contents.set_active(not self.contents.get_active())
        else:
            return False
        return True

    def screen(self, step: int) -> None:
        """A screen on or back, keeping two lines of the last one in sight; past either end, the next or previous chapter."""
        adj = self.scroll.get_vadjustment()
        end = max(0.0, adj.get_upper() - adj.get_page_size())
        at = adj.get_value()
        if step > 0 and at >= end - 2:
            if self.n < len(self.sections) - 1:
                self.show(self.n + 1)
            return
        if step < 0 and at <= 2:
            if self.n > 0:
                self.show(self.n - 1)
                self.resume = 1.0  # lands at the end of the chapter before, as turning back a page does
            return
        adj.set_value(max(0.0, min(end, at + step * max(40.0, adj.get_page_size() - 60))))

    def bigger(self, step: int) -> None:
        if step == 0:
            cfg = config.load()
            step = 14 - int(cfg.curoread_size or 14)
        self.win.resize_text(step)

    def layout(self) -> None:
        """Line height, paragraph spacing, width and justification from the settings (letter spacing is in the CSS)."""
        cfg = config.load()
        px = max(9, min(28, int(cfg.curoread_size or 14))) * 96 / 72
        self.view.set_pixels_inside_wrap(max(0, round((layout_value(cfg, "line") - 1.15) * px)))
        self.view.set_pixels_above_lines(0)
        self.view.set_pixels_below_lines(int(layout_value(cfg, "paragraph")) + max(0, round((layout_value(cfg, "line") - 1.15) * px)))
        self.clamp.set_maximum_size(int(layout_value(cfg, "width")))
        self.view.set_justification(Gtk.Justification.FILL if cfg.curoread_justify else Gtk.Justification.LEFT)

    def set_layout(self, key: str, value: Any) -> None:
        cfg = config.load()
        setattr(cfg, "curoread_" + key, value)
        config.save(cfg)
        if key == "letters" and hasattr(self.win.get_application(), "restyle"):
            self.win.get_application().restyle()
        self.layout()

    def stepper(self, key: str) -> Gtk.Box:
        """A setting as Foliate's Aa menu has it: its name, − its value +."""
        title, lo, hi, step, _d, fmt = LAYOUT[key]
        row = Gtk.Box(spacing=6)
        row.append(Gtk.Label(label=title, xalign=0, hexpand=True))
        value = Gtk.Label(label=fmt(layout_value(config.load(), key)), width_chars=8, css_classes=["numeric", "dim-label"])

        def move(sign: int) -> None:
            v = round(max(lo, min(hi, layout_value(config.load(), key) + sign * step)), 2)
            self.set_layout(key, int(v) if key in ("paragraph", "width") else v)
            value.set_label(fmt(v))

        for icon, sign in (("list-remove-symbolic", -1), ("list-add-symbolic", 1)):
            b = Gtk.Button(icon_name=icon, css_classes=["flat", "circular"], tooltip_text=("Less " if sign < 0 else "More ") + title.lower())
            b.connect("clicked", lambda _b, s=sign: move(s))
            row.append(b) if sign > 0 else (row.append(b), row.append(value))
        row.value = value
        return row

    def look_menu(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=8, margin_bottom=8, margin_start=8, margin_end=8)
        size = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        for icon, step in (("zoom-out-symbolic", -1), ("zoom-in-symbolic", 1)):
            b = Gtk.Button(icon_name=icon, css_classes=["circular"])
            b.connect("clicked", lambda _b, s=step: self.win.resize_text(s))
            size.append(b)
        box.append(size)
        box.append(self.toggles((("system", "System"), ("light", "Light"), ("sepia", "Sepia"), ("dark", "Dark")),
                                config.load().curoread_theme or "system", self.set_theme))
        box.append(self.toggles((("system", "System Font"), ("literata", "Literata")), config.load().curoread_font or "system", self.set_font))
        box.append(Gtk.Separator())
        self.steppers = {k: self.stepper(k) for k in LAYOUT}
        for row in self.steppers.values():
            box.append(row)
        justify = Gtk.Box(spacing=6)
        justify.append(Gtk.Label(label="Justify", xalign=0, hexpand=True))
        self.justify = Gtk.Switch(active=bool(config.load().curoread_justify), valign=Gtk.Align.CENTER)
        self.justify.connect("notify::active", lambda s, _p: self.set_layout("justify", s.get_active()))
        justify.append(self.justify)
        box.append(justify)
        reset = Gtk.Button(label="Reset Layout", css_classes=["flat"])
        reset.connect("clicked", lambda _b: self.reset_layout())
        box.append(reset)
        pop.set_child(box)
        return pop

    def reset_layout(self) -> None:
        cfg = config.load()
        for k, (_t, _lo, _hi, _s, default, _f) in LAYOUT.items():
            setattr(cfg, "curoread_" + k, int(default) if k in ("paragraph", "width") else default)
        cfg.curoread_justify = False
        config.save(cfg)
        for k, row in self.steppers.items():
            row.value.set_label(LAYOUT[k][5](layout_value(cfg, k)))
        self.justify.set_active(False)
        if hasattr(self.win.get_application(), "restyle"):
            self.win.get_application().restyle()
        self.layout()

    @staticmethod
    def toggles(choices, current: str, then: Callable[[str], None]) -> Gtk.Box:
        box = Gtk.Box(spacing=6, homogeneous=True, css_classes=["linked"])
        first = None
        for key, label in choices:
            t = Gtk.ToggleButton(label=label, active=current == key)
            if first is None:
                first = t
            else:
                t.set_group(first)
            t.connect("toggled", lambda b, k=key: b.get_active() and then(k))
            box.append(t)
        return box

    def set_font(self, key: str) -> None:
        cfg = config.load()
        cfg.curoread_font = key
        config.save(cfg)
        self.win.get_application().restyle()

    def set_theme(self, key: str) -> None:
        cfg = config.load()
        cfg.curoread_theme = key
        config.save(cfg)
        self.theme(key)

    def theme(self, key: str) -> None:
        for k in ("light", "sepia", "dark"):
            self.main.remove_css_class(f"cr-theme-{k}")
            self.view.remove_css_class(f"cr-theme-{k}")
        if key in ("light", "sepia", "dark"):
            self.main.add_css_class(f"cr-theme-{key}")
            self.view.add_css_class(f"cr-theme-{key}")

    def say(self, icon: str, title: str, text: str = "") -> None:
        """A page in place of the text: what went wrong, what to do, and Try Again (never a dead end)."""
        clear(self.status_box)
        page = status_page(icon, title, text, "Try Again", self.again)
        page.set_hexpand(True)
        self.status_box.append(page)
        self.stack.set_visible_child_name("status")
        self.bar.set_visible(False)

    def again(self) -> None:
        self.stack.set_visible_child_name("wait")
        if self.sections:
            self.show(self.n)
        else:
            background(lambda: (self.win.library.contents(self.uid), self.win.library.reading(self.uid)), self.loaded)

    def failed(self, err: Exception) -> None:
        if isinstance(err, library.NotConnected):
            self.say("network-offline-symbolic", "Not Connected", "Pair this computer with Curodesk in Secretary to read from the server.")
        elif isinstance(err, library.Offline):
            self.say("network-offline-symbolic", "Server Not Reached",
                     "Books kept offline open without it: use Keep Offline from a book's menu while connected.")
        elif isinstance(err, library.ConnectAgain):
            self.say("dialog-password-symbolic", "Connect This Computer Again", "Open Secretary and pair again.")
        else:
            self.say("dialog-warning-symbolic", "Can't Read This", str(err)[:160])

    def loaded(self, got, err) -> None:
        if err is not None:
            self.failed(err)
            return
        contents, self.reading = got
        self.toc_list = [e for e in contents.get("toc") or [] if isinstance(e, dict) and e.get("title")]
        if contents.get("kind") == "pages":
            self.sections = [{"section": i, "title": f"p. {i + 1}"} for i in range(int(contents.get("sections") or 0))]
        else:
            self.sections = list(contents.get("items") or [])
        if not self.sections:
            self.say("accessories-dictionary-symbolic", "Nothing to Read")
            return
        self.fill_toc()
        self.fill_marks()
        self.scale.get_adjustment().set_upper(max(1, len(self.sections) - 1))
        place = float((self.reading.get("position") or {}).get("fraction") or shelf.fraction(self.item))
        self.show(self.section_at(place), at=place)
        self.scroll.get_vadjustment().connect("value-changed", lambda *_: self.moved())

    def set_sidebar(self, item: dict[str, Any], content: Gtk.Widget) -> None:
        """The sidebar as Foliate lays it out (István, 2026-12-27: "copy how Foliate does it"): its own bar (back to the
        shelf, pin, find), a switcher for Contents, Annotations and Bookmarks, the book's cover, title and author above the
        contents; pinned beside the text when wide, over it when narrow or unpinned."""
        bar = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False, show_back_button=False)
        bar.set_title_widget(Gtk.Label())
        shelf_button = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Library")
        shelf_button.connect("clicked", lambda _b: self.get_parent() and self.activate_action("navigation.pop", None))
        bar.pack_start(shelf_button)
        self.find_button = Gtk.ToggleButton(icon_name="edit-find-symbolic", tooltip_text="Find in Book (Ctrl+F)")
        bar.pack_end(self.find_button)
        self.find_entry = Gtk.SearchEntry(placeholder_text="Find in book", hexpand=True)
        self.find_entry.connect("activate", lambda *_: self.find())
        self.find_entry.connect("stop-search", lambda *_: self.find_button.set_active(False))
        find_bar = Gtk.SearchBar(child=self.find_entry, show_close_button=False)
        self.find_button.bind_property("active", find_bar, "search-mode-enabled", GObject.BindingFlags.BIDIRECTIONAL)
        self.find_button.connect("toggled", lambda b: self.side_stack.set_visible_child_name("found" if b.get_active() else "pages"))

        self.pages = Adw.ViewStack(vexpand=True)
        # contents: the book above its chapters
        info = Gtk.Box(spacing=12, margin_start=12, margin_end=12, margin_top=6, margin_bottom=6)
        info.append(Cover(self.win, item, 54, 80))
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER, hexpand=True)
        words.append(Gtk.Label(label=item.get("title") or "", xalign=0, wrap=True, lines=3, ellipsize=Pango.EllipsizeMode.END,
                               css_classes=["heading"]))
        words.append(Gtk.Label(label=", ".join(map(str, item.get("authors") or [])), xalign=0, ellipsize=Pango.EllipsizeMode.END,
                               css_classes=["dim-label"]))
        info.append(words)
        self.toc = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["navigation-sidebar"])
        self.toc.connect("row-activated", lambda _l, r: self.toc_picked(r.n, getattr(r, "fraction", 0.0)))
        contents = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        contents.append(info)
        contents.append(Gtk.ScrolledWindow(child=self.toc, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.pages.add_titled_with_icon(contents, "contents", "Contents", "view-list-symbolic")
        # annotations and bookmarks: a list each, or a status page when there are none
        self.notes_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        self.notes_list.connect("row-activated", lambda _l, r: self.go_to(r.place))
        self.notes_stack = Gtk.Stack()
        self.notes_stack.add_named(Adw.StatusPage(icon_name="document-edit-symbolic", title="No Annotations",
                                                  description="Select text to highlight it", css_classes=["compact"]), "none")
        self.notes_stack.add_named(Gtk.ScrolledWindow(child=self.notes_list, hscrollbar_policy=Gtk.PolicyType.NEVER), "some")
        self.pages.add_titled_with_icon(self.notes_stack, "annotations", "Annotations", "document-edit-symbolic")
        self.marks_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        self.marks_list.connect("row-activated", lambda _l, r: self.go_to(r.place))
        self.marks_stack = Gtk.Stack()
        self.marks_stack.add_named(Adw.StatusPage(icon_name="user-bookmarks-symbolic", title="No Bookmarks",
                                                  description="Ctrl+D keeps this place", css_classes=["compact"]), "none")
        self.marks_stack.add_named(Gtk.ScrolledWindow(child=self.marks_list, hscrollbar_policy=Gtk.PolicyType.NEVER), "some")
        self.pages.add_titled_with_icon(self.marks_stack, "bookmarks", "Bookmarks", "user-bookmarks-symbolic")
        switcher = Adw.InlineViewSwitcher(stack=self.pages, display_mode=Adw.InlineViewSwitcherDisplayMode.ICONS,
                                          halign=Gtk.Align.CENTER, margin_top=6, margin_bottom=6, homogeneous=True,
                                          css_classes=["flat"])
        with_switch = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        with_switch.append(switcher)
        with_switch.append(self.pages)
        self.found = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["navigation-sidebar"])
        self.found.connect("row-activated", lambda _l, r: self.go_to(r.place))
        self.found_stack = Gtk.Stack()
        self.found_stack.add_named(Adw.StatusPage(icon_name="edit-find-symbolic", title="Find in Book",
                                                  description="Type and press Enter", css_classes=["compact"]), "none")
        self.found_stack.add_named(Gtk.ScrolledWindow(child=self.found, hscrollbar_policy=Gtk.PolicyType.NEVER), "some")
        self.side_stack = Gtk.Stack(vexpand=True)
        self.side_stack.add_named(with_switch, "pages")
        self.side_stack.add_named(self.found_stack, "found")
        side = Adw.ToolbarView(content=self.side_stack)
        side.add_top_bar(bar)
        side.add_top_bar(find_bar)
        self.side = Adw.OverlaySplitView(sidebar=side, content=content, show_sidebar=False, min_sidebar_width=260, max_sidebar_width=340)
        self.contents.bind_property("active", self.side, "show-sidebar", GObject.BindingFlags.BIDIRECTIONAL)
        bin_ = Adw.BreakpointBin(child=self.side, width_request=360, height_request=300)
        self.narrow = False
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 820sp"))
        narrow.connect("apply", lambda *_: (setattr(self, "narrow", True), self.place_sidebar()))
        narrow.connect("unapply", lambda *_: (setattr(self, "narrow", False), self.place_sidebar()))
        bin_.add_breakpoint(narrow)
        self.side_bin = bin_

    def place_sidebar(self) -> None:
        self.side.set_collapsed(self.narrow)  # open or closed, no pin (István, 2026-12-27): beside the text, over it when narrow

    def section_name(self, section: Any) -> str:
        for k, s in enumerate(self.sections):
            if s.get("section") == section and k in getattr(self, "toc_rows", {}):
                return self.toc_rows[k].get_tooltip_text() or ""
        return ""

    def fill_marks(self) -> None:
        """Annotations (the highlights, each with its chapter) and bookmarks, newest last, as Foliate lists them."""
        for lb in (self.notes_list, self.marks_list):
            while (r := lb.get_first_child()) is not None:
                lb.remove(r)
        highlights = self.reading.get("highlights") or []
        for h in highlights:
            r = Gtk.ListBoxRow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=4, margin_bottom=4, margin_start=4, margin_end=4)
            line = Gtk.Box(spacing=6)
            colour = h.get("color") if h.get("color") in HL else "yellow"
            line.append(Gtk.Box(css_classes=["cr-hl-dot", "cr-hl-" + colour], valign=Gtk.Align.CENTER))
            line.append(Gtk.Label(label=self.section_name(h.get("section")), xalign=0, css_classes=["caption", "dim-label"],
                                  ellipsize=Pango.EllipsizeMode.END, hexpand=True))
            box.append(line)
            box.append(Gtk.Label(label=(h.get("quote") or "").strip(), xalign=0, wrap=True, lines=4, ellipsize=Pango.EllipsizeMode.END))
            if (h.get("note") or "").strip():
                box.append(Gtk.Label(label=h["note"].strip(), xalign=0, wrap=True, css_classes=["dim-label"]))
            r.set_child(box)
            r.place = {"section": h.get("section"), "quote": (h.get("quote") or "").strip()}
            self.notes_list.append(r)
        self.notes_stack.set_visible_child_name("some" if highlights else "none")
        marks = self.reading.get("bookmarks") or []
        for b in marks:
            r = Gtk.ListBoxRow()
            box = Gtk.Box(spacing=8, margin_top=4, margin_bottom=4, margin_start=4, margin_end=4)
            box.append(Gtk.Image(icon_name="user-bookmarks-symbolic"))
            words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
            words.append(Gtk.Label(label=b.get("label") or self.section_name(b.get("section")) or "Bookmark", xalign=0,
                                   ellipsize=Pango.EllipsizeMode.END))
            words.append(Gtk.Label(label=f"{round(100 * float(b.get('fraction') or 0))}% into {self.section_name(b.get('section'))}",
                                   xalign=0, css_classes=["caption", "dim-label"], ellipsize=Pango.EllipsizeMode.END))
            box.append(words)
            gone = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat"], tooltip_text="Remove", valign=Gtk.Align.CENTER)
            gone.connect("clicked", lambda _b, b=b: self.drop_bookmark(b))
            box.append(gone)
            r.set_child(box)
            r.place = {"section": b.get("section"), "fraction": float(b.get("fraction") or 0)}
            self.marks_list.append(r)
        self.marks_stack.set_visible_child_name("some" if marks else "none")
        self.sync_mark_button()

    def here_fraction(self) -> float:
        adj = self.scroll.get_vadjustment()
        room = max(1.0, adj.get_upper() - adj.get_page_size())
        return max(0.0, min(1.0, adj.get_value() / room))

    def bookmark_here(self) -> dict[str, Any] | None:
        sec = self.sections[self.n].get("section") if self.sections else None
        f = self.here_fraction()
        return next((b for b in self.reading.get("bookmarks") or [] if b.get("section") == sec
                     and abs(float(b.get("fraction") or 0) - f) < 0.04), None)

    def sync_mark_button(self) -> None:
        pass  # the bookmark lives in the selection's menu now; kept so callers need not know

    def add_bookmark(self, at: Gtk.TextIter | None = None) -> None:
        """A bookmark where the selection starts (or at the top of the screen), named by its first words."""
        if not self.sections:
            return
        sec = self.sections[self.n].get("section")
        adj = self.scroll.get_vadjustment()
        if at is None:
            at = self.view.get_iter_at_location(0, int(adj.get_value()) + 40)[1]
        y = self.view.get_iter_location(at).y
        fraction = max(0.0, min(1.0, (y - 40) / max(1.0, adj.get_upper() - adj.get_page_size())))
        words = self.buffer.get_text(at, self.buffer.get_iter_at_offset(at.get_offset() + 80), False).split("\n")[0].strip()
        label = words or self.section_name(sec)

        def done(b, err) -> None:
            if err is not None:
                self.win.toast("Bookmarks need Curodesk: " + str(err)[:60])
                return
            self.win.toast("Bookmarked")
            self.reading.setdefault("bookmarks", []).append(b)
            self.fill_marks()

        background(lambda: self.win.library.bookmark(self.uid, sec, fraction, label), done)

    def drop_bookmark(self, b: dict[str, Any]) -> None:
        def done(_r, err) -> None:
            if err is not None:
                self.win.toast("Bookmarks need Curodesk: " + str(err)[:60])
                return
            self.reading["bookmarks"] = [x for x in self.reading.get("bookmarks") or [] if x.get("uid") != b.get("uid")]
            self.fill_marks()

        background(lambda: self.win.library.unbookmark(self.uid, str(b.get("uid") or "")), done)

    def find_in_book(self) -> None:
        """Ctrl+F in a book: the sidebar opens on Find in Book, the box ready to type in."""
        self.contents.set_active(True)
        self.find_button.set_active(True)
        self.find_entry.grab_focus()
        self.find_entry.select_region(0, -1)

    def find(self) -> None:
        q = self.find_entry.get_text().strip()
        if not q:
            return
        while (r := self.found.get_first_child()) is not None:
            self.found.remove(r)

        def done(hits, err) -> None:
            if err is not None:
                self.found_stack.get_child_by_name("none").set_title("Not Found" if isinstance(err, LookupError) else "Finding Needs Curodesk")
                self.found_stack.set_visible_child_name("none")
                return
            for h in hits:
                r = Gtk.ListBoxRow()
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=4, margin_bottom=4, margin_start=4, margin_end=4)
                box.append(Gtk.Label(label=self.section_name(h.get("section")) or str(h.get("title") or ""), xalign=0,
                                     css_classes=["caption", "dim-label"], ellipsize=Pango.EllipsizeMode.END))
                box.append(Gtk.Label(label=h.get("snippet") or "", xalign=0, wrap=True, lines=3, ellipsize=Pango.EllipsizeMode.END))
                r.set_child(box)
                r.place = {"section": h.get("section"), "quote": q}
                self.found.append(r)
            self.found_stack.get_child_by_name("none").set_title("Not Found")
            self.found_stack.set_visible_child_name("some" if hits else "none")

        background(lambda: self.win.library.search(self.uid, q), done)

    def go_to(self, place: dict[str, Any]) -> None:
        """To an annotation, a bookmark or a find: its chapter, then the words (selected) or the fraction."""
        k = next((i for i, s in enumerate(self.sections) if s.get("section") == place.get("section")), None)
        if k is None:
            return
        self.going = place
        if k != self.n or self.stack.get_visible_child_name() != "text":
            self.show(k)
        else:
            self.arrive()
        if self.side.get_collapsed():
            self.contents.set_active(False)

    def arrive(self) -> None:
        place, self.going = getattr(self, "going", None), None
        if not place:
            return
        adj = self.scroll.get_vadjustment()
        quote = place.get("quote") or ""
        if quote:
            text = self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), True)
            at = text.lower().find(quote.lower())
            if at >= 0:
                a, z = self.buffer.get_iter_at_offset(at), self.buffer.get_iter_at_offset(at + len(quote))
                GLib.timeout_add(80, lambda: (self.view.scroll_to_iter(a, 0.2, True, 0, 0.3), False)[1])
                return
        f = float(place.get("fraction") or 0)
        GLib.timeout_add(80, lambda: (adj.set_value(f * max(0, adj.get_upper() - adj.get_page_size())), self.sync_mark_button(), False)[2])

    def fill_toc(self) -> None:
        """One row a chapter; a part named only by its file (index_split_008) reads "Chapter n", and a file-named page of
        one passage (a cover, a title page) stays out; a level the server gives indents."""
        while (r := self.toc.get_first_child()) is not None:
            self.toc.remove(r)
        self.toc_rows: dict[int, Gtk.ListBoxRow] = {}
        self.toc_points: list[tuple[int, float, Gtk.ListBoxRow]] = []
        where = {s.get("section"): k for k, s in enumerate(self.sections)}
        if getattr(self, "toc_list", None):  # the book's own table of contents (nav.xhtml, toc.ncx, a PDF's outline)
            for e in self.toc_list:
                k = where.get(e.get("section"))
                if k is None:
                    continue
                title = str(e["title"]).strip()
                r = Gtk.ListBoxRow(child=Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END, margin_top=2,
                                                   margin_bottom=2, margin_start=14 * int(e.get("level") or 0)), tooltip_text=title)
                r.n, r.fraction = k, float(e.get("fraction_in_section") or 0)
                self.toc.append(r)
                self.toc_points.append((k, r.fraction, r))
                self.toc_rows.setdefault(k, r)
            if self.toc_points:
                return
        count = 0
        for k, s in enumerate(self.sections[:2000]):
            title = str(s.get("title") or "").strip()
            filename = not title or (" " not in title and bool(re.search(r"\d", title)) and bool(re.search(r"[_.]|split|part|chap|sec|text|page", title, re.I)))
            if filename and int(s.get("passages") or 0) <= 1 and len(self.sections) > 1:
                continue
            if filename:
                count += 1
                title = f"Chapter {count}"
            label = Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END, margin_top=2, margin_bottom=2,
                              margin_start=14 * int(s.get("level") or 0))
            r = Gtk.ListBoxRow(child=label, tooltip_text=title)
            r.n = k
            self.toc.append(r)
            self.toc_rows[k] = r

    def toc_picked(self, n: int, fraction: float = 0.0) -> None:
        if fraction > 0:
            self.go_to({"section": self.sections[n].get("section"), "fraction": fraction})
        else:
            self.show(n)
        if self.side.get_collapsed():
            self.contents.set_active(False)
        self.view.grab_focus()

    def mark_toc(self) -> None:
        points = getattr(self, "toc_points", [])
        if points:
            here = (self.n, self.here_fraction() if self.stack.get_visible_child_name() == "text" else 0.0)
            best = [r for k, f, r in points if (k, f) <= here]
            if best:
                self.toc.select_row(best[-1])
            return
        rows = getattr(self, "toc_rows", {})
        here = max((k for k in rows if k <= self.n), default=None)
        if here is not None:
            self.toc.select_row(rows[here])

    def weights(self) -> list[float]:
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
        adj = self.scroll.get_vadjustment()
        span = adj.get_upper() - adj.get_page_size()
        within = adj.get_value() / span if span > 0 else 1.0
        return (sum(w[:self.n]) + within * w[self.n]) / (sum(w) or 1)

    def moved(self) -> None:
        if self.stack.get_visible_child_name() != "text":
            return
        if getattr(self, "toc_points", None):
            self.mark_toc()
        if self.place_tick:
            GLib.source_remove(self.place_tick)
        self.place_tick = GLib.timeout_add_seconds(PLACE_AFTER_S, self.send_place)

    def send_place(self) -> bool:
        self.place_tick = 0
        if self.sections:
            frac = self.fraction()
            self.item["read_fraction"] = frac
            background(lambda: self.win.library.place(self.uid, frac))
        return False

    def leaving(self) -> None:
        if self.place_tick:
            GLib.source_remove(self.place_tick)
            self.send_place()
        self.win.reread_soon()

    def show(self, i: int, at: float | None = None) -> None:
        if not self.sections or not 0 <= i < len(self.sections) and at is None:
            return
        self.resume = None
        j = max(0, min(len(self.sections) - 1, i))
        if at is not None:
            w = self.weights()
            self.resume = max(0.0, min(1.0, (at * sum(w) - sum(w[:j])) / (w[j] or 1)))
        if self.place_tick and at is None:
            self.send_place()
        self.n = j
        self.mark_toc()
        self.prev.set_sensitive(self.n > 0)
        self.next.set_sensitive(self.n < len(self.sections) - 1)
        self.scale.set_value(self.n)
        self.percent.set_label(f"{round(100 * (self.n + 1) / len(self.sections))}%")
        s = self.sections[self.n]
        rows = getattr(self, "toc_rows", {})
        here = max((k for k in rows if k <= self.n), default=None)
        self.title_box.set_subtitle(rows[here].get_tooltip_text() if here is not None else (s.get("title") or ""))
        self.stack.set_visible_child_name("wait")
        background(lambda: self.win.library.section(self.uid, s["section"]), self.got_text)

    def got_text(self, text, err) -> None:
        if err is not None:
            self.failed(err)
            return
        self.buffer.set_text(text or "")
        self.paint()
        self.stack.set_visible_child_name("text")
        self.bar.set_visible(True)
        adj = self.scroll.get_vadjustment()
        adj.set_value(0)
        if self.resume:
            r = self.resume
            GLib.timeout_add(80, lambda: (adj.set_value(r * max(0, adj.get_upper() - adj.get_page_size())), False)[1])
        self.arrive()
        self.view.grab_focus()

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

    # highlights: a selection offers the four colours and Copy

    def make_popup(self) -> Gtk.Popover:
        """What a selection offers, as Foliate's: the four highlight colours, then Copy, Define (Wiktionary), Wikipedia,
        Find in Book and Bookmark; a look-up opens in the same popup, with a way back."""
        pop = Gtk.Popover(has_arrow=True, autohide=False, position=Gtk.PositionType.TOP)  # never takes the mouse from a selection
        pop.add_css_class("cr-sel")
        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=2, margin_end=2, margin_top=4, margin_bottom=2)
        colours = Gtk.Box(spacing=14, halign=Gtk.Align.CENTER, margin_top=2, margin_bottom=2)
        self.dots = []
        for colour in HL:
            b = Gtk.Button(css_classes=["cd-dot", "cr-dot", colour], tooltip_text=f"Highlight ({colour.title()})", valign=Gtk.Align.CENTER)
            b.connect("clicked", lambda _b, c=colour: self.mark(c))
            colours.append(b)
            self.dots.append(b)
        menu.append(colours)
        menu.append(Gtk.Separator())
        acts = Gtk.Box(spacing=0, homogeneous=True)
        self.pop_actions: dict[str, Gtk.Button] = {}
        for key, icon, label, fn in (("copy", "edit-copy-symbolic", "Copy", self.copy_selection),
                                     ("define", "accessories-dictionary-symbolic", "Define", self.define),
                                     ("wiki", "help-browser-symbolic", "Wikipedia", self.wiki),
                                     ("find", "edit-find-symbolic", "Find", self.find_selection),
                                     ("bookmark", "user-bookmarks-symbolic", "Bookmark", self.bookmark_selection)):
            b = Gtk.Button(css_classes=["flat", "cr-act"], tooltip_text="Find in Book" if key == "find" else label)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            inner.append(Gtk.Image(icon_name=icon))
            inner.append(Gtk.Label(label=label, css_classes=["caption"]))
            b.set_child(inner)
            b.connect("clicked", lambda _b, f=fn: f())
            acts.append(b)
            self.pop_actions[key] = b
        menu.append(acts)
        self.look = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=8, margin_end=8, margin_top=6, margin_bottom=8)
        self.pop_stack = Gtk.Stack(vhomogeneous=False, hhomogeneous=False, interpolate_size=True)
        self.pop_stack.add_named(menu, "menu")
        self.pop_stack.add_named(self.look, "look")
        pop.set_child(self.pop_stack)
        pop.connect("closed", lambda *_: self.pop_stack.set_visible_child_name("menu"))
        pop.set_parent(self.view)
        return pop

    def copy_selection(self) -> None:
        self.view.get_clipboard().set(self.selected())
        self.popup.popdown()
        self.win.toast("Copied")

    def find_selection(self) -> None:
        text = " ".join(self.selected().split())[:120]
        self.popup.popdown()
        self.contents.set_active(True)
        self.find_button.set_active(True)
        self.find_entry.set_text(text)
        self.find()

    def bookmark_selection(self) -> None:
        got = self.buffer.get_selection_bounds()
        self.popup.popdown()
        self.add_bookmark(got[0] if got else None)

    def define(self) -> None:
        from ..curoread import lookup

        word = self.selected().strip()
        self.show_look("Define", f"“{word[:40]}”", lambda: lookup.define(word, lookup.language(self.item)), self.fill_definition)

    def wiki(self) -> None:
        from ..curoread import lookup

        term = self.selected().strip()
        self.show_look("Wikipedia", f"“{term[:40]}”", lambda: lookup.wikipedia(term, lookup.language(self.item)), self.fill_wiki)

    def show_look(self, title: str, what: str, work: Callable[[], Any], fill: Callable[[Any], None]) -> None:
        """A look-up in the popup: a back arrow and a title, a spinner, then the answer or why there is none."""
        while (c := self.look.get_first_child()) is not None:
            self.look.remove(c)
        head = Gtk.Box(spacing=6)
        back = Gtk.Button(icon_name="go-previous-symbolic", css_classes=["flat", "circular"], tooltip_text="Back")
        back.connect("clicked", lambda _b: self.pop_stack.set_visible_child_name("menu"))
        head.append(back)
        head.append(Gtk.Label(label=f"{title} {what}", css_classes=["heading"], xalign=0, ellipsize=Pango.EllipsizeMode.END, hexpand=True))
        self.look.append(head)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        body.append(Adw.Spinner(height_request=32))
        self.look_body = body
        self.look.append(Gtk.ScrolledWindow(child=body, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True,
                                            max_content_height=320, width_request=340))
        self.pop_stack.set_visible_child_name("look")
        asked = body

        def done(got, err) -> None:
            if asked is not self.look_body:
                return
            while (c := body.get_first_child()) is not None:
                body.remove(c)
            if err is not None:
                body.append(Gtk.Label(label=str(err), xalign=0, wrap=True, css_classes=["dim-label"]))
                return
            fill(got)

        background(work, done)

    def fill_definition(self, entries: list[dict[str, Any]]) -> None:
        for e in entries:
            self.look_body.append(Gtk.Label(label=f"{e['language']} · {e['part']}".strip(" ·"), xalign=0, css_classes=["caption-heading"],
                                            margin_top=4))
            for i, m in enumerate(e["meanings"], 1):
                self.look_body.append(Gtk.Label(label=f"{i}. {m}", xalign=0, wrap=True, selectable=True,
                                                wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=48))
        self.look_body.append(Gtk.Label(label="From Wiktionary", xalign=0, css_classes=["caption", "dim-label"], margin_top=4))

    def fill_wiki(self, page: dict[str, str]) -> None:
        self.look_body.append(Gtk.Label(label=page["title"], xalign=0, css_classes=["caption-heading"]))
        self.look_body.append(Gtk.Label(label=page["text"], xalign=0, wrap=True, selectable=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                                        max_width_chars=48))
        if page.get("url"):
            link = Gtk.LinkButton(uri=page["url"], label="Read on Wikipedia", halign=Gtk.Align.START)
            self.look_body.append(link)

    def selected(self) -> str:
        got = self.buffer.get_selection_bounds()
        return self.buffer.get_text(got[0], got[1], True) if got else ""

    def selection(self, *_a) -> bool:
        got = self.buffer.get_selection_bounds()
        if not got or not self.selected().strip():
            self.popup.popdown()
            return False
        if button_held(self.view):  # the popup waits for the drag to end: shown at the first letter, it took the mouse and
            if not getattr(self, "waiting_pick", 0):  # a selection could not go past one line (István, 2026-12-27)
                self.waiting_pick = GLib.timeout_add(120, self.picked_up)
            return False
        for d in self.dots:
            d.set_visible(on("highlights"))
        loc = self.view.get_iter_location(got[0])
        x, y = self.view.buffer_to_window_coords(Gtk.TextWindowType.WIDGET, loc.x, loc.y)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = x, y, max(1, loc.width), max(1, loc.height)
        self.popup.set_pointing_to(rect)
        self.popup.popup()
        return False

    def picked_up(self) -> bool:
        if button_held(self.view):
            return True
        self.waiting_pick = 0
        self.selection()
        return False

    def mark(self, colour: str) -> None:
        quote = self.selected().strip()
        self.popup.popdown()
        if not quote:
            return
        sec = self.sections[self.n]["section"] if self.sections else None

        def done(h, err) -> None:
            if err is not None:
                self.win.toast(str(err)[:80])
                return
            self.reading.setdefault("highlights", []).append(h)
            self.paint()
            self.fill_marks()

        background(lambda: self.win.library.highlight(self.uid, quote, sec, color=colour), done)


class ComicReader(Adw.NavigationPage):
    """A comic or manga page by page from its archive, kept on this computer: click a side or use the arrows; manga goes right
    to left unless Preferences says otherwise; the whole page or its width."""

    def __init__(self, win: "Win", item: dict[str, Any]):
        super().__init__(title=item.get("title") or "Untitled", tag="reader")
        self.win, self.item, self.uid = win, item, item["uid"]
        self.path: Path | None = None
        self.names: list[str] = []
        self.n, self.place_tick = 0, 0
        self.cache: dict[int, Gdk.Texture] = {}
        head = Adw.HeaderBar()
        self.title_box = Adw.WindowTitle(title=item.get("title") or "", subtitle="")
        head.set_title_widget(self.title_box)
        fit = Gtk.ToggleButton(icon_name="zoom-fit-best-symbolic", tooltip_text="Fit Width", active=config.load().curoread_fit == "width")
        fit.connect("toggled", lambda b: self.set_fit("width" if b.get_active() else "page"))
        head.pack_end(fit)
        self.picture = Gtk.Picture(can_shrink=True, hexpand=True, vexpand=True)
        self.scroll = Gtk.ScrolledWindow(child=self.picture, css_classes=["cr-comic"], vexpand=True)
        click = Gtk.GestureClick()
        click.connect("released", self.clicked)
        self.scroll.add_controller(click)
        self.stack = Gtk.Stack(vexpand=True)
        self.stack.add_named(self.scroll, "page")
        self.wait = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self.wait.append(Adw.Spinner(width_request=48, height_request=48))
        self.got_bar = Gtk.ProgressBar(width_request=220, visible=False)
        self.wait.append(self.got_bar)
        self.stack.add_named(self.wait, "wait")
        self.status_box = Gtk.Box()
        self.stack.add_named(self.status_box, "status")
        bar = Gtk.Box(spacing=8, css_classes=["cr-bar"], margin_start=6, margin_end=6)
        self.prev = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Previous Page", css_classes=["flat"])
        self.next = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Next Page", css_classes=["flat"])
        self.prev.connect("clicked", lambda _b: self.turn(-1, screen=True))
        self.next.connect("clicked", lambda _b: self.turn(1, screen=True))
        self.scale = Gtk.Scale(hexpand=True, draw_value=False, adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=1))
        self.scale.connect("change-value", lambda _s, _t, v: (self.show(int(round(v))), True)[1])
        self.count = Gtk.Label(css_classes=["cr-dim"], width_chars=9)
        for w in (self.prev, self.scale, self.count, self.next):
            bar.append(w)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.stack)
        box.append(bar)
        tv = Adw.ToolbarView(content=box)
        tv.add_top_bar(head)
        self.set_child(tv)
        self.rtl = self.right_to_left()
        self.scale.set_inverted(self.rtl)
        keys_first(self)
        self.connect("hidden", lambda *_a: self.leaving())
        self.set_fit(config.load().curoread_fit)
        self.stack.set_visible_child_name("wait")
        self.open()

    def right_to_left(self) -> bool:
        d = config.load().curoread_direction
        return d == "rtl" or (d == "auto" and shelf.type_of(self.item.get("type")) == "manga")

    def say(self, icon: str, title: str, button: str = "", fn: Callable[[], None] | None = None) -> None:
        clear(self.status_box)
        page = status_page(icon, title, "", button, fn)
        page.set_hexpand(True)
        self.status_box.append(page)
        self.stack.set_visible_child_name("status")

    def open(self) -> None:
        have = files.kept(self.uid) or files.on_disk(self.item)  # kept offline, or in the Books volume here; else fetched
        if have:
            self.opened(have, None)
            return
        self.got_bar.set_visible(True)
        progress = lambda f: GLib.idle_add(lambda: (self.got_bar.set_fraction(f), False)[1])  # noqa: E731
        background(lambda: files.download(self.item, progress), self.opened)

    def opened(self, path: Path | None, err: Exception | None) -> None:
        if err is not None:
            from ..api import Unreachable

            if isinstance(err, (Unreachable, OSError)) and not isinstance(err, files.NoRoom):
                self.say("network-offline-symbolic", "Server Not Reached")
            else:
                self.say("dialog-warning-symbolic", str(err)[:80] or "Can't Open This")
            return
        self.path = path
        self.win.downloads_changed()
        if not files.readable_comic(path):
            self.say("image-x-generic-symbolic", "Can't Open This Here", "Open in Another App", lambda: self.win.open_outside(path))
            return
        self.names = files.pages(path)
        if not self.names:
            self.say("image-x-generic-symbolic", "No Pages")
            return
        self.scale.get_adjustment().set_upper(max(1, len(self.names) - 1))
        place = shelf.fraction(self.item)
        start = 0 if shelf.done(self.item) else min(len(self.names) - 1, int(round(place * len(self.names))) - 1 if place > 0 else 0)
        self.show(max(0, start))

    def page_texture(self, i: int) -> Gdk.Texture | None:
        if i in self.cache:
            return self.cache[i]
        tex = texture(files.page(self.path, self.names[i]))
        if tex is not None:
            self.cache[i] = tex
            for k in [k for k in self.cache if abs(k - i) > 3]:
                self.cache.pop(k, None)
        return tex

    def show(self, i: int) -> None:
        if not self.names:
            return
        self.n = max(0, min(len(self.names) - 1, i))
        tex = self.page_texture(self.n)
        self.picture.set_paintable(tex)
        self.fit_now()
        self.stack.set_visible_child_name("page")
        self.scroll.get_vadjustment().set_value(0)
        self.scale.set_value(self.n)
        self.count.set_label(f"{self.n + 1} / {len(self.names)}")
        self.prev.set_sensitive(self.n > 0 if not self.rtl else self.n < len(self.names) - 1)
        self.next.set_sensitive(self.n < len(self.names) - 1 if not self.rtl else self.n > 0)
        for ahead in (self.n + 1, self.n + 2):  # the next pages read off the main loop, so turning is instant
            if ahead < len(self.names) and ahead not in self.cache:
                threading.Thread(target=self.read_ahead, args=(ahead,), daemon=True).start()
        if self.place_tick:
            GLib.source_remove(self.place_tick)
        self.place_tick = GLib.timeout_add_seconds(PLACE_AFTER_S, self.send_place)

    def read_ahead(self, i: int) -> None:
        try:
            data = files.page(self.path, self.names[i])
        except (OSError, KeyError):
            return
        GLib.idle_add(lambda: (self.cache.setdefault(i, texture(data)) if texture(data) else None, False)[1])

    def turn(self, step: int, screen: bool = False) -> None:
        """Forward or back in reading order; `screen` means left/right on the screen, which a manga swaps."""
        if screen and self.rtl:
            step = -step
        if 0 <= self.n + step < len(self.names):
            self.show(self.n + step)

    def clicked(self, gesture: Gtk.GestureClick, _n: int, x: float, _y: float) -> None:
        w = self.scroll.get_width()
        if x < w * 0.35:
            self.turn(-1, screen=True)
        elif x > w * 0.65:
            self.turn(1, screen=True)

    def key(self, _c, keyval: int, _code: int, state: Gdk.ModifierType) -> bool:
        """Right and Left turn as the screen reads (a manga swaps them); Space and Page Down on, Shift+Space, Page Up and
        Backspace back; in Fit Width, Space and the Up and Down arrows scroll the page first; w and p fit width or page."""
        if common_key(self, keyval, state):
            return True
        if state & Gdk.ModifierType.CONTROL_MASK or not self.names:
            return False
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        adj = self.scroll.get_vadjustment()
        tall = getattr(self, "fit", "page") == "width" and adj.get_upper() > adj.get_page_size() + 2
        end = max(0.0, adj.get_upper() - adj.get_page_size())
        if keyval == Gdk.KEY_Right:
            self.turn(1, screen=True)
        elif keyval == Gdk.KEY_Left:
            self.turn(-1, screen=True)
        elif keyval in (Gdk.KEY_space, Gdk.KEY_Page_Down, Gdk.KEY_KP_Page_Down) and not (keyval == Gdk.KEY_space and shift):
            if tall and adj.get_value() < end - 2:
                adj.set_value(min(end, adj.get_value() + adj.get_page_size() - 60))
            else:
                self.turn(1)
        elif keyval in (Gdk.KEY_space, Gdk.KEY_BackSpace, Gdk.KEY_Page_Up, Gdk.KEY_KP_Page_Up):
            if tall and adj.get_value() > 2:
                adj.set_value(max(0.0, adj.get_value() - adj.get_page_size() + 60))
            else:
                self.turn(-1)
        elif keyval in (Gdk.KEY_Down, Gdk.KEY_Up) and tall:
            adj.set_value(adj.get_value() + (80 if keyval == Gdk.KEY_Down else -80))
        elif keyval == Gdk.KEY_Home:
            self.show(0)
        elif keyval == Gdk.KEY_End:
            self.show(len(self.names) - 1)
        elif keyval in (Gdk.KEY_w, Gdk.KEY_p):
            self.set_fit("width" if keyval == Gdk.KEY_w else "page")
        else:
            return False
        return True

    def bigger(self, step: int) -> None:
        self.set_fit("width" if step > 0 else "page")

    def set_fit(self, how: str) -> None:
        cfg = config.load()
        cfg.curoread_fit = how
        config.save(cfg)
        self.fit = how
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC if how == "width" else Gtk.PolicyType.NEVER)
        self.fit_now()

    def fit_now(self) -> None:
        tex = self.picture.get_paintable()
        if getattr(self, "fit", "page") == "width" and tex is not None and tex.get_intrinsic_width():
            w = max(200, self.scroll.get_width() or 800)
            self.picture.set_content_fit(Gtk.ContentFit.FILL)
            self.picture.set_size_request(-1, int(w * tex.get_intrinsic_height() / tex.get_intrinsic_width()))
        else:
            self.picture.set_content_fit(Gtk.ContentFit.CONTAIN)
            self.picture.set_size_request(-1, -1)

    def send_place(self) -> bool:
        self.place_tick = 0
        if self.names:
            frac = (self.n + 1) / len(self.names)
            self.item["read_fraction"] = frac
            background(lambda: self.win.library.place(self.uid, frac))
        return False

    def leaving(self) -> None:
        if self.place_tick:
            GLib.source_remove(self.place_tick)
            self.send_place()
        self.win.reread_soon()


# The window ------------------------------------------------------------------------------------------------------------
