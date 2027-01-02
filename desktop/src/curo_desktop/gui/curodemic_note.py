"""Curodemic: a note open in a tab (NoteView), with its editor, details and find; split from curodemic.py."""

from __future__ import annotations

import re
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

try:
    gi.require_version("GtkSource", "5")
    from gi.repository import GtkSource  # noqa: E402
except (ValueError, ImportError):  # the editor still works as a plain text view
    GtkSource = None

from ..curodemic import reading, sources  # noqa: E402
from ..curodemic import markdown as md  # noqa: E402
from ..curodemic.store import KINDS, UNFILED, Note, TooMany  # noqa: E402

from .curodemic import Editor, SAVE_AFTER_MS, TagPicker, View, Win, ask_many, ask_text, on, popover_list, shortcut, text_tags, when  # noqa: E402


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
            from .curodemic_reader import CitePicker  # the reader's file imports this one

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
