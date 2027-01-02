"""Curodemic: a book or article read in a tab (ReaderView), the citation picker and the chooser tab; split from curodemic.py."""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

try:
    gi.require_version("GtkSource", "5")
    from gi.repository import GtkSource  # noqa: E402
except (ValueError, ImportError):  # the editor still works as a plain text view
    GtkSource = None

from .. import config  # noqa: E402
from ..curodemic import library, sources  # noqa: E402
from .widgets import background, esc, status_page  # noqa: E402

from .curodemic import BOTH, HL, NoteView, View, Win, ask_text, button_held, on, popover_list  # noqa: E402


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
