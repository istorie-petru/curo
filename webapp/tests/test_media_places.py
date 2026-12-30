"""MG-6: music, books and films move once into their players' own folders, checked, and refuse what is not a plain rename."""

import os
from pathlib import Path

from src import media_places, syncthing_service


def _db(tmp_path: Path) -> Path:
    db = tmp_path / "curo.sqlite"
    db.write_bytes(b"")
    return db


def _fill(folder: Path, names: dict[str, bytes]) -> None:
    for rel, data in names.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)


def _quiet(monkeypatch, calls=None):
    monkeypatch.setattr(syncthing_service, "pause_paths", lambda db, paths: (calls.append(("pause", list(paths))) if calls is not None else None) or [])
    monkeypatch.setattr(syncthing_service, "repoint_paths", lambda db, moved, paused: calls.append(("repoint", dict(moved))) if calls is not None else None)
    monkeypatch.setattr(media_places, "_tell", lambda db, refused: None)


def test_places_are_the_players_own_folders(tmp_path):
    db = _db(tmp_path)
    assert media_places.place(db, "music") == tmp_path / "plugins" / "curosound" / "files"
    assert media_places.place(db, "books") == tmp_path / "plugins" / "curoread" / "files"
    assert media_places.place(db, "films") == tmp_path / "plugins" / "curofinn" / "files"
    assert media_places.music_side(db, "cache") == tmp_path / "plugins" / "curosound" / "cache"


def test_check_changes_nothing(tmp_path):
    db = _db(tmp_path)
    _fill(tmp_path / "libraries" / "Music", {"A/song.mp3": b"x" * 10})
    steps = media_places.plan(db)
    music = next(s for s in steps if s.old.name == "Music")
    assert (music.action, music.files, music.size) == ("move", 1, 10)
    assert (tmp_path / "libraries" / "Music" / "A" / "song.mp3").exists()
    assert not media_places.place(db, "music").exists()
    assert media_places.main(["check", str(db)]) == 0


def test_move_renames_every_folder_and_keeps_every_file(tmp_path, monkeypatch):
    db, calls = _db(tmp_path), []
    _quiet(monkeypatch, calls)
    _fill(tmp_path / "libraries" / "Music", {"A/x.flac": b"song", "B/y.mp3": b"other"})
    _fill(tmp_path / "libraries" / "MusicCache", {"covers/1.jpg": b"c"})
    _fill(tmp_path / "files" / "Collections" / "Books", {"Le Guin/Lathe/Lathe.pdf": b"pdf", "Le Guin/Lathe/Lathe.centry": b"card"})
    _fill(tmp_path / "files" / "Collections" / "Videos", {"Film (2001)/Film (2001).mkv": b"mkv"})
    steps = media_places.move_waiting(db)
    assert [s.action for s in steps] == ["move", "move", "nothing", "nothing", "move", "move"]
    assert (media_places.place(db, "music") / "A" / "x.flac").read_bytes() == b"song"
    assert (media_places.music_side(db, "cache") / "covers" / "1.jpg").exists()
    assert (media_places.place(db, "books") / "Le Guin" / "Lathe" / "Lathe.pdf").read_bytes() == b"pdf"
    assert not (media_places.place(db, "books") / "Le Guin" / "Lathe" / "Lathe.centry").exists()  # the Explorer's card goes
    assert (media_places.place(db, "films") / "Film (2001)" / "Film (2001).mkv").exists()
    assert not (tmp_path / "libraries" / "Music").exists() and not (tmp_path / "files" / "Collections" / "Books").exists()
    assert calls[0][0] == "pause" and calls[-1][0] == "repoint" and len(calls[-1][1]) == 4
    assert all(s.action == "nothing" for s in media_places.move_waiting(db))  # once: the second start finds nothing


def test_new_place_with_files_is_refused_and_old_stays(tmp_path, monkeypatch):
    db = _db(tmp_path)
    told = []
    _quiet(monkeypatch)
    monkeypatch.setattr(media_places, "_tell", lambda db, refused: told.extend(refused))
    _fill(tmp_path / "libraries" / "Music", {"a.mp3": b"1"})
    _fill(media_places.place(db, "music"), {"b.mp3": b"2"})
    steps = media_places.move_waiting(db)
    music = steps[0]
    assert music.action == "refused" and "already holds files" in music.why
    assert (tmp_path / "libraries" / "Music" / "a.mp3").exists() and told == [music]
    assert media_places.main(["check", str(db)]) == 1


def test_empty_new_place_with_only_the_sync_marker_is_taken(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _quiet(monkeypatch)
    _fill(tmp_path / "files" / "Collections" / "Videos", {"f.mp4": b"v"})
    (media_places.place(db, "films") / ".stfolder").mkdir(parents=True)
    media_places.move_waiting(db)
    assert (media_places.place(db, "films") / "f.mp4").exists()


def test_another_disk_is_refused(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _quiet(monkeypatch)
    _fill(tmp_path / "libraries" / "Music", {"a.mp3": b"1"})
    monkeypatch.setattr(media_places, "_same_disk", lambda old, new: False)
    step = media_places.move_waiting(db)[0]
    assert step.action == "refused" and "another disk" in step.why
    assert (tmp_path / "libraries" / "Music" / "a.mp3").exists()


def test_a_changed_file_puts_the_folder_back(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _quiet(monkeypatch)
    _fill(tmp_path / "libraries" / "Music", {"a.mp3": b"1"})
    real = media_places._hash
    seen = []

    def hash_once_wrong(path):
        seen.append(path)
        return real(path) if len(seen) == 1 else "different"

    monkeypatch.setattr(media_places, "_hash", hash_once_wrong)
    step = media_places.move_waiting(db)[0]
    assert step.action == "refused" and "left where it was" in step.why
    assert (tmp_path / "libraries" / "Music" / "a.mp3").exists() and not media_places.place(db, "music").exists()


def test_a_local_link_moves_as_a_link(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _quiet(monkeypatch)
    mine = tmp_path / "elsewhere"
    _fill(mine, {"a.mp3": b"1"})
    (tmp_path / "libraries").mkdir()
    os.symlink(mine, tmp_path / "libraries" / "Music")
    media_places.move_waiting(db)
    new = media_places.place(db, "music")
    assert new.is_symlink() and new.resolve() == mine.resolve() and (mine / "a.mp3").exists()


def test_syncthing_folders_follow_the_move(tmp_path, monkeypatch):
    from src import db as dbm

    path = tmp_path / "curo.sqlite"
    with dbm.connect(path) as conn:
        _follow(conn, path, tmp_path, monkeypatch)


def _follow(conn, path, tmp_path, monkeypatch):
    new = media_places.place(path, "music")
    new.mkdir(parents=True)
    old = tmp_path / "libraries" / "Music"
    calls = []

    def call(_conn, method, url, body=None):
        calls.append((method, url, body))
        return [{"id": "music", "path": str(old)}, {"id": "notes", "path": str(tmp_path / "files" / "Collections" / "Notes")}] if method == "GET" else None

    monkeypatch.setattr(syncthing_service, "_call", call)
    syncthing_service._media_folders(conn)
    patches = [c for c in calls if c[0] == "PATCH"]
    assert len(patches) == 1 and patches[0][2] == {"path": str(new)} and (new / ".stfolder").is_dir()


def test_pictures_and_photos_become_folders_in_alpha_and_videos_go_to_curofinn(tmp_path, monkeypatch):
    db = _db(tmp_path)
    _quiet(monkeypatch)
    files = tmp_path / "files" / "Collections"
    _fill(files / "Pictures", {"Trips/sea.png": b"png", "cat.jpg": b"cat"})
    _fill(files / "Photos", {"2026/IMG_1.heic": b"heic", "2026/VID_1.mp4": b"video", "cat.jpg": b"other cat"})
    (files / "Photos" / ".stfolder").mkdir()
    _fill(files / "Notes" / "Pictures", {"cat.jpg": b"mine already"})
    media_places.move_waiting(db)
    alpha = files / "Notes"
    assert (alpha / "Pictures" / "Trips" / "sea.png").read_bytes() == b"png"
    assert (alpha / "Pictures" / "cat.jpg").read_bytes() == b"mine already" and (alpha / "Pictures" / "cat (2).jpg").read_bytes() == b"cat"
    assert (alpha / "Photos" / "2026" / "IMG_1.heic").exists() and not (alpha / "Photos" / "2026" / "VID_1.mp4").exists()
    assert (media_places.place(db, "films") / "Phone videos" / "Photos" / "2026" / "VID_1.mp4").read_bytes() == b"video"
    assert not (files / "Pictures").exists() and not (files / "Photos").exists()
    assert media_places.fold_into_alpha(db) == {"files": 0, "videos": 0, "left": 0}  # once


def test_songs_stored_by_full_path_follow_the_moved_music(tmp_path, monkeypatch):
    """Curosound keeps songs, plays, favourites and lyrics by full path: after the move they point at the new folder, and a
    song a scan already found again at the new path gives way to the old row, which keeps its id."""
    from src import db as dbm

    db = tmp_path / "curo.sqlite"
    _quiet(monkeypatch)
    old = tmp_path / "libraries" / "Music"
    _fill(old, {"Band/one.flac": b"1", "Band/two.flac": b"2"})
    new = media_places.place(db, "music")
    with dbm.connect(db) as conn:
        for n, name in ((1, "one"), (2, "two")):
            conn.execute("INSERT INTO music_tracks (id, path, title, added_at) VALUES (?, ?, ?, '2026')", (n, f"{old}/Band/{name}.flac", name))
        conn.execute("INSERT INTO music_plays (uid, path, at, day) VALUES ('p1', ?, '2026', '2026-01-01')", (f"{old}/Band/one.flac",))
        conn.execute("INSERT INTO music_favourites (path, at) VALUES (?, '2026')", (f"{old}/Band/one.flac",))
        conn.execute("INSERT INTO music_lyrics (path, plain, at) VALUES (?, 'la la', '2026')", (f"{old}/Band/one.flac",))
        conn.execute("INSERT INTO music_tracks (id, path, title, added_at) VALUES (9, ?, 'two again', '2026')", (f"{new}/Band/two.flac",))
        conn.commit()
    media_places.move_waiting(db)
    with dbm.connect(db) as conn:
        tracks = dict(conn.execute("SELECT id, path FROM music_tracks").fetchall())
        assert tracks == {1: f"{new}/Band/one.flac", 2: f"{new}/Band/two.flac"}
        assert conn.execute("SELECT path FROM music_plays").fetchone()[0] == f"{new}/Band/one.flac"
        assert conn.execute("SELECT path FROM music_favourites").fetchone()[0] == f"{new}/Band/one.flac"
        assert conn.execute("SELECT plain FROM music_lyrics WHERE path = ?", (f"{new}/Band/one.flac",)).fetchone()[0] == "la la"
    assert media_places.repoint_rows(db) == 0  # once: nothing is left at the old place


def test_rows_left_behind_by_an_earlier_move_are_repointed_at_the_next_start(tmp_path, monkeypatch):
    from src import db as dbm

    db = tmp_path / "curo.sqlite"
    _quiet(monkeypatch)
    new = media_places.place(db, "music")
    _fill(new, {"a.mp3": b"1"})  # moved already, by a start before this fix
    with dbm.connect(db) as conn:
        conn.execute("INSERT INTO music_tracks (path, title, added_at) VALUES (?, 'a', '2026')", (str(tmp_path / "libraries" / "Music" / "a.mp3"),))
        conn.commit()
    media_places.move_waiting(db)
    with dbm.connect(db) as conn:
        assert conn.execute("SELECT path FROM music_tracks").fetchone()[0] == f"{new}/a.mp3"
