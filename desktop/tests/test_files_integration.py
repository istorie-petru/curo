"""GNOME Files: the sidebar lines Curo owns, and the folder states the bus gives the Nautilus extension."""

from pathlib import Path


def test_sidebar_only_touches_its_own_lines(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    from curo_desktop.files import bookmarks

    f = tmp_path / "cfg" / "gtk-3.0" / "bookmarks"
    f.parent.mkdir(parents=True)
    f.write_text("file:///home/me/Projects Projects\nfile:///home/me/Curo/Notes My notes\n")
    thesis, notes = Path("/home/me/Curo/Thesis"), Path("/home/me/Curo/Notes")
    ours = bookmarks.sync({"vol-a": (thesis, "Thesis"), "notes": (notes, "Notes")}, [])
    assert ours == ["file:///home/me/Curo/Thesis"]  # the hand-made Notes line stays the user's
    assert f.read_text().splitlines() == ["file:///home/me/Projects Projects", "file:///home/me/Curo/Notes My notes",
                                          "file:///home/me/Curo/Thesis Thesis"]
    ours = bookmarks.sync({"vol-a": (thesis, "Doctorate")}, ours)  # renamed
    assert f.read_text().splitlines()[-1] == "file:///home/me/Curo/Thesis Doctorate"
    assert bookmarks.sync({}, ours) == []  # stopped: only our line goes
    assert f.read_text().splitlines() == ["file:///home/me/Projects Projects", "file:///home/me/Curo/Notes My notes"]


def test_folder_states_for_files(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop import dbus
    from curo_desktop.files import folders

    folders._save_state({"server_device": "S", "folders": {"music": "m1", "vol-a": "a1", "notes": "n1"},
                         "volumes": {"vol-a": {"name": "Thesis", "path": str(tmp_path / "T")}}, "paused": ["vol-a"]})

    class St:
        def running(self): return True
        def connected(self, _d): return True
        def folders(self): return [{"id": "m1"}, {"id": "a1", "paused": True}, {"id": "n1"}]
        def folder_status(self, fid): return {"m1": {"globalBytes": 10, "needBytes": 0}, "a1": {}, "n1": {"globalBytes": 10, "needBytes": 5}}[fid]
        def ignores(self, _fid): return ["/Bach", folders.MARKER_LINE, "// comment"]

    by = {f["kind"]: f for f in dbus.folders_now(St())}
    assert by["music"]["state"] == "synced" and by["music"]["mirror"] and by["music"]["server_only"] == ["Bach"]
    assert by["vol-a"]["state"] == "paused" and by["vol-a"]["volume"] and by["vol-a"]["label"] == "Thesis"
    assert by["notes"]["state"] == "syncing" and by["notes"]["server_only"] == []
