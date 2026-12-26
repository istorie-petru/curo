"""Synced folders have no fixed place (István, 2026-12-25): each asks where it goes when it is set up, and can move later.
Folders set up before that keep living in ~/Curo."""
import argparse

import pytest


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.files import folders

    folders._save_state({"computer_id": "c1", "server_device": "SERVER", "my_device": "ME", "folders": {}})
    return tmp_path


def test_a_new_server_folder_has_no_place_until_one_is_picked(home):
    from curo_desktop.files import folders

    assert not folders.has_place("notes")
    folders.set_place("notes", home / "Documents" / "My notes")
    assert folders.has_place("notes") and folders.local_path("notes") == home / "Documents" / "My notes"


def test_an_older_folder_keeps_living_where_it_was(home):
    from curo_desktop.files import folders

    folders._save_state({**folders.state(), "folders": {"music": "music"}})
    assert folders.has_place("music"), "a folder that syncs already has its place"
    assert folders.local_path("music").parent.name == "Curo"


def test_the_picker_opens_at_a_folder_that_exists(home):
    from curo_desktop.files import folders

    for kind in ("music", "photos", "notes", "vol-x"):
        assert folders.suggestion(kind).is_dir()


def test_free_room_is_measured_where_the_folders_are(home):
    from curo_desktop.files import folders

    place = home / "elsewhere" / "Notes"
    place.mkdir(parents=True)
    folders._save_state({**folders.state(), "folders": {"notes": "notes"}, "paths": {"notes": str(place)}})
    assert folders.sync_disk() == place


def test_the_terminal_asks_where_a_new_folder_goes(home, monkeypatch):
    from curo_desktop import cli, config
    from curo_desktop.files import folders

    monkeypatch.setattr(folders, "apply", lambda *a, **k: [])
    monkeypatch.setattr(cli, "_need_pair", lambda cfg: None)
    a = argparse.Namespace(action="keep", kind="notes", sub="", path="")
    with pytest.raises(SystemExit) as said:
        cli.cmd_folders(a)
    assert "--path" in str(said.value) and config.load().folders.get("notes") != "keep"
    a.path = str(home / "Notes here")
    cli.cmd_folders(a)
    assert config.load().folders["notes"] == "keep" and folders.local_path("notes") == home / "Notes here"
