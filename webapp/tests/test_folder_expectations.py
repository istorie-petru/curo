"""What a person expects of the folders (ux-audit-folders-2026-12-02.md): songs, books and films are not in the Explorer but in their
players (MG-6), a refusal says why, Home takes nothing itself, and the header's add button is the folder's own."""

import io
import struct
import wave

from fastapi.testclient import TestClient

from src import db, files_tree, main, syncthing_service as st
from src.plugins.curosound import music

H = {"X-Requested-With": "fetch"}


def _client(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setenv("CC_MODULES", "notebook,library,finance,pineart")
    return TestClient(main.create_app())


def _wav():
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(struct.pack("<h", 0) * 8000)
    return b.getvalue()


def _png():
    from PIL import Image

    b = io.BytesIO()
    Image.new("RGB", (4, 4), (200, 30, 30)).save(b, "PNG")
    return b.getvalue()


def _upload(client, where, name, data, mime="application/octet-stream"):
    return client.post("/explorer/files/upload", data={"path": where}, files={"files": (name, data, mime)}, headers=H)


def _tracks(tmp_path):
    with db.connect(tmp_path / "c.sqlite") as conn:
        return conn.execute("SELECT COUNT(*) FROM music_tracks").fetchone()[0]


def test_music_opens_sound_and_songs_are_not_in_the_explorer(monkeypatch, tmp_path):
    """MG-6: songs, books and films are their players' alone; the Explorer has no folder for them."""
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
            root = files_tree.root_for(conn)
        assert 'href="/sound"' in client.get("/").text  # Music opens Sound from the profile menu (István 2026-12-24)
        assert client.get("/explorer", params={"folder": "music"}, follow_redirects=False).headers["location"] == "/sound"
        assert not any((root / "Collections" / name).exists() for name in ("Music", "Books", "Videos"))
        assert _upload(client, "Collections/Music", "01 first.wav", _wav(), "audio/wav").status_code in (400, 404)
        assert not list(music.place().rglob("*.wav")) if music.place().exists() else True


def test_files_dropped_into_filled_folders_are_imported(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
        assert _upload(client, "Collections/Notes", "Idea.md", b"# Idea\n\nwords\n").json()["saved"][0] == "Collections/Notes/Idea.md"  # a note file is the note
        assert _upload(client, "Collections/Pictures", "red.png", _png(), "image/png").status_code in (400, 404)  # a folder in α now (2026-12-29)
        with db.connect(tmp_path / "c.sqlite") as conn:
            assert any(d["title"] == "Idea" for d in db.list_notebook_documents(conn, scope="all"))
            files_tree.sync(conn)
            assert not (files_tree.root_for(conn) / "Collections" / "Pictures").exists()
        assert _upload(client, "Collections/Books", "book.epub", b"x").status_code in (400, 404)  # books are added in Curoread (MG-6)


def test_home_is_the_users_and_collections_is_managed(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
            root = files_tree.root_for(conn)
        assert _upload(client, "Home", "loose.txt", b"x").status_code == 200  # Home takes files itself, and any folder
        assert client.post("/explorer/files/new-folder", data={"path": "Home", "name": "Conferinta"}, follow_redirects=False).status_code == 303
        assert (root / "Collections" / "Notes" / "Conferinta").is_dir() and (root / "Collections" / "Notes" / "loose.txt").is_file()
        assert sorted(p.name for p in (root / "Collections").iterdir()) == sorted(files_tree.COLLECTIONS_MADE)
        for managed in ("Collections", "Collections/Library", "System"):
            r = client.post("/explorer/files/new-folder", data={"path": managed, "name": "Mine"}, follow_redirects=False)
            assert "error" in r.headers["location"]
        gone = client.post("/explorer/delete", json={"items": [{"type": "file", "uid": "Collections/Pictures"}]}).json()
        assert gone["deleted"] == 0 and "standard folders" in gone["reason"]
        assert client.post("/explorer/delete", json={"items": [{"type": "file", "uid": "Collections/Notes"}]}).json()["deleted"] == 0  # α itself stays


def test_refusals_say_why(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
        gone = client.post("/explorer/delete", json={"items": [{"type": "file", "uid": "Collections/Library"}]}).json()
        assert gone["deleted"] == 0 and "Library" in gone["reason"]
        renamed = client.post("/explorer/files/rename", data={"path": "Collections/Notes", "name": "Notite"}, follow_redirects=False)
        assert "always there" in renamed.headers["location"].replace("+", " ")


def test_the_header_add_button_belongs_to_the_folder(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
        root = client.get("/explorer", params={"folder": "files"}).text
        assert 'class="header-add"' not in root and "header-add-menu" not in root  # nothing is universal: the volumes' root takes nothing
        assert 'class="header-add"' in client.get("/explorer").text  # the explorer opens in α (István 2026-12-27), which takes folders and files
        downloads = client.get("/explorer", params={"folder": "files:Collections/Notes/Documents"}).text
        # + opens the folder's own window at once (UP-1): New folder, with its other kinds (Upload among them) as tabs
        assert "header-add-menu" not in downloads and 'href="/explorer/files/new-folder?path=Collections%2FNotes%2FDocuments"' in downloads
        assert "/explorer/files/upload?path=Collections%2FNotes%2FDocuments" in client.get("/explorer/files/new-folder", params={"path": "Collections/Notes/Documents"}).text
        assert client.get("/explorer", params={"folder": "contacts"}, follow_redirects=False).headers["location"] == "/contacts"  # an app of its own


def test_syncthing_shares_only_music_videos_calibre_pineart_and_photos(tmp_path, monkeypatch):
    assert sorted(st.TARGETS) == ["calibre", "music", "notes", "photos", "pineart", "videos"]
    monkeypatch.delenv("CC_FILES_DIR", raising=False)
    assert st.target(tmp_path / "c.sqlite", "videos") == tmp_path / "plugins" / "curofinn" / "files"  # the films are Curofinn's (MG-6)


def test_an_existing_tree_is_rewritten_once_when_the_layout_changes(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path):
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
            root = files_tree.root_for(conn)
            db.set_app_meta(conn, "file_tree_signature", files_tree._signature(conn).replace(files_tree.LAYOUT, "old-layout"))
            (root / "Spaces" / "University").mkdir(parents=True)
            assert files_tree.sync_if_changed(conn) is not None  # the data did not change, the layout did
        assert not (root / "Spaces").exists()
