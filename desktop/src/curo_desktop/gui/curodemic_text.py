"""Curodemic Text: a plain editor for .md, .txt, .tex and .bib files outside the notes folder (István 2026-12-25, its own
launcher). None of Curodemic's notes features: the file is a file. Tabs, GtkSourceView's highlighting for the file's language,
line numbers, find and replace, an outline (headings of Markdown and LaTeX, entries of BibTeX), spell checking when libspelling
is installed, words or entries and line/column below, recent files. Ctrl+S writes the file. What is typed is also kept as a draft
every few seconds, so a crash loses nothing: the draft is offered again the next time the file (or an unnamed tab) opens.
Closing a tab with changes asks first.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("GtkSource", "5")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, GtkSource, Pango  # noqa: E402

try:  # spell checking only when the system has libspelling; never a dependency
    gi.require_version("Spelling", "1")
    from gi.repository import Spelling  # noqa: E402
except (ValueError, ImportError):
    Spelling = None

from .. import config, paths  # noqa: E402
from .widgets import esc, new_enough  # noqa: E402

APP_ID = "org.curo.CurodemicText"
TEXT_SUFFIXES = (".md", ".markdown", ".txt", ".tex", ".bib")
LANGS = {".md": "markdown", ".markdown": "markdown", ".tex": "latex", ".bib": "bibtex"}
LANG_NAMES = {"markdown": "Markdown", "latex": "LaTeX", "bibtex": "BibTeX", "": "Plain Text"}
DRAFT_AFTER_MS = 1500
BOTH = GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE

CSS = """
.ct-view, .ct-view text { font-family: monospace; font-size: 11pt; }
.ct-view.prose, .ct-view.prose text { font-family: Literata, 'Noto Serif', serif; font-size: 12.5pt; }
.ct-foot { padding: 3px 12px; font-size: 0.88em; color: alpha(currentColor, 0.65); font-feature-settings: "tnum";
           border-top: 1px solid alpha(currentColor, 0.08); }
.ct-out { font-weight: normal; padding: 3px 8px; min-height: 0; }
.ct-find { padding: 6px; }
"""

OUTLINE = {
    "markdown": re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$", re.M),
    "latex": re.compile(r"\\(part|chapter|section|subsection|subsubsection|paragraph)\*?\{([^}]*)\}"),
    "bibtex": re.compile(r"^@(\w+)\s*\{\s*([^,\s]+)\s*,", re.M),
}
LATEX_LEVEL = {"part": 1, "chapter": 2, "section": 3, "subsection": 4, "subsubsection": 5, "paragraph": 6}


def drafts_dir() -> Path:
    d = paths.cache_dir() / "curodemic" / "drafts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def draft_name(path: Path | None, anon: str) -> str:
    key = str(path.resolve()) if path else "untitled:" + anon
    return hashlib.sha1(key.encode()).hexdigest()[:20] + ".json"  # noqa: S324  a file name, not security


def outline(text: str, lang: str) -> list[tuple[int, str, int]]:
    """(level, label, offset) for the outline: headings, LaTeX sectioning, or BibTeX entries (type and key)."""
    rx = OUTLINE.get(lang)
    if rx is None:
        return []
    out = []
    for m in rx.finditer(text):
        if lang == "markdown":
            out.append((len(m.group(1)), m.group(2), m.start()))
        elif lang == "latex":
            out.append((LATEX_LEVEL[m.group(1)], m.group(2), m.start()))
        elif m.group(1).lower() not in ("comment", "preamble", "string"):
            out.append((1, m.group(2), m.start()))
    return out


def count(text: str, lang: str) -> str:
    if lang == "bibtex":
        n = len(outline(text, lang))
        return f"{n} {'entry' if n == 1 else 'entries'}"
    if lang == "latex":
        text = re.sub(r"\\[a-zA-Z@]+\*?(\[[^\]]*\])?|%.*$|[{}]", " ", text, flags=re.M)
    words = len(re.findall(r"\w+", text))
    return f"{words} {'word' if words == 1 else 'words'}"


class Doc(Gtk.Box):
    """One open file (or an unnamed one) in a tab."""

    serial = 0

    def __init__(self, win: "TextWindow", path: Path | None = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        Doc.serial += 1
        self.win, self.path = win, path
        self.anon = f"{int(time.time())}-{Doc.serial}"
        self.dirty = False
        self.draft_tick = 0
        self.disk_mtime = 0.0
        self.page: Adw.TabPage | None = None
        self.buffer = GtkSource.Buffer()
        self.view = GtkSource.View(buffer=self.buffer, monospace=True, auto_indent=True, smart_backspace=True, tab_width=4,
                                   highlight_current_line=True, top_margin=12, bottom_margin=40, left_margin=10, right_margin=10,
                                   wrap_mode=Gtk.WrapMode.WORD_CHAR if config.load().text_wrap else Gtk.WrapMode.NONE,
                                   show_line_numbers=config.load().text_numbers, css_classes=["ct-view"], vexpand=True)
        self.scheme()
        Adw.StyleManager.get_default().connect("notify::dark", lambda *_: self.scheme())
        self.search = GtkSource.SearchContext(buffer=self.buffer, highlight=True)
        self.spell = None
        if Spelling is not None:
            try:
                self.spell = Spelling.TextBufferAdapter.new(self.buffer, Spelling.Checker.get_default())
                self.view.set_extra_menu(self.spell.get_menu_model())
                self.view.insert_action_group("spelling", self.spell)
                self.spell.set_enabled(True)
            except (GLib.Error, TypeError, AttributeError):
                self.spell = None
        self.banner = Adw.Banner(button_label="Restore")
        self.banner.connect("button-clicked", lambda _b: self.restore())
        self.append(self.banner)
        self.append(Gtk.ScrolledWindow(child=self.view, vexpand=True))
        self.buffer.connect("changed", self.changed)
        self.buffer.connect("notify::cursor-position", lambda *_: self.win.foot())
        if path is not None:
            self.load()
        self.set_language()

    # file

    @property
    def lang(self) -> str:
        return LANGS.get(self.path.suffix.lower(), "") if self.path else "markdown"

    @property
    def title(self) -> str:
        return self.path.name if self.path else "Untitled"

    def scheme(self) -> None:
        dark = Adw.StyleManager.get_default().get_dark()
        found = GtkSource.StyleSchemeManager.get_default().get_scheme("Adwaita-dark" if dark else "Adwaita")
        if found:
            self.buffer.set_style_scheme(found)

    def set_language(self) -> None:
        lang = GtkSource.LanguageManager.get_default().get_language(self.lang) if self.lang else None
        self.buffer.set_language(lang)
        self.buffer.set_highlight_syntax(lang is not None)
        prose = self.lang in ("markdown", "") and not (self.path and self.path.suffix.lower() == ".bib")
        (self.view.add_css_class if prose else self.view.remove_css_class)("prose")
        self.view.set_monospace(not prose)

    def load(self) -> None:
        assert self.path is not None
        try:
            raw = self.path.read_bytes()
            self.disk_mtime = self.path.stat().st_mtime
        except OSError as exc:
            self.win.toast(f"Can't open {self.path.name}: {exc.strerror or exc}")
            raw = b""
        text = raw.decode("utf-8", errors="replace")
        self.buffer.begin_irreversible_action()
        self.buffer.set_text(text)
        self.buffer.end_irreversible_action()
        self.buffer.place_cursor(self.buffer.get_start_iter())
        self.buffer.set_modified(False)
        self.dirty = False
        kept = self.read_draft()
        if kept and kept.get("text") != text:
            self.banner.set_title("Unsaved changes from " + time.strftime("%-d %b %H:%M", time.localtime(kept.get("time", 0))))
            self.banner.set_revealed(True)
        Gtk.RecentManager.get_default().add_item(Gio.File.new_for_path(str(self.path)).get_uri())

    def text(self) -> str:
        return self.buffer.get_text(self.buffer.get_start_iter(), self.buffer.get_end_iter(), True)

    def save(self, then: Callable[[], None] | None = None) -> None:
        if self.path is None:
            self.save_as(then)
            return
        try:
            if self.disk_mtime and self.path.exists() and self.path.stat().st_mtime > self.disk_mtime + 0.5:
                self.keep_theirs()
            tmp = self.path.with_name(f".{self.path.name}.curodemic-tmp")
            tmp.write_text(self.text(), encoding="utf-8")
            tmp.replace(self.path)
            self.disk_mtime = self.path.stat().st_mtime
        except OSError as exc:
            self.win.toast(f"Not saved: {exc.strerror or exc}")
            return
        self.dirty = False
        self.buffer.set_modified(False)
        self.drop_draft()
        self.banner.set_revealed(False)
        self.retitle()
        if then:
            then()

    def keep_theirs(self) -> None:
        """The file changed on disk since it was opened here: that copy goes beside the drafts before ours is written."""
        assert self.path is not None
        kept = drafts_dir().parent / "replaced"
        kept.mkdir(parents=True, exist_ok=True)
        (kept / f"{time.strftime('%Y%m%d-%H%M%S')}-{self.path.name}").write_bytes(self.path.read_bytes())

    def save_as(self, then: Callable[[], None] | None = None) -> None:
        d = Gtk.FileDialog(title="Save As", initial_name=self.title if self.path else "Untitled.md")
        if self.path:
            d.set_initial_folder(Gio.File.new_for_path(str(self.path.parent)))

        def done(dialog, res) -> None:
            try:
                f = dialog.save_finish(res)
            except GLib.Error:
                return
            old = draft_name(self.path, self.anon)
            self.path = Path(f.get_path())
            (drafts_dir() / old).unlink(missing_ok=True)
            self.disk_mtime = 0.0
            self.set_language()
            self.save(then)
            Gtk.RecentManager.get_default().add_item(f.get_uri())

        d.save(self.win, None, done)

    # drafts

    def changed(self, _b) -> None:
        if not self.dirty:
            self.dirty = True
            self.retitle()
        if self.draft_tick:
            GLib.source_remove(self.draft_tick)
        self.draft_tick = GLib.timeout_add(DRAFT_AFTER_MS, self.write_draft)
        self.win.foot()

    def write_draft(self) -> bool:
        self.draft_tick = 0
        if self.dirty:
            data = {"path": str(self.path) if self.path else "", "anon": self.anon, "text": self.text(), "time": time.time()}
            p = drafts_dir() / draft_name(self.path, self.anon)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(p)
        return False

    def read_draft(self) -> dict[str, Any] | None:
        try:
            return json.loads((drafts_dir() / draft_name(self.path, self.anon)).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def drop_draft(self) -> None:
        if self.draft_tick:
            GLib.source_remove(self.draft_tick)
            self.draft_tick = 0
        (drafts_dir() / draft_name(self.path, self.anon)).unlink(missing_ok=True)

    def restore(self) -> None:
        kept = self.read_draft()
        self.banner.set_revealed(False)
        if kept:
            self.buffer.set_text(kept.get("text") or "")
            self.dirty = True
            self.retitle()

    def retitle(self) -> None:
        if self.page is not None:
            self.page.set_title(("• " if self.dirty else "") + self.title)
            self.page.set_tooltip(esc(str(self.path) if self.path else "Untitled"))
        self.win.sync()


class TextWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="Curodemic Text", default_width=980, default_height=700, width_request=360, height_request=360)
        self.toasts = Adw.ToastOverlay()
        self.tabs = Adw.TabView(vexpand=True)
        self.tabs.connect("notify::selected-page", lambda *_: self.sync())
        self.tabs.connect("close-page", self.closing_page)
        bar = Adw.TabBar(view=self.tabs, autohide=True)
        head = Adw.HeaderBar()
        self.title_w = Adw.WindowTitle(title="Curodemic Text")
        head.set_title_widget(self.title_w)
        opener = Adw.SplitButton(label="Open", tooltip_text="Open a File", dropdown_tooltip="Recent Files")
        opener.connect("clicked", lambda _b: self.open_dialog())
        opener.set_popover(self.recent_popover())
        head.pack_start(opener)
        new = Gtk.Button(icon_name="tab-new-symbolic", tooltip_text="New")
        new.connect("clicked", lambda _b: self.new_doc())
        head.pack_start(new)
        menu = Gio.Menu()
        first = Gio.Menu()
        first.append("Save As…", "win.save-as")
        first.append("Find and Replace", "win.replace")
        menu.append_section(None, first)
        view = Gio.Menu()
        view.append("Line Numbers", "win.numbers")
        view.append("Wrap Lines", "win.wrap")
        view.append("Outline", "win.outline")
        menu.append_section(None, view)
        last = Gio.Menu()
        last.append("Keyboard Shortcuts", "win.keys")
        last.append("About Curodemic Text", "win.about")
        menu.append_section(None, last)
        head.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, tooltip_text="Menu"))
        save = Gtk.Button(label="Save", tooltip_text="Save (Ctrl+S)")
        save.connect("clicked", lambda _b: self.doc() and self.doc().save())
        head.pack_end(save)
        self.save_button = save

        # find and replace, under the header
        self.find_entry = Gtk.SearchEntry(placeholder_text="Find", hexpand=True)
        self.find_entry.connect("search-changed", lambda e: self.find_changed())
        self.find_entry.connect("activate", lambda _e: self.find_step(True))
        self.find_entry.connect("stop-search", lambda _e: self.find_bar.set_search_mode(False))
        self.matches = Gtk.Label(css_classes=["dim-label"], width_chars=7)
        self.replace_entry = Gtk.Entry(placeholder_text="Replace", hexpand=True)
        self.replace_entry.connect("activate", lambda _e: self.replace_one())
        up = Gtk.Button(icon_name="go-up-symbolic", tooltip_text="Previous")
        down = Gtk.Button(icon_name="go-down-symbolic", tooltip_text="Next")
        up.connect("clicked", lambda _b: self.find_step(False))
        down.connect("clicked", lambda _b: self.find_step(True))
        one = Gtk.Button(label="Replace")
        one.connect("clicked", lambda _b: self.replace_one())
        every = Gtk.Button(label="Replace All")
        every.connect("clicked", lambda _b: self.replace_all())
        self.case = Gtk.ToggleButton(label="Aa", tooltip_text="Match Case", css_classes=["flat"])
        self.case.connect("toggled", lambda _b: self.find_changed())
        grid = Gtk.Grid(column_spacing=6, row_spacing=6, css_classes=["ct-find"])
        findrow = Gtk.Box(spacing=0, css_classes=["linked"], hexpand=True)
        for w in (self.find_entry, up, down):
            findrow.append(w)
        grid.attach(findrow, 0, 0, 1, 1)
        grid.attach(self.matches, 1, 0, 1, 1)
        grid.attach(self.case, 2, 0, 1, 1)
        self.replace_row = Gtk.Box(spacing=6)
        self.replace_row.append(self.replace_entry)
        self.replace_row.append(one)
        self.replace_row.append(every)
        grid.attach(self.replace_row, 0, 1, 3, 1)
        self.find_bar = Gtk.SearchBar(child=Adw.Clamp(maximum_size=760, child=grid), show_close_button=True)
        self.find_bar.connect_entry(self.find_entry)

        self.foot_left = Gtk.Label(xalign=0, hexpand=True)
        self.foot_right = Gtk.Label(xalign=1)
        foot = Gtk.Box(spacing=12, css_classes=["ct-foot"])
        foot.append(self.foot_left)
        foot.append(self.foot_right)

        self.out_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, margin_top=10, margin_bottom=10, margin_start=8, margin_end=8)
        self.split = Adw.OverlaySplitView(content=self.tabs, sidebar=Gtk.ScrolledWindow(child=self.out_box, hscrollbar_policy=Gtk.PolicyType.NEVER),
                                          sidebar_position=Gtk.PackType.END, show_sidebar=False, min_sidebar_width=200, max_sidebar_width=280)
        self.split.connect("notify::show-sidebar", lambda *_: self.fill_outline())
        tv = Adw.ToolbarView(content=self.split, top_bar_style=Adw.ToolbarStyle.FLAT)
        tv.add_top_bar(head)
        tv.add_top_bar(bar)
        tv.add_top_bar(self.find_bar)
        tv.add_bottom_bar(foot)
        self.toasts.set_child(tv)
        self.set_content(self.toasts)
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        bp.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(bp)

        cfg = config.load()
        for name, fn in (("save-as", lambda: self.doc() and self.doc().save_as()), ("replace", lambda: self.show_find(True)),
                         ("keys", self.keys), ("about", self.about)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda *_a, f=fn: f())
            self.add_action(a)
        for name, value, fn in (("numbers", cfg.text_numbers, self.set_numbers), ("wrap", cfg.text_wrap, self.set_wrap)):
            a = Gio.SimpleAction.new_stateful(name, None, GLib.Variant.new_boolean(value))
            a.connect("change-state", lambda act, v, f=fn: (act.set_state(v), f(v.get_boolean())))
            self.add_action(a)
        out = Gio.SimpleAction.new_stateful("outline", None, GLib.Variant.new_boolean(False))
        out.connect("change-state", lambda act, v: (act.set_state(v), self.split.set_show_sidebar(v.get_boolean())))
        self.add_action(out)
        self.split.connect("notify::show-sidebar", lambda s, _p: out.set_state(GLib.Variant.new_boolean(s.get_show_sidebar())))
        keys = Gtk.ShortcutController(scope=Gtk.ShortcutScope.GLOBAL)
        for trigger, fn in (("<Control>s", lambda: self.doc() and self.doc().save()), ("<Control><Shift>s", lambda: self.doc() and self.doc().save_as()),
                            ("<Control>o", self.open_dialog), ("<Control>n", self.new_doc), ("<Control>t", self.new_doc),
                            ("<Control>w", self.close_current), ("<Control>f", lambda: self.show_find(False)),
                            ("<Control>h", lambda: self.show_find(True)), ("<Control>g", lambda: self.find_step(True)),
                            ("<Control><Shift>g", lambda: self.find_step(False)), ("F9", lambda: self.split.set_show_sidebar(not self.split.get_show_sidebar()))):
            keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string(trigger),
                                           action=Gtk.CallbackAction.new(lambda *_a, f=fn: (f(), True)[1])))
        self.add_controller(keys)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", lambda _t, v, _x, _y: ([self.open_path(Path(f.get_path())) for f in v.get_files() if f.get_path()], True)[1])
        self.add_controller(drop)
        self.connect("close-request", self.closing)
        self.closing_all = False
        self.restore_unnamed()

    # tabs

    def docs(self) -> list[Doc]:
        return [self.tabs.get_nth_page(i).get_child() for i in range(self.tabs.get_n_pages())]

    def doc(self) -> Doc | None:
        page = self.tabs.get_selected_page()
        return page.get_child() if page else None

    def add(self, doc: Doc) -> Doc:
        doc.page = self.tabs.append(doc)
        doc.retitle()
        self.tabs.set_selected_page(doc.page)
        doc.view.grab_focus()
        return doc

    def new_doc(self) -> Doc:
        return self.add(Doc(self))

    def open_path(self, path: Path) -> Doc | None:
        path = Path(path)
        for d in self.docs():
            if d.path and d.path.resolve() == path.resolve():
                self.tabs.set_selected_page(d.page)
                return d
        if path.exists() and not path.is_file():
            return None
        only = self.docs()
        doc = self.add(Doc(self, path if path.exists() else None))
        if not path.exists():  # a name given on the command line that isn't there yet: written on the first save
            doc.path = path
            doc.set_language()
            doc.retitle()
        if len(only) == 1 and only[0].path is None and not only[0].dirty and not only[0].text():
            self.tabs.close_page(only[0].page)
        return doc

    def restore_unnamed(self) -> None:
        """Unnamed tabs left by a crash come back as they were, unsaved."""
        for f in sorted(drafts_dir().glob("*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if data.get("path") or not (data.get("text") or "").strip():
                continue
            doc = Doc(self)
            doc.anon = data.get("anon") or doc.anon
            doc.buffer.set_text(data["text"])
            self.add(doc)
            doc.dirty = True
            doc.retitle()

    def close_current(self) -> None:
        page = self.tabs.get_selected_page()
        if page is not None:
            self.tabs.close_page(page)

    def closing_page(self, _tabs, page: Adw.TabPage) -> bool:
        doc: Doc = page.get_child()
        if not doc.dirty:
            doc.drop_draft()
            self.tabs.close_page_finish(page, True)
            self.after_close()
            return True
        d = Adw.AlertDialog(heading=f"Save Changes to {doc.title}?")
        d.add_response("cancel", "Cancel")
        d.add_response("discard", "Discard")
        d.add_response("save", "Save")
        d.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("save")
        d.set_close_response("cancel")

        def answered(_d, r: str) -> None:
            if r == "save":
                doc.save(lambda: (self.tabs.close_page_finish(page, True), self.after_close()))
                if doc.dirty:  # a Save As still to answer, or it failed: the tab stays
                    self.tabs.close_page_finish(page, False)
                    self.closing_all = False
            elif r == "discard":
                doc.drop_draft()
                self.tabs.close_page_finish(page, True)
                self.after_close()
            else:
                self.tabs.close_page_finish(page, False)
                self.closing_all = False

        d.connect("response", answered)
        d.present(self)
        return True

    def after_close(self) -> None:
        if self.tabs.get_n_pages() == 0:
            if self.closing_all:
                self.destroy()
            else:
                self.new_doc()
        elif self.closing_all:
            GLib.idle_add(lambda: (self.close(), False)[1])

    def closing(self, *_a) -> bool:
        dirty = [d for d in self.docs() if d.dirty]
        if not dirty:
            for d in self.docs():
                d.drop_draft()
            return False
        self.closing_all = True
        self.tabs.set_selected_page(dirty[0].page)
        self.tabs.close_page(dirty[0].page)
        return True

    # header, footer, outline

    def sync(self) -> None:
        d = self.doc()
        self.title_w.set_title(("• " if d and d.dirty else "") + (d.title if d else "Curodemic Text"))
        self.title_w.set_subtitle(str(d.path.parent).replace(str(Path.home()), "~", 1) if d and d.path else "")
        self.save_button.set_sensitive(bool(d and (d.dirty or d.path is None)))
        if d is not None and self.find_bar.get_search_mode():
            self.find_changed()
        self.foot()
        if self.split.get_show_sidebar():
            self.fill_outline()

    def foot(self) -> None:
        d = self.doc()
        if d is None:
            self.foot_left.set_label("")
            self.foot_right.set_label("")
            return
        it = d.buffer.get_iter_at_mark(d.buffer.get_insert())
        self.foot_left.set_label(count(d.text(), d.lang if d.path else ""))
        self.foot_right.set_label(f"{LANG_NAMES.get(d.lang if d.path else '', 'Plain Text')}    Ln {it.get_line() + 1}, Col {it.get_line_offset() + 1}")

    def fill_outline(self) -> None:
        while (c := self.out_box.get_first_child()) is not None:
            self.out_box.remove(c)
        d = self.doc()
        if d is None or not self.split.get_show_sidebar():
            return
        items = outline(d.text(), d.lang)
        if not items:
            self.out_box.append(Gtk.Label(label="No Outline", css_classes=["dim-label"], margin_top=24))
            return
        low = min(i[0] for i in items)
        for level, label, offset in items[:2000]:
            b = Gtk.Button(label=label, css_classes=["flat", "ct-out"], margin_start=(level - low) * 12)
            b.get_child().set_xalign(0)
            b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            b.connect("clicked", lambda _b, o=offset, d=d: self.go_to(d, o))
            self.out_box.append(b)

    def go_to(self, d: Doc, offset: int) -> None:
        it = d.buffer.get_iter_at_offset(offset)
        d.buffer.place_cursor(it)
        d.view.scroll_to_iter(it, 0.1, True, 0, 0.1)
        d.view.grab_focus()

    def set_numbers(self, value: bool) -> None:
        cfg = config.load()
        cfg.text_numbers = value
        config.save(cfg)
        for d in self.docs():
            d.view.set_show_line_numbers(value)

    def set_wrap(self, value: bool) -> None:
        cfg = config.load()
        cfg.text_wrap = value
        config.save(cfg)
        for d in self.docs():
            d.view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR if value else Gtk.WrapMode.NONE)

    # find and replace

    def show_find(self, replace: bool) -> None:
        d = self.doc()
        if d is None:
            return
        got = d.buffer.get_selection_bounds()
        if got:
            sel = d.buffer.get_text(got[0], got[1], True)
            if "\n" not in sel:
                self.find_entry.set_text(sel)
        self.replace_row.set_visible(replace)
        self.find_bar.set_search_mode(True)
        (self.replace_entry if replace and self.find_entry.get_text() else self.find_entry).grab_focus()

    def find_changed(self) -> None:
        d = self.doc()
        if d is None:
            return
        s = d.search.get_settings()
        s.set_case_sensitive(self.case.get_active())
        s.set_search_text(self.find_entry.get_text() or None)
        s.set_wrap_around(True)
        GLib.timeout_add(60, lambda: (self.show_count(), False)[1])

    def show_count(self) -> None:
        d = self.doc()
        n = d.search.get_occurrences_count() if d else 0
        self.matches.set_label("" if not self.find_entry.get_text() else ("No matches" if n == 0 else f"{n}" if n > 0 else ""))

    def find_step(self, forward: bool) -> None:
        d = self.doc()
        if d is None or not self.find_entry.get_text():
            return
        b = d.buffer
        got = b.get_selection_bounds()
        start = (got[1] if forward else got[0]) if got else b.get_iter_at_mark(b.get_insert())
        ok, a, z, _wrapped = d.search.forward(start) if forward else d.search.backward(start)
        if ok:
            b.select_range(a, z)
            d.view.scroll_to_iter(a, 0.2, False, 0, 0)

    def replace_one(self) -> None:
        d = self.doc()
        if d is None or not self.find_entry.get_text():
            return
        got = d.buffer.get_selection_bounds()
        if got:
            try:
                d.search.replace(got[0], got[1], self.replace_entry.get_text(), -1)
            except GLib.Error:
                pass
        self.find_step(True)

    def replace_all(self) -> None:
        d = self.doc()
        if d is None or not self.find_entry.get_text():
            return
        try:
            n = d.search.replace_all(self.replace_entry.get_text(), -1)
        except GLib.Error:
            n = 0
        self.toast(f"{n} replaced")

    # files

    def recent_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, width_request=300)
        pop.set_child(Gtk.ScrolledWindow(child=box, propagate_natural_height=True, max_content_height=420, hscrollbar_policy=Gtk.PolicyType.NEVER))

        def fill(*_a) -> None:
            while (c := box.get_first_child()) is not None:
                box.remove(c)
            items = [i for i in Gtk.RecentManager.get_default().get_items()
                     if i.get_uri().startswith("file://") and Path(i.get_uri_display() or "").suffix.lower() in TEXT_SUFFIXES and i.exists()]
            items.sort(key=lambda i: i.get_modified().to_unix() if i.get_modified() else 0, reverse=True)
            for i in items[:15]:
                p = Path(i.get_uri_display())
                b = Gtk.Button(css_classes=["flat"])
                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                inner.append(Gtk.Label(label=p.name, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE))
                inner.append(Gtk.Label(label=str(p.parent).replace(str(Path.home()), "~", 1), xalign=0, css_classes=["dim-label", "caption"],
                                       ellipsize=Pango.EllipsizeMode.START))
                b.set_child(inner)
                b.connect("clicked", lambda _b, p=p: (pop.popdown(), self.open_path(p)))
                box.append(b)
            if not items:
                box.append(Gtk.Label(label="No Recent Files", css_classes=["dim-label"], margin_top=12, margin_bottom=12))

        pop.connect("show", fill)
        return pop

    def open_dialog(self) -> None:
        d = Gtk.FileDialog(title="Open")
        f = Gtk.FileFilter(name="Text Files")
        for s in TEXT_SUFFIXES:
            f.add_pattern("*" + s)
        everything = Gtk.FileFilter(name="All Files")
        everything.add_pattern("*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)
        filters.append(everything)
        d.set_filters(filters)
        cur = self.doc()
        if cur and cur.path:
            d.set_initial_folder(Gio.File.new_for_path(str(cur.path.parent)))

        def done(dialog, res) -> None:
            try:
                got = dialog.open_multiple_finish(res)
            except GLib.Error:
                return
            for i in range(got.get_n_items()):
                p = got.get_item(i).get_path()
                if p:
                    self.open_path(Path(p))

        d.open_multiple(self, None, done)

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=esc(text), timeout=3))

    def keys(self) -> None:
        from .widgets import shortcuts_dialog

        shortcuts_dialog([("Files", [("Open", "<Control>o"), ("New", "<Control>n"), ("Save", "<Control>s"), ("Save as", "<Control><Shift>s"),
                                     ("Close tab", "<Control>w")]),
                          ("Find", [("Find", "<Control>f"), ("Find and replace", "<Control>h"), ("Next", "<Control>g"),
                                    ("Previous", "<Control><Shift>g")]),
                          ("View", [("Outline", "F9")])]).present(self)

    def about(self) -> None:
        from .. import __version__

        Adw.AboutDialog(application_name="Curodemic Text", application_icon="org.curo.Curodemic", version=__version__).present(self)


class TextApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        q = Gio.SimpleAction.new("quit", None)
        q.connect("activate", lambda *_: [w.close() for w in self.get_windows()])
        self.add_action(q)
        self.set_accels_for_action("app.quit", ["<Control>q"])

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        from .curodemic import register_fonts
        from .widgets import app_icon

        register_fonts()
        GtkSource.init()
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        app_icon("org.curo.Curodemic")

    def window(self) -> TextWindow:
        return next((w for w in self.get_windows() if isinstance(w, TextWindow)), None) or TextWindow(self)

    def do_activate(self) -> None:
        w = self.window()
        if not w.docs():
            w.new_doc()
        w.present()

    def do_open(self, files, _n, _hint) -> None:
        w = self.window()
        for f in files:
            if f.get_path():
                w.open_path(Path(f.get_path()))
        if not w.docs():
            w.new_doc()
        w.present()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not new_enough():
        raise SystemExit(f"Curodemic Text needs libadwaita 1.7 or newer (this system has {Adw.MAJOR_VERSION}.{Adw.MINOR_VERSION}).")
    return TextApp().run([sys.argv[0], *[a for a in argv if not a.startswith("-")]])


if __name__ == "__main__":
    raise SystemExit(main())
