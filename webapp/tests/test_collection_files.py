"""MG-7 (István 2026-12-29): the Library's cards and the lists are real Markdown files, shown inside α."""

import pytest
from fastapi.testclient import TestClient

from src import db, files_tree, main
from src.plugins.curotrack import plack_collections


@pytest.fixture
def client(monkeypatch, tmp_path):
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files"), "CC_MODULES": "notebook,library"}.items():
        monkeypatch.setenv(name, value)
    with TestClient(main.create_app()) as c:
        c.root, c.db = tmp_path / "files", tmp_path / "c.sqlite"
        yield c


def _add(conn, uid, kind, title, family, status="", year=""):
    db.upsert_citation(conn, {"uid": uid, "type": kind, "title": title, "year": year, "status": status,
                              "authors": [{"family": family, "given": "A."}], "created_at": "2026-01-01", "updated_at": "2026-01-01"})


def test_a_card_is_markdown_with_its_details_in_front_matter(client):
    with db.connect(client.db) as conn:
        _add(conn, "a1", "article-journal", "On Violence: an essay", "Arendt", "finished", "1970")
        files_tree.sync(conn)
        path = conn.execute("SELECT path FROM file_tree WHERE uid = 'a1'").fetchone()[0]
    assert path.startswith("Collections/Articles/") and path.endswith(".md")
    text = (client.root / path).read_text()
    assert text.startswith("---\ntitle: \"On Violence: an essay\"\n") and "\nyear: 1970\n" in text and "\nstatus: finished\n" in text
    assert "\nopen: /library/a1\n" in text and not list(client.root.rglob("*.centry"))


def test_lists_are_written_hand_picked_in_their_order_and_smart_ones_worked_out(client):
    with db.connect(client.db) as conn:
        _add(conn, "b1", "book", "Ion", "Rebreanu", "current")
        _add(conn, "f1", "film", "Stalker", "Tarkovsky", "planned")
        mine = plack_collections.save(conn, {"name": "Winter", "description": "For the cold months."})
        plack_collections.add(conn, mine["uid"], ["f1", "b1"])
        plack_collections.save(conn, {"name": "Now", "rules": {"status": "current"}})
        files_tree.sync(conn)
    winter = (client.root / "Collections" / "Lists" / "Winter.md").read_text()
    assert winter.index("1. Stalker") < winter.index("2. Ion (A. Rebreanu, book, current)") and "For the cold months." in winter
    now = (client.root / "Collections" / "Lists" / "Now.md").read_text()
    assert "fills itself: true" in now and "1. Ion" in now and "Stalker" not in now
    assert not (client.root / "Collections" / "Library" / "Book").exists()  # books have no card (MG-6), only their line in a list


def test_a_list_follows_its_collection(client):
    with db.connect(client.db) as conn:
        _add(conn, "b1", "book", "Ion", "Rebreanu")
        mine = plack_collections.save(conn, {"name": "Shelf"})
        files_tree.sync(conn)
        assert "entries: 0" in (client.root / "Collections" / "Lists" / "Shelf.md").read_text()
        plack_collections.add(conn, mine["uid"], ["b1"])
        assert files_tree.sync_if_changed(conn) is not None  # a change to a collection is seen by the background pass
        assert "1. Ion" in (client.root / "Collections" / "Lists" / "Shelf.md").read_text()
        plack_collections.delete(conn, mine["uid"])
        files_tree.sync(conn)
    assert not (client.root / "Collections" / "Lists" / "Shelf.md").exists()


def test_articles_library_and_lists_show_inside_alpha_once_they_hold_something(client):
    page = client.get("/explorer", params={"folder": "files:Collections/Notes"}).text
    assert 'data-title="Lists"' not in page
    with db.connect(client.db) as conn:
        plack_collections.save(conn, {"name": "Shelf"})
        _add(conn, "a1", "article-journal", "Paper", "Pop")
        files_tree.sync(conn)
    page = client.get("/explorer", params={"folder": "files:Collections/Notes"}).text
    assert 'data-title="Lists"' in page and 'data-title="Articles"' in page


@pytest.mark.parametrize("value, written", [("Plain title", "Plain title"), ("Yes", '"Yes"'), ("A: B", '"A: B"'), ("#1 hit", '"#1 hit"'),
                                            ("say \"hi\"", 'say "hi"'), ('"quoted"', '"\\"quoted\\""'), ("- dash", '"- dash"')])
def test_front_matter_values_read_back_as_written(value, written):
    assert files_tree._yaml(value) == written
