"""Curoread's window against a fake server: the places (Home, Browse, Reading, its own collections), a series opened as an
album, parts switched off, offline from the kept list, and a manga read right to left from its kept archive."""

import itertools
import time
import zipfile

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

_ids = itertools.count()

PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def settle(seconds=0.3):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)


def wait_for(cond, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not cond():
        settle(0.05)
    return cond()


def item(uid, title, type="book", series="", volume="", status="", frac=0, files=("epub",)):
    return {"uid": uid, "title": title, "type": type, "authors": ["A"], "year": "2020", "series": series, "volume": volume, "tags": [],
            "status": status, "read_fraction": frac, "read_at": "2026-12-25" if frac else None, "added_at": "2026-12-01", "cover": "",
            "files": [{"edition": "", "format": f} for f in files]}


LIB = {"items": [item("b1", "Solenoid", frac=0.4), item("m1", "Saga 1", "manga", "Saga", "1", frac=1, files=("cbz",)),
                 item("m2", "Saga 2", "manga", "Saga", "2", files=("cbz",))],
       "collections": [{"uid": "k1", "name": "Mine", "part": "read", "rules": None, "entries": ["b1"]}]}


class Api:
    def __init__(self):
        self.t = self
        self.down = False
        self.places = []

    def request(self, method, path, query=None, body=None):
        from curo_desktop.api import Unreachable

        if self.down:
            raise Unreachable("down")
        return LIB

    def media_position(self, uid, body=None):
        self.places.append((uid, body["fraction"]))


@pytest.fixture()
def api(monkeypatch):
    from curo_desktop.curodemic import library

    a = Api()
    monkeypatch.setattr(library.Library, "api", lambda self: a)
    return a


def walk(w):
    out, c = [w], w.get_first_child()
    while c is not None:
        out += walk(c)
        c = c.get_next_sibling()
    return out


def make_win():
    from curo_desktop.gui import curoread as C

    Adw.init()
    app = Adw.Application(application_id=f"org.curo.TestCuroread{next(_ids)}")
    app.register(None)
    w = C.Win(app)
    assert wait_for(lambda: w.loaded)
    return w


def place_keys(w):
    return [r.key for r in w.places if isinstance(r, Gtk.ListBoxRow)]


def test_places_and_pages(api):
    w = make_win()
    assert place_keys(w) == ["home", "browse", "kind:book", "kind:manga", "reading", "collection:k1"], "a kind with nothing has no place"
    w.go("browse")
    flow = w.pages.get_visible_child().box.get_last_child()
    assert isinstance(flow, Gtk.FlowBox)
    units = [c.unit for c in flow]
    assert len(units) == 2 and units[1]["series"] == "Saga", "the series is one cover"
    w.go("series:Saga")
    assert w.pages.get_visible_child().key == "series:Saga" and w.back_button.get_visible()
    w.back()
    assert w.where == "browse"
    w.go("kind:manga")
    page = w.pages.get_visible_child()
    assert page.key == "kind:manga" and [u["series"] for u in (c.unit for c in page.box.get_last_child())] == ["Saga"]
    w.destroy()


def test_a_big_shelf_builds_its_covers_as_it_scrolls_and_a_title_without_spaces_keeps_the_grid(api):
    from curo_desktop.gui import curoread as C

    many = [item(f"x{n}", f"Book {n}") for n in range(300)] + [item("long", "<CEF2EFE5F7E0F2EEEA20F4E0EAF1E020EDE020E2F1FE20F1F2F0E0EDE8F6F3>")]
    LIB["items"], kept = many, LIB["items"]
    try:
        w = make_win()
        w.set_default_size(1100, 760)
        w.present()
        w.go("browse")
        page = w.pages.get_visible_child()
        flow = page.box.get_last_child()
        assert len(list(flow)) == C.STEP, "only the first covers are built at once"
        widest = max(c.measure(Gtk.Orientation.HORIZONTAL, -1)[0] for c in flow)
        assert widest < 200, "one unbreakable title would make every cover as wide as itself: one per row"
        adj = page.get_vadjustment()
        adj.set_upper(10000)
        adj.set_value(adj.get_upper())
        page.more(adj)
        assert len(list(flow)) == 301, "scrolled to the end, the rest come"
        w.destroy()
    finally:
        LIB["items"] = kept


def test_parts_switch_off(api):
    from curo_desktop import config

    cfg = config.load()
    cfg.curoread.update(home=False, reading=False, collections=False)
    config.save(cfg)
    w = make_win()
    assert place_keys(w) == ["browse", "kind:book", "kind:manga"] and w.where == "browse"
    w.destroy()


def test_offline_shows_the_kept_list(api):
    make_win().destroy()
    api.down = True
    w = make_win()
    assert not w.shelf.fresh and len(w.shelf.items) == 3 and w.body.get_visible_child_name() == "main"
    w.destroy()


def test_a_manga_reads_right_to_left_from_its_archive(api):
    from curo_desktop.curoread import files

    p = files.folder() / "saga2.cbz"
    with zipfile.ZipFile(p, "w") as z:
        for n in (1, 2, 3):
            z.writestr(f"{n}.png", PNG)
    files._save_index({"m2": {"name": p.name, "format": "cbz", "title": "Saga 2", "size": p.stat().st_size}})
    w = make_win()
    w.open_item(w.shelf.get("m2"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: page.names == ["1.png", "2.png", "3.png"])
    assert page.rtl and page.n == 0
    page.turn(-1, screen=True)  # the left side goes forward in a manga
    assert page.n == 1
    page.send_place()
    assert wait_for(lambda: ("m2", round(2 / 3, 5)) in api.places)
    w.destroy()


def test_a_comic_reads_from_the_keyboard(api):
    """István, 2026-12-27: turn pages from the keyboard; Escape goes back to the shelf."""
    from gi.repository import Gdk

    from curo_desktop.curoread import files

    p = files.folder() / "saga2.cbz"
    with zipfile.ZipFile(p, "w") as z:
        for n in (1, 2, 3):
            z.writestr(f"{n}.png", PNG)
    files._save_index({"m2": {"name": p.name, "format": "cbz", "title": "Saga 2", "size": p.stat().st_size}})
    w = make_win()
    w.open_item(w.shelf.get("m2"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: len(page.names) == 3)
    none = Gdk.ModifierType(0)
    assert page.key(None, Gdk.KEY_Home, 0, none) and page.n == 0  # it may open where the last reading stopped
    assert page.key(None, Gdk.KEY_space, 0, none) and page.n == 1
    assert page.key(None, Gdk.KEY_space, 0, Gdk.ModifierType.SHIFT_MASK) and page.n == 0
    assert page.key(None, Gdk.KEY_End, 0, none) and page.n == 2
    assert page.key(None, Gdk.KEY_Page_Up, 0, none) and page.n == 1
    assert page.key(None, Gdk.KEY_w, 0, none) and page.fit == "width"
    assert page.key(None, Gdk.KEY_p, 0, none) and page.fit == "page"
    assert not page.key(None, Gdk.KEY_q, 0, none)
    assert page.key(None, Gdk.KEY_Escape, 0, none)
    settle()
    assert w.nav.get_visible_page() is not page
    w.destroy()


def test_a_book_pages_a_screen_at_a_time_and_rolls_into_the_next_chapter(api, monkeypatch):
    from gi.repository import Gdk

    from curo_desktop.curodemic import library

    text = "\n\n".join(f"Paragraph {i} " + "words " * 40 for i in range(200))
    monkeypatch.setattr(library.Library, "contents", lambda self, uid: {"items": [{"section": "s1", "title": "One", "words": 1},
                                                                                {"section": "s2", "title": "Two", "words": 1}]})
    monkeypatch.setattr(library.Library, "reading", lambda self, uid: {"highlights": []})
    monkeypatch.setattr(library.Library, "section", lambda self, uid, sec: text)
    w = make_win()
    w.set_default_size(900, 700)
    w.present()
    w.open_item(w.shelf.get("b1"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: page.stack.get_visible_child_name() == "text")
    page.key(None, Gdk.KEY_Home, 0, Gdk.ModifierType.CONTROL_MASK)  # the first chapter
    assert wait_for(lambda: page.n == 0 and page.stack.get_visible_child_name() == "text")
    settle()
    adj = page.scroll.get_vadjustment()
    assert wait_for(lambda: adj.get_upper() > adj.get_page_size() * 2)
    page.key(None, Gdk.KEY_space, 0, Gdk.ModifierType(0))
    assert page.n == 0 and adj.get_value() > 0
    page.key(None, Gdk.KEY_End, 0, Gdk.ModifierType(0))
    page.key(None, Gdk.KEY_space, 0, Gdk.ModifierType(0))
    assert page.n == 1
    assert wait_for(lambda: page.stack.get_visible_child_name() == "text")
    page.key(None, Gdk.KEY_BackSpace, 0, Gdk.ModifierType(0))  # at the top: back into the end of chapter one
    assert page.n == 0 and page.resume == 1.0
    w.destroy()


def test_the_contents_are_a_sidebar_with_chapter_names_for_file_names(api, monkeypatch):
    """István, 2026-12-27: the contents were "very wrong" (a drop-down of index_split_008...); a sidebar as in Foliate."""
    from curo_desktop.curodemic import library

    items = [{"section": 0, "title": "index_split_002", "passages": 1}, {"section": 1, "title": "index_split_008", "passages": 90},
             {"section": 2, "title": "Introduction", "passages": 4}, {"section": 3, "title": "index_split_009", "passages": 50}]
    monkeypatch.setattr(library.Library, "contents", lambda self, uid: {"items": items})
    monkeypatch.setattr(library.Library, "reading", lambda self, uid: {"highlights": []})
    monkeypatch.setattr(library.Library, "section", lambda self, uid, sec: "Words. " * 50)
    w = make_win()
    w.set_default_size(1100, 700)
    w.present()
    w.open_item(w.shelf.get("b1"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: page.stack.get_visible_child_name() == "text")
    labels = []
    r = page.toc.get_first_child()
    while r is not None:
        labels.append(r.get_child().get_label())
        r = r.get_next_sibling()
    assert labels == ["Chapter 1", "Introduction", "Chapter 2"]
    from gi.repository import Gdk

    page.key(None, Gdk.KEY_F9, 0, Gdk.ModifierType(0))
    assert page.side.get_show_sidebar()
    page.toc_picked(2)
    assert page.n == 2 and page.toc.get_selected_row().n == 2


def test_the_sidebar_lists_annotations_bookmarks_and_finds_as_foliate(api, monkeypatch):
    from curo_desktop.curodemic import library

    items = [{"section": 0, "title": "One", "passages": 5}, {"section": 1, "title": "Two", "passages": 5}]
    monkeypatch.setattr(library.Library, "contents", lambda self, uid: {"items": items})
    monkeypatch.setattr(library.Library, "reading", lambda self, uid: {
        "highlights": [{"uid": "h1", "quote": "green door", "section": 1, "color": "blue"}],
        "bookmarks": [{"uid": "m1", "section": 0, "fraction": 0.5, "label": "Halfway"}]})
    monkeypatch.setattr(library.Library, "section", lambda self, uid, sec: ("Words here. " * 200) + (" the green door " if sec == 1 else ""))
    monkeypatch.setattr(library.Library, "search", lambda self, uid, q: [{"hit": 3, "snippet": "the green door", "section": 1, "title": "Two"}])
    made = []
    monkeypatch.setattr(library.Library, "bookmark", lambda self, uid, s, f, label: made.append((s, label)) or {"uid": "m2", "section": s, "fraction": f, "label": label})
    w = make_win()
    w.set_default_size(1100, 700)
    w.present()
    w.open_item(w.shelf.get("b1"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: page.stack.get_visible_child_name() == "text")
    assert page.notes_stack.get_visible_child_name() == "some" and page.marks_stack.get_visible_child_name() == "some"
    page.go_to(page.notes_list.get_row_at_index(0).place)
    assert wait_for(lambda: page.n == 1 and page.stack.get_visible_child_name() == "text")
    page.find_entry.set_text("green door")
    page.find()
    assert wait_for(lambda: page.found_stack.get_visible_child_name() == "some")
    b = page.buffer
    b.select_range(b.get_iter_at_offset(12), b.get_iter_at_offset(30))
    page.bookmark_selection()  # the bookmark is in the selection's menu (István, 2026-12-27)
    assert wait_for(lambda: made and page.marks_list.get_row_at_index(1) is not None)
    from curo_desktop.curoread import lookup

    monkeypatch.setattr(lookup, "define", lambda word, lang="en": [{"language": "English", "part": "Noun", "meanings": ["an opening"]}])
    b.select_range(b.get_iter_at_offset(0), b.get_iter_at_offset(5))
    page.define()
    assert page.pop_stack.get_visible_child_name() == "look"
    assert wait_for(lambda: any(isinstance(c, Gtk.Label) and c.get_label() == "1. an opening" for c in walk(page.look_body)))
    assert not hasattr(page, "pin") and not hasattr(page, "mark_button"), "no pin, no bookmark in the header"


def test_the_books_own_contents_show_nested_and_open_inside_a_section(api, monkeypatch):
    from curo_desktop.curodemic import library

    items = [{"section": 0, "title": "Part One", "passages": 50, "level": 0}, {"section": 1, "title": "Part Two", "passages": 50, "level": 0}]
    toc = [{"title": "Part One", "level": 0, "section": 0, "fraction_in_section": 0},
           {"title": "1. The Lake", "level": 1, "section": 0, "fraction_in_section": 0.5},
           {"title": "Part Two", "level": 0, "section": 1, "fraction_in_section": 0}]
    monkeypatch.setattr(library.Library, "contents", lambda self, uid: {"items": items, "toc": toc})
    monkeypatch.setattr(library.Library, "reading", lambda self, uid: {"highlights": []})
    monkeypatch.setattr(library.Library, "section", lambda self, uid, sec: "\n\n".join("Words go on. " * 30 for _ in range(60)))
    w = make_win()
    w.set_default_size(1100, 700)
    w.present()
    w.open_item(w.shelf.get("b1"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: page.stack.get_visible_child_name() == "text")
    rows = [page.toc.get_row_at_index(i) for i in range(3)]
    assert [r.get_tooltip_text() for r in rows] == ["Part One", "1. The Lake", "Part Two"]
    assert rows[1].get_child().get_margin_start() == 14
    page.toc_picked(rows[1].n, rows[1].fraction)
    adj = page.scroll.get_vadjustment()
    assert wait_for(lambda: adj.get_value() > 0.3 * (adj.get_upper() - adj.get_page_size()))


def test_the_aa_menu_sets_line_height_spacing_width_and_justify(api, monkeypatch):
    from curo_desktop import config
    from curo_desktop.curodemic import library

    monkeypatch.setattr(library.Library, "contents", lambda self, uid: {"items": [{"section": 0, "title": "One", "passages": 5}]})
    monkeypatch.setattr(library.Library, "reading", lambda self, uid: {"highlights": []})
    monkeypatch.setattr(library.Library, "section", lambda self, uid, sec: "Words go on. " * 300)
    w = make_win()
    w.present()
    w.open_item(w.shelf.get("b1"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: page.stack.get_visible_child_name() == "text")
    wrap = page.view.get_pixels_inside_wrap()
    for _ in range(3):
        page.steppers["line"].get_last_child().emit("clicked")
    assert config.load().curoread_line == 1.8 and page.view.get_pixels_inside_wrap() > wrap
    page.steppers["width"].get_first_child().get_next_sibling().emit("clicked")
    assert page.clamp.get_maximum_size() == 660
    page.steppers["letters"].get_last_child().emit("clicked")
    assert config.load().curoread_letters == 0.5
    page.justify.set_active(True)
    assert page.view.get_justification() == Gtk.Justification.FILL
    page.reset_layout()
    assert page.clamp.get_maximum_size() == 720 and config.load().curoread_line == 1.5 and not config.load().curoread_justify


def test_ctrl_f_in_a_book_finds_in_the_book(api, monkeypatch):
    from curo_desktop.curodemic import library

    monkeypatch.setattr(library.Library, "contents", lambda self, uid: {"items": [{"section": 0, "title": "One", "passages": 5}]})
    monkeypatch.setattr(library.Library, "reading", lambda self, uid: {"highlights": []})
    monkeypatch.setattr(library.Library, "section", lambda self, uid, sec: "Words go on. " * 300)
    w = make_win()
    w.set_default_size(1100, 700)
    w.present()
    w.open_item(w.shelf.get("b1"))
    page = w.nav.get_visible_page()
    assert wait_for(lambda: page.stack.get_visible_child_name() == "text")
    w.activate_action("win.find", None)
    assert page.side.get_show_sidebar() and page.find_button.get_active()
    assert page.side_stack.get_visible_child_name() == "found"
