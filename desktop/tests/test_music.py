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
    assert {r["title"] for r in lib.tracks()} == {"Rhapsody", "Only on the server"}  # the server copy stays listed
