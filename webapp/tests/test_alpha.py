"""α, the user's own volume (István 2026-12-17): any file goes anywhere in it, and a book, song or photo
put in it goes to its app with Add to Plack, Sound or Photos."""


import pytest
from fastapi.testclient import TestClient

from src.plugins.curosound import music
from src import db, explorer_files, files_tree, main, volumes


@pytest.fixture
def client(monkeypatch, tmp_path):
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files")}.items():
        monkeypatch.setenv(name, value)
    with TestClient(main.create_app()) as c:
        c.root = tmp_path / "files"
        c.alpha = c.root / "Collections" / "Notes"
        c.db = tmp_path / "c.sqlite"
        yield c


def test_old_home_paths_find_their_files_in_alpha(client):
    with db.connect(client.db) as conn:
        files_tree.sync(conn)
        (client.alpha / "Documents" / "x.txt").write_text("x")
        assert explorer_files.resolve(conn, "Home/Documents/x.txt") == client.alpha / "Documents" / "x.txt"
        assert explorer_files.alias("Home") == volumes.ROOT


def test_any_file_but_songs_and_films_goes_anywhere_in_alpha_and_the_apps_folders_are_not_listed(client):
    with db.connect(client.db) as conn:
        files_tree.sync(conn)
    for name in ("setup.exe", "paper.pdf", "song.lrc"):
        r = client.post("/explorer/files/upload", data={"path": "Collections/Notes/Documents"}, files={"files": (name, b"x")}, headers={"X-Requested-With": "fetch"})
        assert r.status_code == 200, r.text
    for name, app in (("song.mp3", "Sound (Music, Import)"), ("film.MP4", "Curotrack (Films, Import)"), ("live.flac", "Sound")):  # D33
        r = client.post("/explorer/files/upload", data={"path": "Collections/Notes/Documents"}, files={"files": (name, b"x")}, headers={"X-Requested-With": "fetch"})
        assert r.status_code == 400 and app in r.json()["error"] and not (client.alpha / "Documents" / name).exists()
    names = [n["name"] for n in client.get("/explorer/tree.json", params={"path": "Collections/Notes"}).json()["nodes"]]
    assert "Music" not in names and "Books" not in names


def test_a_song_in_alpha_goes_to_sound_and_a_note_cannot(client):
    with db.connect(client.db) as conn:
        files_tree.sync(conn)
    (client.alpha / "song.mp3").write_bytes(b"ID3")
    page = client.get("/explorer", params={"folder": "files:Collections/Notes"}).text
    assert 'data-send="Curosound"' in page  # its menu then offers "Add to Curosound" (static/explorer.js)
    done = client.post("/explorer/files/send", json={"path": "Collections/Notes/song.mp3", "app": "Curosound"})
    assert done.status_code == 200 and done.json()["message"] == "Added to Curosound"
    assert (music.place() / "song.mp3").is_file() and not (client.alpha / "song.mp3").exists()  # into Curosound's own folder (MG-6)
    refused = client.post("/explorer/files/send", json={"path": "Collections/Notes/Documents", "app": "Curosound"})
    assert refused.status_code == 400
    (client.alpha / "cat.png").write_bytes(b"x")
    assert client.post("/explorer/files/send", json={"path": "Collections/Notes/cat.png", "app": "Curosound"}).status_code == 400


def test_a_note_made_in_a_folder_of_alpha_starts_there(client):
    (client.alpha / "Teaching").mkdir(parents=True)
    form = client.get("/notebook/new", params={"folder": "Collections/Notes/Teaching"}).text
    assert 'name="folder" value="Collections/Notes/Teaching"' in form
    made = client.post("/notebook", data={"title": "Mesopotamia", "folder": "Collections/Notes/Teaching"}, headers={"X-Requested-With": "fetch"})
    assert made.status_code == 201
    assert (client.alpha / "Teaching" / "Mesopotamia.md").is_file()


def test_a_notes_space_follows_its_tags(client):
    from src.plugins.curonotes import props as notebook_props
    from src import tags

    with db.connect(client.db) as conn:
        tags.add_tag(conn, "History", space="Teaching")
        tags.add_tag(conn, "Thesis", space="University")
        db.upsert_notebook_document(conn, {"uid": "n1", "title": "Sumer", "blocks": [], "document_type": "full", "note_type": "",
                                           "created_at": "2026-12-17T10:00:00", "updated_at": "2026-12-17T10:00:00"})
        conn.commit()
        notebook_props.set_field(conn, "n1", "tags", ["History"])
        assert tags.item_space(conn, "notebook", "n1") == "Teaching"
        assert notebook_props.context(conn, "n1")["space_given"]
        with pytest.raises(ValueError, match="different spaces"):
            notebook_props.set_field(conn, "n1", "tags", ["History", "Thesis"])
        with pytest.raises(ValueError, match="tags give it its space"):
            notebook_props.set_field(conn, "n1", "space", "University")
        notebook_props.set_field(conn, "n1", "tags", ["Thesis"])
        assert tags.item_space(conn, "notebook", "n1") == "University"


def test_the_explorer_opens_in_alpha_and_slash_goes_up_to_the_volumes(client):
    """István 2026-12-27: the explorer opens in α's root, not among the volumes."""
    client.alpha.mkdir(parents=True, exist_ok=True)
    (client.alpha / "opened-here.txt").write_text("x")
    with db.connect(client.db) as conn:
        assert explorer_files.home_folder(conn) == "files:Collections/Notes"
    assert "opened-here.txt" in client.get("/explorer", headers={"Accept": "text/html"}).text
    assert "opened-here.txt" not in client.get("/explorer", params={"folder": "root", "view": "list"}).text


def test_songs_already_in_alpha_stay_and_move_about_but_no_new_one_comes_in(client):
    """D33: α and the volumes hold plain files. A song there from before is listed and may move inside α or go to Sound; a copy of
    it, a song moved in from a volume, or a note renamed to .mp3 is refused."""
    (client.alpha / "Old").mkdir()
    (client.alpha / "Old" / "song.mp3").write_bytes(b"ID3")
    (client.alpha / "Old" / "notes.txt").write_text("x")
    (client.alpha / "Elsewhere").mkdir()
    with db.connect(client.db) as conn:
        files_tree.sync(conn)
    assert (client.alpha / "Old" / "song.mp3").is_file()  # nothing removes it
    moved = client.post("/explorer/files/move", json={"paths": ["Collections/Notes/Old/song.mp3"], "to": "Collections/Notes/Elsewhere"})
    assert moved.status_code == 200, moved.text
    copied = client.post("/explorer/files/copy", json={"paths": ["Collections/Notes/Elsewhere/song.mp3"], "to": "Collections/Notes/Old"})
    assert copied.status_code == 400 and "Songs and films" in copied.json()["error"]
    client.post("/explorer/files/rename", data={"path": "Collections/Notes/Old/notes.txt", "name": "notes.mp3"})
    assert (client.alpha / "Old" / "notes.txt").exists() and not (client.alpha / "Old" / "notes.mp3").exists()
    with db.connect(client.db) as conn:
        assert explorer_files._wrong_kind(client.alpha / "Elsewhere" / "song.mp3", "Volumes/films/song.mp3", "Collections/Notes/Old", keep=True)
        assert not explorer_files._wrong_kind(client.alpha / "Old" / "notes.txt", "Volumes/x/notes.txt", "Collections/Notes/Old", keep=True)
