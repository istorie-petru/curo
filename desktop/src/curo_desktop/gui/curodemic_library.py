"""Curodemic: the Library tab (notes as a list, books and articles as covers) and Preferences; split from curodemic.py."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

try:
    gi.require_version("GtkSource", "5")
    from gi.repository import GtkSource  # noqa: E402
except (ValueError, ImportError):  # the editor still works as a plain text view
    GtkSource = None

from .. import config  # noqa: E402
from ..curodemic import bookmaker, library  # noqa: E402
from ..curodemic import markdown as md  # noqa: E402
from ..curodemic.store import JOURNAL, QUICK, UNFILED, Note, Store  # noqa: E402
from .widgets import background, esc, status_page  # noqa: E402

from .curodemic import COVER_COLOURS, MENU_EXTRAS, PLACE_ICONS, View, Win, main_menu, notes_root, on, quick_shortcut_on, set_quick_shortcut, wants_curo, when  # noqa: E402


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
