"""Curo 6's four desktop apps (Secretary, Notes, Library, Music): their commands, the names before Curo 6 that still open
them, their launchers and icons, and what Curonote leaves behind (its folder, its waiting quick notes) reaching Notes."""

import configparser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APPS = {"Secretary": "secretary", "Notes": "notes", "Library": "library", "Music": "music"}


@pytest.fixture()
def opened(monkeypatch):
    from curo_desktop import cli

    seen = []
    monkeypatch.setattr(cli, "_gui", lambda name, module, args=None: seen.append((name, module, args)))
    return seen


@pytest.mark.parametrize("argv, expected", [
    (["secretary"], ("Secretary", "window", None)),
    (["notes"], ("Notes", "curodemic", [])),
    (["notes", "quick"], ("Notes", "curodemic", ["quick"])),
    (["notes", "text", "a.tex"], ("Notes", "curodemic", ["text", "a.tex"])),
    (["library", "abc"], ("Library", "curoread", ["abc"])),
    (["music"], ("Music", "sound", None)),
    # the names before Curo 6, for launchers, shortcuts and scripts made then
    (["window"], ("Secretary", "window", None)),
    (["sound"], ("Music", "sound", None)),
    (["curodemic", "quick"], ("Notes", "curodemic", ["quick"])),
    (["curonote", "quick"], ("Notes", "curodemic", ["quick"])),
    (["curonote"], ("Notes", "curodemic", [])),
    (["curoread"], ("Library", "curoread", [])),
])
def test_each_command_opens_its_app(opened, argv, expected):
    from curo_desktop import cli

    cli.main(argv)
    assert opened == [expected]


def test_music_with_a_word_stays_in_the_terminal(opened, monkeypatch, capsys):
    from curo_desktop import cli

    class Lib:
        def tracks(self, _q):
            return []

        def counts(self):
            return {"tracks": 0, "here": 0, "on_server": 0}

    monkeypatch.setattr(cli, "_library", lambda: Lib())
    cli.main(["music", "list"])
    assert opened == [] and "0 tracks" in capsys.readouterr().out


def test_every_launcher_names_its_app_its_command_and_an_icon_that_ships():
    found = {}
    for f in sorted((ROOT / "data").glob("*.desktop")):
        entry = configparser.ConfigParser(interpolation=None)
        entry.read(f)
        e = entry["Desktop Entry"]
        found[e["Name"]] = e
        assert f.stem == e["Icon"]
        assert (ROOT / f"packaging/icons/hicolor/scalable/apps/{e['Icon']}.svg").is_file()
        assert (ROOT / f"packaging/icons/hicolor/symbolic/apps/{e['Icon']}-symbolic.svg").is_file()
    assert set(found) == set(APPS)
    for name, command in APPS.items():
        assert found[name]["Exec"].split()[:2] == ["curo", command]


def test_the_app_ids_match_their_launchers():
    from curo_desktop import dbus
    from curo_desktop.gui import curodemic, curoread, sound, window

    assert {window.APP_ID, curodemic.APP_ID, curoread.APP_ID, sound.APP_ID} == {f"org.curo.{n}" for n in APPS}
    assert (dbus.APP_ID, dbus.SOUND_ID) == ("org.curo.Secretary", "org.curo.Music")


def test_notes_works_in_curonotes_folder_when_nothing_else_is_set(tmp_path):
    from curo_desktop import config
    from curo_desktop.gui import curodemic as C

    picked = tmp_path / "My notes"
    picked.mkdir()
    cfg = config.load()
    cfg.curonote_folder = str(picked)
    config.save(cfg)
    assert C.notes_root() == picked
    cfg.curodemic_folder = str(tmp_path / "Other")
    config.save(cfg)
    assert C.notes_root() == tmp_path / "Other"


def test_quick_notes_written_in_curonote_come_into_notes(tmp_path, monkeypatch):
    gi = pytest.importorskip("gi")
    gi.require_version("Adw", "1")
    from gi.repository import Adw

    from curo_desktop import config, paths
    from curo_desktop.gui import curodemic as C

    root = tmp_path / "Notes"
    root.mkdir()
    cfg = config.load()
    cfg.curodemic_folder = str(root)
    config.save(cfg)
    waiting = paths.data_dir() / "curonote-waiting"
    waiting.mkdir(parents=True)
    (waiting / "20261220-101010.md").write_text("Written offline\nin Curonote\n", encoding="utf-8")
    Adw.init()
    app = Adw.Application(application_id="org.curo.TestFourApps")
    app.register(None)
    w = C.Win(app)
    try:
        w.bring_waiting_quick_notes()
        assert (root / "Quick Notes" / "Written offline.md").read_text(encoding="utf-8").endswith("in Curonote\n")
        assert not list(waiting.glob("*.md"))
    finally:
        w.destroy()
