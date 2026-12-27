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
