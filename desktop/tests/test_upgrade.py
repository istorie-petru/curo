"""Old installs upgrade cleanly: homes written by older Curo versions (tests/upgrade/<version>/, made by
scripts/make_upgrade_fixture.py from that version's own code) open with today's code. Settings keep their values, edits that
were waiting still go to the server in order, Sound's library and queue still read, the folder state still holds."""

import sqlite3
import shutil
from pathlib import Path

import pytest

from curo_desktop import config, paths
from curo_desktop.cache import Cache
from curo_desktop.secretary import sync

FIXTURES = sorted(p for p in (Path(__file__).parent / "upgrade").iterdir() if p.is_dir())


def _restore(fixture: Path, home: Path) -> None:
    for f in fixture.rglob("*"):
        if not f.is_file():
            continue
        target = home / f.relative_to(fixture)
        target.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix == ".sql":
            con = sqlite3.connect(target.with_suffix(".sqlite"))
            con.executescript(f.read_text())
            con.close()
        else:
            shutil.copy(f, target)


class Server:
    def __init__(self):
        self.calls = []

    def create_task(self, body):
        self.calls.append(("create", body))
        return {**body, "uid": "t9", "updated_at": "2026-12-25T10:00:00+00:00"}

    def change_task(self, uid, body):
        self.calls.append(("change", uid, body))
        return {**body, "uid": uid, "updated_at": "2026-12-25T10:00:01+00:00"}

    def delete_task(self, uid):
        self.calls.append(("delete", uid))


@pytest.mark.parametrize("fixture", FIXTURES, ids=[p.name for p in FIXTURES])
def test_an_old_home_opens_with_todays_code(fixture, home, monkeypatch):
    _restore(fixture, home)
    import json

    old = json.loads((home / "config" / "config.json").read_text())
    cfg = config.load()
    assert cfg.server == "https://curo.example" and cfg.sync_minutes == 7
    assert all(getattr(cfg, k) == v for k, v in old.items() if hasattr(cfg, k) and k != "features"), "every old value kept"
    assert all(v is True or v is False for v in cfg.features.values())
    cache = Cache()
    assert {t["uid"] for t in cache.items("tasks")} >= {"t1"}
    waiting = cache.outbox()
    assert [e["op"] for e in waiting] == ["change", "create", "change"]
    monkeypatch.setattr(sync, "_calls", lambda api, kind: (api.create_task, api.change_task, api.delete_task))
    server = Server()
    assert sync.push(server, cache) == {"sent": 3, "dropped": 0}
    assert server.calls[0] == ("change", "t1", {"level": "in_progress"})
    assert server.calls[2] == ("change", "t9", {"title": "Call the bank today"}), "a later edit follows its new uid"
    if (home / "data" / "sound.sqlite").exists():
        from curo_desktop.music.library import Library

        lib = Library(paths.data_dir() / "sound.sqlite")
        assert [t["title"] for t in lib.tracks()] == ["Song A"]
    if (home / "data" / "sound-outbox.json").exists():
        from curo_desktop.music import sync as sound

        assert sound.pending() == 1
    from curo_desktop.files import folders

    assert folders.state()["computer_id"] == "pc-1"
    if (home / "data" / "dnd.json").exists():  # moved to the state folder (XDG) on 2026-12-25
        from curo_desktop.secretary import dnd

        assert dnd._load() == {"ours": True}
        assert (home / "state" / "dnd.json").exists() and not (home / "data" / "dnd.json").exists()
    config.save(cfg)  # and today's code writes it back in its own form
    assert config.load().sync_minutes == 7
