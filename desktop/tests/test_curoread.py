"""Curoread: what Browse, Reading, a series and a collection hold (as the web's players.js), the kept list for offline, the size
guard on a much shorter list, and copies kept offline (comics read from their archive)."""

import io
import zipfile

import pytest


def item(uid, title, type="book", series="", volume="", status="", frac=0, files=("epub",), added="2026-12-01", read_at=None, year="2020"):
    return {"uid": uid, "title": title, "type": type, "authors": ["A"], "year": year, "series": series, "volume": volume, "tags": [],
            "status": status, "read_fraction": frac, "read_at": read_at, "added_at": added, "cover": "",
            "files": [{"edition": "", "format": f} for f in files]}


ITEMS = [
    item("b1", "Solenoid", frac=0.4, read_at="2026-12-25"),
    item("b2", "Planned only", status="planned", files=()),
    item("b3", "Downloaded, never opened"),
    item("b4", "Set in progress", status="current"),
    item("b5", "Finished", frac=1.0),
    item("b6", "Dropped", status="dropped", frac=0.2),
    item("m1", "Saga 1", type="manga", series="Saga", volume="1", frac=1.0, files=("cbz",)),
    item("m2", "Saga 2", type="manga", series="Saga", volume="2", frac=0.3, files=("cbz",), read_at="2026-12-24"),
    item("m10", "Saga 10", type="comic", series="saga", volume="10", files=("cbz",)),
    item("c1", "Alone in its series", type="comic", series="Lonely", volume="1", files=("cbz",)),
    item("f1", "A film", type="film", files=("mp4",)),
    item("a1", "An article", type="article-journal"),
]
LIB = {"items": ITEMS, "collections": [
    {"uid": "k1", "name": "Mine", "part": "read", "rules": None, "entries": ["b3", "b1", "gone"]},
    {"uid": "k2", "name": "Curotrack's", "part": "", "rules": None, "entries": ["b1"]},
    {"uid": "k3", "name": "Curofinn's", "part": "finn", "rules": None, "entries": ["f1"]}]}


class FakeApi:
    def __init__(self, answer):
        self.answer = answer
        self.t = self

    def request(self, method, path, query=None, body=None):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def shelf_with(answer):
    from curo_desktop.curodemic.library import Library
    from curo_desktop.curoread.shelf import Shelf

    api = FakeApi(answer)
    s = Shelf(Library(lambda: api))
    return s.load(), api


def test_books_articles_comics_and_manga():
    s, _ = shelf_with(LIB)
    assert {i["uid"] for i in s.items} == {"b1", "b2", "b3", "b4", "b5", "b6", "m1", "m2", "m10", "c1", "a1"}, "films are Curofinn's"
    assert [c["uid"] for c in s.collections] == ["k1"], "only Curoread's own collections"


def test_each_kind_has_its_place_and_an_article_never_folds_into_a_series():
    from curo_desktop.curoread import shelf

    s, _ = shelf_with({"items": [*ITEMS, item("a2", "Same journal", type="article-journal", series="Nature"),
                                 item("a3", "Same journal too", type="article", series="Nature")], "collections": []})
    assert [i["uid"] for i in s.of_kind("article")] == ["a1", "a2", "a3"]
    assert [i["uid"] for i in s.of_kind("book")] == ["b1", "b3", "b4", "b5", "b6"], "what has a file"
    assert {i["uid"] for i in s.of_kind("manga")} == {"m1", "m2"} and [i["uid"] for i in s.of_kind("comic")] == ["m10", "c1"]
    assert all("item" in u for u in shelf.units(s.of_kind("article")))
    assert shelf.kind_name(s.get("a1")) == "Article" and shelf.best_format(s.get("a1")) == "epub"


def test_browse_holds_what_has_a_file():
    s, _ = shelf_with(LIB)
    assert "b2" not in {i["uid"] for i in s.here()}


def test_reading_fills_itself():
    s, _ = shelf_with(LIB)
    assert [i["uid"] for i in s.reading()] == ["b1", "m2", "b4"], "opened and not finished, or set in progress; never planned or only downloaded"
    assert [i["uid"] for i in s.continuing()] == ["b1", "m2", "b4"]


def test_a_series_is_one_cover_ordered_by_volume():
    from curo_desktop.curoread import shelf

    s, _ = shelf_with(LIB)
    units = shelf.units(s.here())
    series = [u for u in units if "series" in u]
    assert len(series) == 1 and [i["uid"] for i in series[0]["items"]] == ["m1", "m2", "m10"], "manga and comics are one kind; 2 before 10"
    assert any(u.get("item", {}).get("uid") == "c1" for u in units), "one alone shows as itself"
    assert shelf.series_progress(series[0]["items"]) == (1 / 3, "1 of 3 finished")
    assert shelf.next_up(series[0]["items"])["uid"] == "m2"
    assert [i["uid"] for i in s.series("SAGA")] == ["m1", "m2", "m10"]
    assert len(shelf.units(s.here(), group=False)) == len(s.here())


def test_collections_follow_their_entries():
    s, _ = shelf_with(LIB)
    assert [i["uid"] for i in s.in_collection("k1")] == ["b3", "b1"], "an entry gone from the server is left out"


def test_figures_show_what_holds_something():
    s, _ = shelf_with(LIB)
    figs = dict((label, n) for n, label in s.figures())
    assert figs["On the server"] == 10 and figs["Reading"] == 3 and figs["Finished"] == 2


def test_order_and_search():
    from curo_desktop.curoread import shelf

    s, _ = shelf_with(LIB)
    assert shelf.order(s.here(), "recent")[0]["uid"] == "b1"
    assert [i["uid"] for i in s.search("solenoid")] == ["b1"]
    assert shelf.matches({"title": "Adela", "authors": ["Garabet Ibrăileanu"]}, "ibraileanu"), "accents don't matter"


def test_best_format():
    from curo_desktop.curoread import shelf

    assert shelf.best_format(item("x", "x", type="manga", files=("pdf", "cbz"))) == "cbz"
    assert shelf.best_format(item("x", "x", files=("pdf", "epub"))) == "epub"
    assert shelf.best_format(item("x", "x", files=())) == ""


def test_offline_reads_the_kept_list():
    from curo_desktop.api import Unreachable

    shelf_with(LIB)
    s, _ = shelf_with(Unreachable("no"))
    assert not s.fresh and len(s.items) == 11


def test_offline_with_nothing_kept_says_so():
    from curo_desktop.api import Unreachable
    from curo_desktop.curodemic.library import Offline

    with pytest.raises(Offline):
        shelf_with(Unreachable("no"))


def test_a_much_shorter_list_is_held_until_accepted():
    big = {"items": [item(f"x{k}", f"Book {k}") for k in range(100)], "collections": []}
    shelf_with(big)
    small = {"items": big["items"][:10], "collections": []}
    s, _ = shelf_with(small)
    assert s.held == 90 and len(s.items) == 100, "the kept list stays"
    s.accept()
    assert s.held == 0 and len(s.items) == 10
    again, _ = shelf_with(small)
    assert again.held == 0 and len(again.items) == 10


def test_a_few_gone_is_normal():
    big = {"items": [item(f"x{k}", f"Book {k}") for k in range(100)], "collections": []}
    shelf_with(big)
    s, _ = shelf_with({"items": big["items"][:97], "collections": []})
    assert s.held == 0 and len(s.items) == 97


# Copies kept offline -----------------------------------------------------------------------------------------------------

def make_cbz(pages):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name in pages:
            z.writestr(name, b"\x89PNG fake")
    return b.getvalue()


class Resp:
    def __init__(self, data):
        self.data, self.headers = io.BytesIO(data), {"Content-Length": str(len(data))}

    def read(self, n=-1):
        return self.data.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def connected(monkeypatch):
    from curo_desktop import config

    cfg = config.load()
    cfg.server = "https://curo.example"
    config.save(cfg)
    monkeypatch.setattr("curo_desktop.tokens.load", lambda: "tok")


def test_download_keeps_the_file_and_remove_takes_it(monkeypatch):
    from curo_desktop.curoread import files

    connected(monkeypatch)
    data = make_cbz(["p10.jpg", "p2.jpg", "p1.jpg", "__MACOSX/p1.jpg", ".hidden.jpg", "notes.txt"])
    seen = {}

    def opener(req, timeout=0):
        seen["url"], seen["auth"] = req.full_url, req.get_header("Authorization")
        return Resp(data)

    got = []
    path = files.download(item("m1", "Saga 1", type="manga", files=("pdf", "cbz")), got.append, opener=opener)
    assert seen["url"] == "https://curo.example/api/v1/media/items/m1/file?format=cbz" and seen["auth"] == "Bearer tok"
    assert files.kept("m1") == path and got[-1] == 1.0
    assert not list(files.folder().glob(".*.part")), "no part file left"
    assert files.pages(path) == ["p1.jpg", "p2.jpg", "p10.jpg"]
    assert files.page(path, "p2.jpg") == b"\x89PNG fake"
    files.remove("m1")
    assert files.kept("m1") is None and not path.exists()


def test_a_download_that_would_fill_the_disk_is_refused(monkeypatch):
    import shutil

    from curo_desktop.curoread import files

    connected(monkeypatch)
    monkeypatch.setattr(shutil, "disk_usage", lambda _p: shutil._ntuple_diskusage(10, 10, files.SPARE + 5))
    with pytest.raises(files.NoRoom):
        files.download(item("b1", "Big"), opener=lambda req, timeout=0: Resp(b"x" * 10))
    assert files.kept("b1") is None


def test_a_picked_folder_holds_the_copies(tmp_path):
    from curo_desktop import config
    from curo_desktop.curoread import files

    cfg = config.load()
    cfg.curoread_folder = str(tmp_path / "Offline")
    config.save(cfg)
    assert files.folder() == tmp_path / "Offline" and files.folder().is_dir()


def test_every_part_can_be_switched_off():
    from curo_desktop import config
    from curo_desktop.curoread import shelf

    assert all(shelf.on(p) for p in shelf.PARTS)
    cfg = config.load()
    cfg.curoread["offline"] = False
    config.save(cfg)
    assert not shelf.on("offline") and shelf.on("reading")


def test_a_book_in_the_books_volume_is_read_from_here(tmp_path, monkeypatch):
    """István, 2026-12-27: stream, with the local volume as the fallback; Library too."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop import config
    from curo_desktop.curoread import files
    from curo_desktop.files import folders

    books = tmp_path / "Books"
    (books / "Author" / "Title (1)").mkdir(parents=True)
    (books / "Author" / "Title (1)" / "Title.epub").write_bytes(b"epub")
    folders._save_state({"paths": {"calibre": str(books)}})
    cfg = config.load()
    cfg.folders = {"calibre": "keep"}
    config.save(cfg)
    item = {"uid": "u1", "type": "book", "files": [{"format": "epub", "path": "Author/Title (1)/Title.epub", "size": 4}]}
    assert files.on_disk(item) == books / "Author" / "Title (1)" / "Title.epub"
    assert files.on_disk({**item, "files": [{"format": "epub", "path": "../../etc/passwd"}]}) is None
    assert files.on_disk({**item, "files": [{"format": "epub"}]}) is None  # an older server: fetched as before
    cfg.folders = {}
    config.save(cfg)
    assert files.on_disk(item) is None


def test_the_offline_folder_goes_back_to_curos_own_with_its_copies(tmp_path, monkeypatch):
    """István, 2026-12-27: a custom folder set once never reset."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop import config
    from curo_desktop.curoread import files

    mine = tmp_path / "Mine"
    files.move_to(str(mine))
    (files.folder() / "Book (u1).epub").write_bytes(b"e")
    files._save_index({"u1": {"name": "Book (u1).epub", "format": "epub", "title": "Book", "size": 1}})
    assert files.kept("u1") == mine / "Book (u1).epub"
    assert files.move_to("") == 1
    assert config.load().curoread_folder == "" and files.kept("u1") is not None and files.kept("u1").parent != mine
