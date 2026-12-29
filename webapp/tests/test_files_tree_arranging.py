"""The tree is the folders on disk: no Applications folder, Contacts and Finance out of it, the Bin in System/Bin, and the user
arranging Books, Pictures, Music and Videos in folders of their own while the tree follows the books and pictures they move."""

import io

import pytest
from cd_tags import tag
from fastapi.testclient import TestClient

from src import db, files_tree, main

ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files")}.items():
        monkeypatch.setenv(name, value)
    with TestClient(main.create_app()) as c:
        c.root = tmp_path / "files"
        c.db = tmp_path / "c.sqlite"
        with db.connect(c.db) as conn:
            files_tree.sync(conn)
        yield c


def _sync(client):
    with db.connect(client.db) as conn:
        return files_tree.sync(conn)


def test_contacts_and_finance_files_sync_wrote_go_and_the_users_stay(client):
    contacts = client.root / "Collections" / "Contacts"
    contacts.mkdir(parents=True, exist_ok=True)
    (contacts / "Ada.vcf").write_text("BEGIN:VCARD")
    (contacts / "mine.vcf").write_text("kept")
    with db.connect(client.db) as conn:
        conn.execute("INSERT INTO file_tree (path, source, uid, digest) VALUES ('Collections/Contacts/Ada.vcf', 'contact', 'p1', 'x')")
        db.upsert_contact(conn, {"uid": "p1", "full_name": "Ada", "created_at": "2026-01-01", "updated_at": "2026-01-01"})
        conn.commit()
    _sync(client)
    assert not (contacts / "Ada.vcf").exists() and (contacts / "mine.vcf").read_text() == "kept"
    assert not (client.root / "Collections" / "Finance").exists()


def test_the_root_has_no_applications_and_old_links_go_to_the_root(client):
    page = client.get("/explorer?folder=files").text
    assert "files%3AApplications" not in page and not (client.root / "Applications").exists()
    moved = client.get("/explorer", params={"folder": "files:Applications"}, follow_redirects=False)
    assert moved.status_code == 303 and moved.headers["location"] == "/explorer?folder=files"
    for href in ("/notebook", "/contacts"):  # the applications open from the sidebar (István 2026-12-24)
        assert f'href="{href}"' in tag(page, "nav", id="mobile-nav-drawer").inner


def test_the_spaces_folder_marks_no_folder_of_the_tree_as_current(client):
    page = client.get("/explorer", params={"folder": "spaces"}).text
    tree = page.split("sidebar-explorer-tree", 1)[1].split("</nav>")[0]
    assert "xt-row active" not in tree


def test_the_bin_is_a_real_folder_in_system(client):
    (client.root / "Collections" / "Notes" / "old.txt").write_text("x")
    client.post("/explorer/delete", json={"items": [{"type": "file", "uid": "Collections/Notes/old.txt"}]}, headers=ORIGIN)
    assert any((client.root / "System" / "Bin").rglob("old.txt"))
    system = client.get("/explorer", params={"folder": "files:System"}).text
    assert 'data-title="Bin"' in system and system.count('data-title="Bin"') == 1


def test_books_are_not_in_the_explorer(client):
    """MG-6 (2026-12-29): a book is found in Curoread and Curotrack only; the Explorer writes no card and has no Books folder."""
    with db.connect(client.db) as conn:
        db.upsert_citation(conn, {"uid": "c1", "type": "book", "title": "Dune", "authors": [{"family": "Herbert", "given": "Frank"}],
                                  "created_at": "2026-01-01", "updated_at": "2026-01-01"})
        files_tree.sync(conn)
        assert conn.execute("SELECT COUNT(*) FROM file_tree WHERE uid = 'c1'").fetchone()[0] == 0
    assert not (client.root / "Collections" / "Books").exists()
    (client.root / "Collections" / "Notes" / "notes.txt").write_text("x")
    got = client.post("/explorer/files/move", json={"paths": ["Collections/Notes/notes.txt"], "to": "Collections/Books"}, headers=ORIGIN)
    assert got.status_code in (400, 404) and (client.root / "Collections" / "Notes" / "notes.txt").exists()


def test_a_picture_uploaded_into_a_folder_of_pictures_is_kept_there(client):
    from PIL import Image

    png = io.BytesIO()
    Image.new("RGB", (40, 30), "blue").save(png, format="PNG")
    (client.root / "Collections" / "Notes" / "Pictures" / "Trips").mkdir(parents=True)  # Pictures is a folder in α (2026-12-29)
    got = client.post("/explorer/files/upload", data={"path": "Collections/Notes/Pictures/Trips"}, files={"files": ("sea.png", png.getvalue(), "image/png")},
                      headers={**ORIGIN, "X-Requested-With": "fetch"})
    assert got.status_code == 200, got.text
    _sync(client)
    assert any(p.name.startswith("sea") for p in (client.root / "Collections" / "Notes" / "Pictures" / "Trips").iterdir())
