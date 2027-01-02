"""The Music module: the folder index, its rescans, and the stream that serves only files inside the music folder."""

import time

import pytest
from cd_tags import tag
from fastapi.testclient import TestClient

from src import db, main
from src.plugins.curosound import music


def _reader(calls):
    def read(path):
        calls.append(path.name)
        return {"title": path.stem.title(), "artist": "Band", "album": "Record", "tracknumber": "2/10", "duration": 61.5}
    return read


def _folder(tmp_path):
    root = tmp_path / "Music" / "Band" / "Record"
    root.mkdir(parents=True)
    (root / "one.flac").write_bytes(b"x" * 1000)
    (root / "two.mp3").write_bytes(b"y" * 10)
    (root / "notes.txt").write_text("not music")
    (root / "cover.jpg").write_bytes(b"\xff\xd8jpeg")
    return tmp_path / "Music"


def test_a_scan_indexes_music_and_a_rescan_reads_only_what_changed(tmp_path):
    root, calls = _folder(tmp_path), []
    with db.connect(tmp_path / "t.db") as conn:
        assert music.scan(conn, root, _reader(calls)) == {"added": 2, "changed": 0, "moved": 0, "removed": 0, "unreadable": 0}
        row = conn.execute("SELECT * FROM music_tracks WHERE title = 'One'").fetchone()
        assert (row["tracknumber"], row["album"], row["has_cover"]) == (2, "Record", 1)
        calls.clear()
        assert music.scan(conn, root, _reader(calls))["added"] == 0 and calls == []
        (root / "Band" / "Record" / "two.mp3").unlink()
        assert music.scan(conn, root, _reader(calls))["removed"] == 1
        assert music.counts(conn)["tracks"] == 1


def test_a_song_renamed_outside_curodav_keeps_its_number_and_what_listening_knows(tmp_path):
    root = _folder(tmp_path)
    with db.connect(tmp_path / "t.db") as conn:
        music.scan(conn, root, _reader([]))
        before = conn.execute("SELECT id FROM music_tracks WHERE path LIKE '%one.flac'").fetchone()[0]
        conn.execute("INSERT INTO music_favourites (path, at) VALUES ('Band/Record/one.flac', 'x')")
        conn.execute("INSERT INTO music_plays (uid, path, at, day) VALUES ('p1', 'Band/Record/one.flac', 'x', '2026-12-01')")
        conn.execute("INSERT INTO music_playlist_tracks (playlist_uid, position, path) VALUES ('l1', 0, 'Band/Record/one.flac')")
        conn.commit()
        (root / "Other").mkdir()
        (root / "Band" / "Record" / "one.flac").rename(root / "Other" / "01 - One.flac")  # as Syncthing or a file manager would
        found = music.scan(conn, root, _reader([]))
        assert (found["moved"], found["added"], found["removed"]) == (1, 0, 0)
        assert conn.execute("SELECT id FROM music_tracks WHERE path LIKE '%01 - One.flac'").fetchone()[0] == before
        for table in ("music_favourites", "music_plays", "music_playlist_tracks"):
            assert conn.execute(f"SELECT path FROM {table}").fetchone()[0] == "Other/01 - One.flac"
        assert music.current(conn, "Band/Record/one.flac") == "Other/01 - One.flac"
        (root / "Other" / "01 - One.flac").rename(root / "Other" / "One.flac")
        music.scan(conn, root, _reader([]))
        assert music.moves(conn) == {"Band/Record/one.flac": "Other/One.flac", "Other/01 - One.flac": "Other/One.flac"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setenv("CC_MODULES", "library,pineart")
    monkeypatch.setenv("CC_MUSIC_DIR", str(_folder(tmp_path)))
    monkeypatch.setattr(music, "reader", lambda: _reader([]))
    with TestClient(main.create_app()) as c:
        yield c


def _scan(client):
    """Asks for a scan, which runs in the background, and waits for it to end: reading the songs before then is a race (R3)."""
    import os
    import time
    from pathlib import Path

    from src.plugins.curosound import scan_job

    client.post("/settings/music/scan")  # Music's own scan since MG-10: it says "running" before the answer comes back
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        with db.connect(Path(os.environ["CC_DB_PATH"])) as conn:
            if scan_job.state(conn).get("state") != "running":
                return
        time.sleep(0.05)
    raise AssertionError("the music scan did not end within 20 seconds")


def test_the_scan_button_fills_the_index_and_tracks_stream_with_seeking(client, tmp_path):
    assert client.post("/settings/music/scan", follow_redirects=False).status_code == 303
    for _ in range(200):  # the scan runs as a background job; a busy CI runner can take several seconds
        if "2 songs, 1 albums" in client.get("/settings/web-apps/sound").text:
            break
        time.sleep(0.1)
    assert "2 songs, 1 albums" in client.get("/settings/web-apps/sound").text
    with db.connect(tmp_path / "c.sqlite") as conn:
        one = conn.execute("SELECT id FROM music_tracks WHERE title = 'One'").fetchone()[0]
        conn.execute("UPDATE music_tracks SET path = '/etc/hostname' WHERE title = 'Two'")
        conn.commit()
        two = conn.execute("SELECT id FROM music_tracks WHERE title = 'Two'").fetchone()[0]
    part = client.get(f"/music/track/{one}/stream", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
    assert client.get(f"/music/track/{one}/cover").content == b"\xff\xd8jpeg"
    tag = client.get(f"/music/track/{one}/cover").headers["etag"]
    again = client.get(f"/music/track/{one}/cover", headers={"If-None-Match": tag})
    assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == tag
    assert client.get(f"/music/track/{two}/stream").status_code == 404  # outside the music folder


def test_the_pages_are_gone_while_the_module_is_off(client, monkeypatch):
    monkeypatch.setenv("CC_MODULES", "notebook")
    assert client.get("/settings/music").status_code == 404


def test_the_explorer_shows_artists_albums_and_an_albums_tracks_in_order(client):
    _scan(client)
    assert "Music" in client.get("/explorer").text
    artists = client.get("/explorer?folder=music:artists").text
    assert "music%3Aartist%3ABand" in artists
    album = client.get("/explorer?folder=music:artist:Band").text
    assert "Record" in album and "/cover" in album
    tracks = client.get("/explorer?folder=" + "music:album:Band|Record").text
    assert tracks.index(">One<") < tracks.index(">Two<")
    assert 'data-type="track"' in tracks and "1:01" in tracks


def test_the_stream_type_comes_from_the_content_not_the_extension(tmp_path):
    for head, kind in ((b"\x00\x00\x00\x20ftypM4A ", "audio/mp4"), (b"ID3\x04", "audio/mpeg"), (b"fLaC\x00", "audio/flac"), (b"OggS\x00", "audio/ogg")):
        path = tmp_path / "x.flac"
        path.write_bytes(head + b"\x00" * 20)
        assert music.media_type(path) == kind


def test_an_edit_in_the_info_pane_writes_the_tag(client, monkeypatch, tmp_path):
    _scan(client)
    with db.connect(tmp_path / "c.sqlite") as conn:
        one = conn.execute("SELECT id FROM music_tracks WHERE title = 'One'").fetchone()[0]
    written = []
    monkeypatch.setattr(music, "write_tags", lambda conn, track_id, changes: written.append((track_id, changes)))
    pane = client.get(f"/explorer/info?type=track&uid={one}").text
    assert tag(pane, "cd-row", field="album")
    assert client.post(f"/explorer/track/{one}/update-field", json={"field": "album", "value": "New name"}).json() == {"ok": True}
    assert written == [(one, {"album": "New name"})]


def test_write_tags_changes_the_file_and_the_index(tmp_path, monkeypatch):
    pytest.importorskip("mutagen")
    from mutagen.id3 import ID3, TIT2

    root = tmp_path / "Music"
    root.mkdir()
    song = root / "song.flac"  # an MP3 with the wrong extension, as some downloads are
    frame = b"\xff\xfb\x90\x64" + b"\x00" * 413
    song.write_bytes(frame * 40)
    tags = ID3()
    tags.add(TIT2(encoding=3, text=["Old"]))
    tags.save(song)
    monkeypatch.setenv("CC_MUSIC_DIR", str(root))
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "t.db"))
    with db.connect(tmp_path / "t.db") as conn:
        music.scan(conn, root, music.reader())
        track_id = conn.execute("SELECT id FROM music_tracks").fetchone()[0]
        assert music.write_tags(conn, track_id, {"title": "New", "tracknumber": "3", "path": "/etc"})["title"] == "New"
        assert music.reader()(song)["title"] == "New"
        with pytest.raises(ValueError):
            music.write_tags(conn, track_id, {"tracknumber": "three"})


def test_musicbrainz_candidates_and_applying_one(client, monkeypatch, tmp_path):
    from src.plugins.curosound import brainz as music_brainz

    _scan(client)
    monkeypatch.setattr(music_brainz, "search", lambda artist, album, n: [{"id": "r1", "title": "Record", "artist": "Band", "date": "2001", "country": "RO", "tracks": 2, "score": 100}])
    page = client.get("/explorer/?folder=music:album:Band|Record".replace("/?", "?")).text
    assert "Find on MusicBrainz" in page
    modal = client.get("/music/album/match", params={"folder": "music:album:Band|Record"}).text
    assert 'value="r1"' in modal and "writes its titles, numbers, date and cover over the details in these files" in modal
    applied = []
    monkeypatch.setattr(music_brainz, "release", lambda rid: {"id": rid, "title": "Record (Deluxe)", "artist": "Band", "tracks": [{}, {}]})
    monkeypatch.setattr(music_brainz, "cover", lambda rid: None)
    monkeypatch.setattr(music_brainz, "apply", lambda conn, ids, rel, art: applied.append(ids))
    done = client.post("/music/album/apply", data={"folder": "music:album:Band|Record", "release": "r1"}, follow_redirects=False)
    assert done.status_code == 303 and "Deluxe" in done.headers["location"] and len(applied[0]) == 2


def test_playlists_are_folders_with_their_tracks_in_order(client, tmp_path):
    from src.plugins.curosound import listening as music_listening

    _scan(client)
    with db.connect(tmp_path / "c.sqlite") as conn:
        paths = {r["title"]: r["path"] for r in conn.execute("SELECT title, path FROM music_tracks")}
        uid = music_listening.save_playlist(conn, {"name": "Road trip", "tracks": [paths["Two"], paths["One"]]})
    folders = client.get("/explorer?folder=music:playlists").text
    assert "Road trip" in folders and f"music%3Aplaylist%3A{uid}" in folders
    tracks = client.get(f"/explorer?folder=music:playlist:{uid}").text
    assert "Road trip" in tracks and tracks.index(">Two<") < tracks.index(">One<")
    assert client.get(f"/music/playlist/{uid}/picture").status_code == 404  # none set yet


def test_a_scan_of_another_database_running_in_the_same_process_does_not_swallow_this_one(client, monkeypatch):
    """A scan that was still running for another database (an earlier app in the same process) made the scan button wait for
    it and then scan that other database again, so this library stayed empty (seen on CI)."""
    from src.plugins.curosound import scan_job

    monkeypatch.setitem(scan_job._jobs, "/elsewhere/curo.sqlite", {"running": True, "again": False})
    assert client.post("/settings/music/scan", follow_redirects=False).status_code == 303
    for _ in range(200):
        if "2 songs, 1 albums" in client.get("/settings/web-apps/sound").text:
            break
        time.sleep(0.1)
    assert "2 songs, 1 albums" in client.get("/settings/web-apps/sound").text
