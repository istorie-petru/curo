"""Curodemic's window: places, the list, a note written and saved as a file, links, reading without marks, the parts that can
be switched off, a highlight made offline, the quick note that never loses text, tabs and the split with To Note citing its book,
and Curodemic Text for files outside the notes folder."""

import itertools
import time

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

_ids = itertools.count()


def settle(seconds=0.05):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)


def widgets(w):
    out, child = [w], w.get_first_child()
    while child is not None:
        out += widgets(child)
        child = child.get_next_sibling()
    return out


@pytest.fixture()
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop import config
    from curo_desktop.curodemic.store import Store
    from curo_desktop.gui import curodemic as C

    root = tmp_path / "Notes"
    root.mkdir()
    s = Store(root)
    s.create("Alpha", "Thesis", "Note", body="## One\n\nSee [[Beta]].\n")
    s.create("Beta", "Thesis/Chapter 1", body="Words.\n")
    cfg = config.load()
    cfg.curodemic_folder = str(root)
    config.save(cfg)
    Adw.init()
    app = Adw.Application(application_id=f"org.curo.TestCurodemic{next(_ids)}")
    app.register(None)
    w = C.Win(app)
    yield w
    w.destroy()


def test_parts_switch_off(win):
    from curo_desktop import config

    cfg = config.load()
    cfg.curodemic.update(books=False, tags=False, quick=False)
    config.save(cfg)
    win.reload()
    keys = [r.key[0] for r in widgets(win.places) if isinstance(r, Gtk.ListBoxRow)]
    assert "books" not in keys and "tag" not in keys and "quick" not in keys and "folders" not in keys


def test_a_highlight_made_offline_waits_and_is_sent_later(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.api import Unreachable
    from curo_desktop.cache import Cache
    from curo_desktop.curodemic import library

    class Down:
        def media_add_highlight(self, uid, body):
            raise Unreachable("down")

        def media_reading(self, uid):
            raise Unreachable("down")

    lib = library.Library(lambda: Down())
    h = lib.highlight("book1", "  a quote  ", 3)
    assert h["quote"] == "a quote" and h["uid"]
    waiting = [e for e in Cache().outbox() if e["kind"] == "highlights"]
    assert len(waiting) == 1 and waiting[0]["uid"] == "book1"
    assert [x["quote"] for x in lib.reading("book1")["highlights"]] == ["a quote"], "shown at once, offline"
    sent = []

    class Up:
        def media_add_highlight(self, uid, body):
            sent.append((uid, body["uid"]))

    from curo_desktop.secretary import sync

    sync.push(Up(), Cache())
    assert sent == [("book1", h["uid"])] and not [e for e in Cache().outbox() if e["kind"] == "highlights"]
    assert [x["quote"] for x in library._read("books/book1/reading.json")["highlights"]] == ["a quote"]


def test_a_book_read_once_reads_again_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.api import Unreachable
    from curo_desktop.curodemic import library

    class Up:
        def book_contents(self, uid):
            return {"kind": "chapters", "items": [{"section": 0, "title": "One", "passages": 2}]}

        def read_book(self, uid, section=None, hit=None, before=1, after=1):
            if section is not None:
                return {"text": "first", "first_hit": 0, "last_hit": 0, "next_hit": 1}
            return {"text": "second", "first_hit": 1, "last_hit": 1}

    assert library.Library(lambda: Up()).section("b", 0) == "first\n\nsecond", "a long chapter comes in a few reads"

    class Down:
        def __getattr__(self, name):
            def fail(*a, **k):
                raise Unreachable("down")
            return fail

    assert library.Library(lambda: Down()).section("b", 0) == "first\n\nsecond"
    with pytest.raises(library.Offline):
        library.Library(lambda: Down()).section("b", 1)


def test_quick_note_never_loses_text(win):
    from curo_desktop.gui import curodemic as C

    q = C.QuickWindow(win.get_application(), win.store)
    q.editor.buffer.set_text("Idea title\nthe rest")
    q.finish()
    assert (win.store.root / "Quick Notes" / "Idea title.md").read_text().endswith("the rest\n")
    q2 = C.QuickWindow(win.get_application(), win.store)
    q2.editor.buffer.set_text("gone")
    q2.discard()
    assert not (win.store.root / "Quick Notes" / "gone.md").exists()
    q3 = C.QuickWindow(win.get_application(), win.store)
    q3.present()
    q3.editor.buffer.set_text("Closed by the window manager")
    q3.close()
    settle()
    assert (win.store.root / "Quick Notes" / "Closed by the window manager.md").exists()


def test_saved_links_and_a_computer_paired_before_they_were_allowed(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.api import ApiError
    from curo_desktop.curodemic import library

    class Up:
        def list_links(self):
            return {"items": [{"uid": "l1", "title": "Lorem", "url": "https://example.org/a", "keywords": "x"}]}

    assert library.Library(lambda: Up()).links() == ([{"uid": "l1", "title": "Lorem", "url": "https://example.org/a", "site": None,
                                                         "created_at": None}], True)

    class Old:
        def list_links(self):
            raise ApiError(403, "forbidden", "This token cannot read feeds")

    with pytest.raises(library.ConnectAgain):
        library.Library(lambda: Old()).links()


def test_quick_notes_written_without_a_folder_come_in_later_and_a_switched_off_place_is_left(win):
    from curo_desktop import config, paths
    from curo_desktop.gui import curodemic as C

    waiting = paths.data_dir() / "quick-notes"
    waiting.mkdir(parents=True, exist_ok=True)
    (waiting / "20261225-101010.md").write_text("Waited\nsince the morning")
    win.place = ("quick", C.QUICK)
    cfg = config.load()
    cfg.curodemic["quick"] = False
    config.save(cfg)
    win.reload()
    assert (win.store.root / "Quick Notes" / "Waited.md").exists() and not list(waiting.glob("*.md"))
    assert win.place[0] != "quick"


def titles_in(win):
    return [r.get_title() for r in win.library_view.rows() if isinstance(r, Adw.ActionRow)]


def test_a_book_the_library_reads_opens_beside_a_note(win):
    from curo_desktop.curodemic import library
    from curo_desktop.curoread import shelf

    library._keep(shelf.KEPT, {"items": [
        {"uid": "b9", "title": "Reading now", "type": "book", "files": [{"format": "epub"}], "read_fraction": 0.3, "read_at": "2026-12-26"},
        {"uid": "a9", "title": "An article", "type": "article-journal", "files": [{"format": "pdf"}], "added_at": "2026-12-20"},
        {"uid": "c9", "title": "A comic", "type": "comic", "files": [{"format": "cbz"}]},
        {"uid": "n9", "title": "No file", "type": "book", "files": []}], "collections": []})
    books = dict(win.choices())["Books and Articles"]
    assert [b[0] for b in books] == ["Reading now", "An article"]


def test_places_and_the_list(win):
    keys = [r.key for r in widgets(win.places) if isinstance(r, Gtk.ListBoxRow)]
    assert ("quick", "Quick Notes") in keys and ("books", "") not in keys, "the Library's shelves, off by default"
    assert not any(k[0] in ("folders", "folder") for k in keys), "no folders: notes are found by space and tag (István, 2026-12-27)"
    from curo_desktop import config

    cfg = config.load()
    cfg.curodemic.update(books=True)
    config.save(cfg)
    win.reload()
    assert ("books", "") in [r.key for r in widgets(win.places) if isinstance(r, Gtk.ListBoxRow)]
    win.place = ("tag", "method")
    win.library_view.refresh()


def test_a_note_opens_in_its_own_tab_once_and_is_written_to_its_file(win):
    from curo_desktop.gui import curodemic as C

    page = win.open_note(win.store.by_title("Alpha"))
    assert isinstance(page, C.NoteView) and win.tabs.get_n_pages() == 2
    assert win.open_note(win.store.by_title("Alpha")) is page and win.tabs.get_n_pages() == 2, "opened again: the same tab"
    page.editor.buffer.insert(page.editor.buffer.get_end_iter(), "More text.\n")
    assert page.stats.get_label().endswith("Saving…")
    page.save_now()
    assert "More text." in (win.store.root / "Thesis" / "Alpha.md").read_text()
    assert page.stats.get_label().endswith("Saved")
    page.set_meta("tags", ["method"])
    assert "tags: [method]" in (win.store.root / "Thesis" / "Alpha.md").read_text()
    assert page.meta_text().startswith("Note  ·  #method  ·  ")


def test_a_link_opens_its_note_and_reading_shows_endnotes(win):
    from curo_desktop.curodemic import sources
    from curo_desktop.gui import curodemic as C

    page = win.open_note(win.store.by_title("Alpha"))
    page.open_link("Beta")
    assert win.active_view().note.title == "Beta"
    (win.store.root / "sources.bib").write_text("@book{auctor2021,\n  author = {Auctor, Lorem},\n  title = {Lorem Ipsum},\n"
                                                "  date = {2021},\n  publisher = {Dolor},\n  location = {Roma},\n}\n")
    page.editor.buffer.insert(page.editor.buffer.get_end_iter(), "A claim [@auctor2021, 41] and again [@auctor2021, 42].\n")
    page.toggle_read()
    b = page.reader.get_buffer()
    text = b.get_text(b.get_start_iter(), b.get_end_iter(), True)
    assert "##" not in text and "[@" not in text and "Beta" in text and "[[" not in text
    assert "1. Lorem Auctor, Lorem Ipsum (Roma: Dolor, 2021), 41." in text and "2. Ibid., 42." in text
    C.config.save(type(C.config.load())(**{**C.config.load().__dict__, "curodemic_style": "romanian"}))
    page.render()
    text = b.get_text(b.get_start_iter(), b.get_end_iter(), True)
    assert "1. Lorem Auctor, Lorem Ipsum, Roma, Dolor, 2021, p. 41." in text and "2. Ibidem, p. 42." in text
    assert sources.load(win.store.root)["auctor2021"]["title"] == "Lorem Ipsum"
    page.open_link("Gamma")  # a link to a note not written yet makes it
    assert win.store.by_title("Gamma") is not None and win.active_view().note.title == "Gamma"


def test_rename_from_the_title_rewrites_links(win):
    page = win.open_note(win.store.by_title("Beta"))
    page.rename_to("Beta two")
    assert "[[Beta two]]" in win.store.by_title("Alpha").body
    assert page.workspace().page.get_title() == "Beta two"


def test_no_folder_shows_one_calm_page(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "empty"))
    from curo_desktop.gui import curodemic as C

    Adw.init()
    app = Adw.Application(application_id=f"org.curo.TestCurodemic{next(_ids)}")
    app.register(None)
    w = C.Win(app)
    assert [p.get_title() for p in w.library_view.rows() if isinstance(p, Adw.StatusPage)] == ["No Notes Folder"]
    w.destroy()


def test_split_a_book_beside_its_note_and_send_a_passage_with_its_citation(win):
    from curo_desktop.curodemic import sources
    from curo_desktop.gui import curodemic as C

    class Lib:
        def contents(self, uid):
            return {"kind": "pages", "sections": 3}

        def reading(self, uid):
            return {"highlights": []}

        def section(self, uid, n):
            return "Lorem ipsum dolor sit amet, consectetur adipiscing elit."

        def item(self, uid):
            return None

        def place(self, uid, fraction, at=""):
            return True

    win.library = Lib()
    item = {"uid": "plack1", "title": "Lorem Ipsum", "authors": ["Lorem Auctor"], "year": 2021, "type": "book"}
    book = win.open_book(item)
    settle(0.3)
    win.toggle_split(True)
    ws = book.workspace()
    assert ws.split and isinstance(ws.other(book), C.NoteView), "a book splits beside its reading note"
    note = ws.other(book)
    assert note.note.title == "Reading note: Lorem Ipsum" and note.note.meta.get("book") == "plack1"
    book.show(1)
    settle(0.3)
    a = book.buffer.get_iter_at_offset(0)
    z = book.buffer.get_iter_at_offset(11)
    book.buffer.select_range(a, z)
    book.to_note()
    assert "> Lorem ipsum [@auctor2021, 2]" in note.editor.text()
    entry = sources.load(win.store.root)["auctor2021"]
    assert entry["plack_uid"] == "plack1" and entry["authors"] == [{"family": "Auctor", "given": "Lorem"}]
    book.to_note()
    assert list(sources.load(win.store.root)) == ["auctor2021"], "the same book is found again by its Plack id"
    ws.swap()
    assert ws.views[0] is note
    ws.close_half(book)
    assert not ws.split and ws.views == [note]


def test_a_new_tab_offers_what_to_open(win):
    from curo_desktop.gui import curodemic as C

    win.open_note(win.store.by_title("Alpha"))
    page = win.new_tab()
    chooser = page.get_child().views[0]
    assert isinstance(chooser, C.ChooserView)
    rows = [r for r in widgets(chooser) if isinstance(r, Adw.ActionRow)]
    assert "Alpha" in [r.get_title() for r in rows]
    next(r for r in rows if r.get_title() == "Beta").emit("activated")
    assert page.get_child().views[0].note.title == "Beta" and page.get_title() == "Beta"


def test_a_book_page_lists_chapters_in_order(win):
    from curo_desktop.curodemic import bookmaker

    book = bookmaker.make(win.store, "Opus")
    bookmaker.add_chapter(win.store, win.store.get(book.rel), "Second")
    win.place = ("folder", "Opus")
    win.library_view.refresh()
    assert titles_in(win) == ["Opus", "Chapter 1", "Second"]


def test_books_as_covers_or_a_list(win):
    class Lib:
        def items(self, kind):
            return [{"uid": "b1", "title": "Lorem", "authors": ["Ipsum"], "read_fraction": 0.4, "files": ["x.epub"]}], True

        def cover(self, uid, size=300):
            return None

        def style(self, uid):
            return "chicago"

    win.library = Lib()
    win.place = ("books", "")
    win.library_view.refresh()
    settle(0.3)
    flows = [w for w in win.library_view.rows() if isinstance(w, Gtk.FlowBoxChild)]
    assert len(flows) == 1 and flows[0].item["uid"] == "b1"
    win.library_view.grid_button.set_active(False)
    settle(0.3)
    assert titles_in(win) == ["Lorem"]


def test_the_articles_place_shows_saved_links_or_asks_to_connect_again(win):
    from curo_desktop.curodemic import library

    class Lib:
        links_answer = None

        def items(self, kind):
            return [], True

        def links(self):
            if self.links_answer is None:
                raise library.ConnectAgain("403")
            return self.links_answer, True

    lib = Lib()
    win.library = lib
    win.place = ("articles", "")
    win.library_view.refresh()
    settle(0.3)
    assert titles_in(win) == ["Connect This Computer Again to See Saved Links"]
    lib.links_answer = [{"title": "Lorem", "url": "https://example.org/a"}]
    win.library_view.refresh()
    settle(0.3)
    assert titles_in(win) == ["Lorem"]


def test_a_note_removed_in_files_while_open_is_not_written_back(win):
    page = win.open_note(win.store.by_title("Beta"))
    path = page.note.path
    path.unlink()
    win.check_disk()
    assert win.tabs.get_n_pages() == 1 and not path.exists()


def test_curodemic_text_writes_the_file_keeps_drafts_and_asks_on_close(tmp_path, win):
    from curo_desktop.gui import curodemic_text as T

    f = tmp_path / "elsewhere" / "paper.tex"
    f.parent.mkdir()
    f.write_text("\\section{One}\nWords here.\n\\subsection{Two}\n")
    tw = T.TextWindow(win.get_application())
    doc = tw.open_path(f)
    assert doc.lang == "latex" and doc.buffer.get_language().get_id() == "latex"
    assert [i[1] for i in T.outline(doc.text(), "latex")] == ["One", "Two"]
    doc.buffer.insert(doc.buffer.get_end_iter(), "more\n")
    assert doc.dirty and doc.page.get_title() == "• paper.tex"
    doc.write_draft()
    assert doc.read_draft()["text"].endswith("more\n"), "kept as a draft before saving"
    again = T.Doc(tw, f)
    assert again.banner.get_revealed(), "the draft is offered when the file opens again"
    doc.save()
    assert f.read_text().endswith("Two}\nmore\n") and not doc.dirty and doc.read_draft() is None
    assert doc.page.get_title() == "paper.tex"
    doc.buffer.insert(doc.buffer.get_end_iter(), "x")
    tw.tabs.close_page(doc.page)
    settle()
    assert tw.tabs.get_n_pages() >= 1 and doc.get_parent() is not None, "a tab with changes asks before closing"
    bib = tmp_path / "elsewhere" / "refs.bib"
    bib.write_text("@book{k1,\n title={A}}\n@article{k2,\n title={B}}\n")
    d2 = tw.open_path(bib)
    tw.sync()
    assert tw.foot_left.get_label() == "2 entries" and "BibTeX" in tw.foot_right.get_label()
    tw.find_entry.set_text("title")
    tw.replace_entry.set_text("TITLE")
    tw.find_changed()
    tw.replace_all()
    assert d2.text().count("TITLE") == 2
    tw.destroy()


def test_the_reading_place_is_shared_with_plack_and_waits_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.api import Unreachable
    from curo_desktop.curodemic import library

    sent = []

    class Down:
        def media_position(self, uid, body):
            raise Unreachable("down")

        def media_reading(self, uid):
            raise Unreachable("down")

    assert library.Library(lambda: Down()).place("b1", 0.4, "2026-12-25T10:00:00+00:00") is False

    class Up:
        def media_position(self, uid, body):
            sent.append((uid, body))

        def media_reading(self, uid):
            return {"highlights": [], "bookmarks": [], "position": {"cfi": "epubcfi(/6/2)", "fraction": 0.1, "updated_at": "2026-12-24T10:00:00+00:00"}}

    got = library.Library(lambda: Up()).reading("b1")
    assert got["position"]["fraction"] == 0.4, "the newer place read here wins over the older one on the server"
    assert sent == [("b1", {"cfi": "", "fraction": 0.4, "at": "2026-12-25T10:00:00+00:00"})], "and is sent once reached"
    assert library._read("books/b1/place.json")["waiting"] is False


def test_a_book_opens_where_it_was_left(win):
    class Lib:
        def contents(self, uid):
            return {"kind": "chapters", "items": [{"section": i, "title": f"Chapter {i + 1}", "passages": 10} for i in range(4)]}

        def reading(self, uid):
            return {"highlights": [], "position": {"cfi": "x", "fraction": 0.6, "updated_at": "2026-12-25T10:00:00+00:00"}}

        def section(self, uid, n):
            return "Lorem ipsum. " * 50

        def place(self, uid, fraction, at=""):
            return True

    win.library = Lib()
    book = win.open_book({"uid": "b9", "title": "Lorem"})
    settle(0.4)
    assert book.n == 2 and book.where.get_label() == "Chapter 3"
    assert 0.5 <= book.fraction() <= 0.75


def test_the_sidebar_is_spaces_with_their_tags(win):
    """István 2026-12-25: as on the web's Notebook, a space holds its tags; a note's space follows its tags (canon 6.1)."""
    win.store.create("Gamma", "Anywhere", meta={"tags": ["method"]})
    win.store.create("Delta", "Unfiled", meta={"space": "Home"})
    win.store.create("Loose", "Unfiled", meta={"tags": ["odd"]})
    win.org = {"spaces": [{"name": "Studies", "icon": "graduation-cap", "color": "blue"}, {"name": "Home", "icon": "", "color": "green"}],
               "tags": [{"name": "method", "space": "Studies", "icon": "", "color": "teal"}]}
    win.changed()
    keys = [r.key for r in widgets(win.places) if isinstance(r, Gtk.ListBoxRow)]
    assert ("space", "Studies") in keys and ("space", "Home") in keys and ("other-tags", "") in keys
    assert ("tag", "method") not in keys, "a space's tags show once it is opened"
    win.expand("Studies")
    win.expand("other-tags")
    keys = [r.key for r in widgets(win.places) if isinstance(r, Gtk.ListBoxRow)]
    assert keys.index(("tag", "method")) == keys.index(("space", "Studies")) + 1 and ("tag", "odd") in keys
    win.place = ("space", "Studies")
    win.library_view.refresh()
    assert titles_in(win) == ["Gamma"]
    win.place = ("space", "Home")
    win.library_view.refresh()
    assert titles_in(win) == ["Delta"]
    win.place = ("unfiled", "Unfiled")
    win.library_view.refresh()
    assert "Delta" not in titles_in(win) and "Gamma" not in titles_in(win) and "Loose" in titles_in(win)
    win.place = ("tag", "method")
    win.new_note()
    made = win.last_note
    assert made.rel.startswith("Studies/method/") and made.tags == ["method"], "a new note starts in <space>/<tag>/"


def test_one_header_row_and_the_desktop_font(win):
    from curo_desktop.gui import curodemic as C

    assert win.title_stack.get_visible_child_name() == "title", "only the Library: the title"
    win.open_note(win.store.by_title("Alpha"))
    assert win.title_stack.get_visible_child_name() == "tabs", "tabs sit in the header bar"
    assert win.tabbar.get_parent() is win.title_stack
    css = C.css()
    assert ".cd-write, .cd-write text { font-family: Literata" not in css
    assert "font-family: " + C.system_font() in css.split(".cd-write text {")[1].split("}")[0]


def test_insert_citation_puts_a_source_or_a_library_entry_at_the_cursor(win):
    from curo_desktop.curodemic import library, sources
    from curo_desktop.curoread import shelf
    from curo_desktop.gui import curodemic as C

    (win.store.root / "sources.bib").write_text("@book{doe2020,\n  title = {A Title},\n  author = {Doe, Jane},\n  year = {2020}\n}\n", encoding="utf-8")
    library._keep(shelf.KEPT, {"items": [{"uid": "p7", "title": "Solenoid", "type": "book", "authors": ["Mircea Cartarescu"], "year": "2015",
                                          "files": []}], "collections": []})
    win.open_note(win.store.by_title("Beta"))
    view = win.active_view()
    view.editor.buffer.place_cursor(view.editor.buffer.get_end_iter())
    picker = C.CitePicker(view)
    picker.search.set_text("doe")
    picker.fill()
    picker.page.set_text("12")
    picker.pick(picker.list.get_row_at_index(0))
    assert view.editor.text().endswith("[@doe2020, 12]")
    picker = C.CitePicker(view)
    picker.search.set_text("solenoid")
    picker.fill()
    picker.pick(picker.list.get_row_at_index(0))
    handle = next(h for h, s in sources.load(win.store.root).items() if s.get("plack_uid") == "p7")
    assert view.editor.text().endswith(f"[@{handle}]"), "the Library entry joined sources.bib"


def test_ctrl_b_i_k_wrap_the_selection_and_unwrap_it_again(win):
    """István, 2026-12-27: a more polished Notes; the usual writing keys."""
    page = win.open_note(win.store.by_title("Alpha"))
    buf = page.editor.buffer
    buf.set_text("say word here")
    buf.select_range(buf.get_iter_at_offset(4), buf.get_iter_at_offset(8))
    page.wrap("**")
    assert buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True) == "say **word** here"
    page.wrap("**")  # the wrapped selection again: unwrapped
    assert buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True) == "say word here"
    buf.place_cursor(buf.get_end_iter())
    page.wrap("[", "](https://)")
    assert buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True) == "say word here[](https://)"
    assert buf.get_iter_at_mark(buf.get_insert()).get_offset() == len("say word here[")


def test_typing_restyles_only_its_paragraph_and_the_outline_scrolls_its_own_page(win):
    """István, 2026-12-27: Notes slow in split view, the outline did nothing. The text view scrolls itself (it no longer
    grows to the note's height), styling after a key covers only the touched paragraph, and a heading's place is reached."""
    page = win.open_note(win.store.by_title("Alpha"))
    ed = page.editor
    assert isinstance(ed.view.get_parent(), Gtk.ScrolledWindow) or isinstance(ed.view.get_parent().get_parent(), Gtk.ScrolledWindow)
    ed.set_text("# Top\n\n" + "words\n\n" * 400 + "## Far\n\nplain\n")
    calls = []
    real = ed.restyle
    ed.restyle = lambda text=None, lo=0, hi=None: (calls.append((lo, hi)), real(text, lo, hi))[1]
    end = ed.buffer.get_end_iter()
    ed.buffer.insert(end, "**bold**\n")
    ed._styled()
    lo, hi = calls[-1]
    assert hi is not None and hi - lo < 200, "only the paragraph typed in"
    b = ed.buffer
    at = ed.text().index("bold")
    assert b.get_iter_at_offset(at).has_tag(b.get_tag_table().lookup("bold"))
    assert b.get_iter_at_offset(2).has_tag(b.get_tag_table().lookup("h1")), "the rest keeps its styling"
    ed.scroll_to(ed.text().index("## Far"))
    assert b.get_iter_at_mark(b.get_insert()).get_offset() == ed.text().index("## Far")


def test_book_covers_stay_a_grid_with_a_title_that_has_no_spaces(win):
    """István, 2026-12-27: covers came one per row; a long unbroken title set every tile's width."""
    items = [{"uid": f"u{k}", "title": "A_very_long_file_name_with_no_spaces_at_all_" * 3 if k == 0 else f"Book {k}", "authors": ["X"]}
             for k in range(8)]
    win.library.cover = lambda uid: None
    flow = win.library_view.covers(items)
    widest = max(c.measure(Gtk.Orientation.HORIZONTAL, -1)[1] for c in [flow.get_child_at_index(k) for k in range(8)])
    assert widest < 200


def test_the_tag_picker_adds_removes_and_makes_tags_like_secretary(win):
    from curo_desktop.gui import curodemic as C

    win.org = {"tags": [{"name": "method", "space": "Thesis", "color": "blue", "icon": "atom"}, {"name": "draft", "space": "", "color": "red"}]}
    got = []
    picker = C.TagPicker(win, ["method"], got.append)
    picker.fill()
    names = [r.tag for r in widgets(picker.list) if isinstance(r, Gtk.ListBoxRow)]
    assert "method" in names and "draft" in names
    picker.toggle("draft")
    picker.toggle("method")
    picker.search.set_text("brand new")
    picker.fill()
    assert picker.list.get_row_at_index(0).tag == "brand new", "what was typed can be added"
    picker.pick_first()
    picker.pop.emit("closed")
    assert got[-1] == ["draft", "brand new"]


def test_the_menu_is_short_and_preferences_add_to_it(win):
    from curo_desktop import config
    from curo_desktop.gui import curodemic as C

    def labels(menu):
        out = []
        for i in range(menu.get_n_items()):
            sec = menu.get_item_link(i, "section")
            out += [sec.get_item_attribute_value(j, "label").get_string() for j in range(sec.get_n_items())]
        return out

    assert "Show in Files" not in labels(C.main_menu()) and len(labels(C.main_menu())) == 8
    cfg = config.load()
    cfg.curodemic["menu:files"] = True
    config.save(cfg)
    assert labels(C.main_menu())[:6][-1] == "Show in Files" or "Show in Files" in labels(C.main_menu())
    page = win.open_note(win.store.by_title("Alpha"))
    kids = []
    c = page.meta.get_first_child()
    while c is not None:
        kids.append(c)
        c = c.get_next_sibling()
    assert len(kids) == 4, "type, tags, date and Details, each its own control"
