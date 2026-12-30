from curo_desktop.music.library import Library


def test_scan_reads_names_and_merges_server_tracks(tmp_path):
    music = tmp_path / "Music" / "Enescu"
    music.mkdir(parents=True)
    (music / "George Enescu - Rhapsody.mp3").write_bytes(b"not really audio")
    lib = Library(tmp_path / "m.sqlite")
    assert lib.scan([tmp_path / "Music"])["added"] == 1
    got = lib.merge_server([{"id": 7, "path": "Enescu/George Enescu - Rhapsody.mp3", "title": "Rhapsody", "artist": "George Enescu"},
                            {"id": 8, "path": "Other/x.flac", "title": "Only on the server"}], tmp_path / "Music")
    assert got == {"here_and_server": 1, "server_only": 1}
    rows = {r["title"]: r for r in lib.tracks()}
    assert rows["Rhapsody"]["server_id"] == 7 and rows["Rhapsody"]["path"]
    assert rows["Only on the server"]["path"] == ""
    (music / "George Enescu - Rhapsody.mp3").unlink()
    assert lib.scan([tmp_path / "Music"])["removed"] == 1
    lib.merge_server([{"id": 7, "path": "Enescu/George Enescu - Rhapsody.mp3", "title": "Rhapsody", "artist": "George Enescu"},
                      {"id": 8, "path": "Other/x.flac", "title": "Only on the server"}], tmp_path / "Music")
    assert sorted(r["title"] for r in lib.tracks()) == ["Only on the server", "Rhapsody"]  # the server copy streams, once


def test_a_moved_music_folder_lists_every_song_once(tmp_path):
    """2026-12-30: the folder moved from ~/curomu to ~/Music and every song showed twice, the old rows greyed with no path."""
    old, new = tmp_path / "curomu" / "A", tmp_path / "Music" / "A"
    old.mkdir(parents=True)
    (old / "A - Song.mp3").write_bytes(b"x")
    lib = Library(tmp_path / "m.sqlite")
    lib.scan([tmp_path / "curomu"])
    server = [{"id": 1, "path": "A/A - Song.mp3", "title": "Song", "artist": "A"}]
    lib.merge_server(server, tmp_path / "curomu")
    new.mkdir(parents=True)
    (old / "A - Song.mp3").rename(new / "A - Song.mp3")
    lib.scan([tmp_path / "Music"])
    lib.merge_server(server, tmp_path / "Music")
    rows = lib.tracks()
    assert len(rows) == 1 and rows[0]["path"] == str(new / "A - Song.mp3") and rows[0]["server_id"] == 1


def test_rows_left_by_an_older_version_are_cleaned_once(tmp_path):
    lib = Library(tmp_path / "m.sqlite")
    with lib.conn:
        lib.conn.execute("INSERT INTO tracks (key, path, title) VALUES ('file:/old/a.mp3', '', 'Ghost')")
        lib.conn.execute("PRAGMA user_version = 2")
    lib.conn.close()
    assert Library(tmp_path / "m.sqlite").tracks() == []
