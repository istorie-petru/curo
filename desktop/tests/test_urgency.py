"""The urgency block (DESIGN.md rule 31): changes far beyond the usual stop sync and ask once; each answer does what it says."""

import pytest

from curo_desktop import config, notify, urgency
from curo_desktop.cache import Cache
from curo_desktop.secretary import sync


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    rang = []
    monkeypatch.setattr(notify, "send", lambda title, body="", **k: rang.append(title) or True)
    return rang


class Server:
    def __init__(self, tasks):
        self.tasks = {t["uid"]: dict(t) for t in tasks}
        self.calls = []

    def list_tasks(self, **_):
        return {"items": [dict(t) for t in self.tasks.values()]}

    def list_events(self, **_):
        return {"items": []}

    def list_contacts(self, **_):
        return {"items": []}

    def list_habits(self, **_):
        return {"items": []}

    def create_task(self, body):
        uid = f"n{len(self.tasks)}"
        self.tasks[uid] = {**body, "uid": uid}
        self.calls.append("create")
        return dict(self.tasks[uid])

    def change_task(self, uid, body):
        self.calls.append("change")
        return {**self.tasks[uid], **body}

    def delete_task(self, uid):
        self.calls.append("delete")
        self.tasks.pop(uid, None)

    t = property(lambda self: self)

    def request(self, *a, **k):
        return {"items": []}


def _tasks(n):
    return [{"uid": f"t{i}", "title": f"Task {i}", "status": "active"} for i in range(n)]


@pytest.fixture
def calls(monkeypatch):
    monkeypatch.setattr(sync, "_calls", lambda api, kind: (api.create_task, api.change_task, api.delete_task))


def test_a_mass_delete_here_is_held_and_restore_brings_the_servers_copy_back(calls, quiet):
    cfg = config.load()
    server = Server(_tasks(80))
    c = Cache()
    sync.sync(server, c, cfg)
    for i in range(60):
        c.delete("tasks", f"t{i}")
    with pytest.raises(sync.Held):
        sync.sync(server, c, cfg)
    assert server.calls == [] and len(server.tasks) == 80, "nothing went out"
    assert quiet == ["Curodesk stopped syncing"]
    with pytest.raises(sync.Held):
        sync.sync(server, c, cfg)  # still stopped, and it rang only once
    assert quiet == ["Curodesk stopped syncing"]
    said = urgency.resolve("restore", cache=c)
    assert "60 waiting changes dropped" in said and not urgency.active()
    sync.sync(server, c, cfg)
    assert len(c.items("tasks")) == 80 and server.calls == []


def test_keep_sends_them(calls):
    cfg = config.load()
    server = Server(_tasks(80))
    c = Cache()
    sync.sync(server, c, cfg)
    for i in range(60):
        c.delete("tasks", f"t{i}")
    with pytest.raises(sync.Held):
        sync.sync(server, c, cfg)
    urgency.resolve("keep", cache=c)
    sync.sync(server, c, cfg)
    assert len(server.tasks) == 20


def test_a_server_that_lost_most_tasks_never_empties_this_computer(calls):
    cfg = config.load()
    server = Server(_tasks(100))
    c = Cache()
    sync.sync(server, c, cfg)
    server.tasks = {k: v for k, v in list(server.tasks.items())[:10]}  # wiped, or another account
    with pytest.raises(sync.Held):
        sync.sync(server, c, cfg)
    assert len(c.items("tasks")) == 100, "the pull was not applied"
    said = urgency.resolve("restore", cache=c)
    assert "90 tasks will be sent back" in said
    sync.sync(server, c, cfg)
    assert len(server.tasks) == 100 and len(c.items("tasks")) == 100


def test_an_ordinary_day_never_stops(calls):
    cfg = config.load()
    server = Server(_tasks(30))
    c = Cache()
    sync.sync(server, c, cfg)
    for i in range(10):
        c.change("tasks", f"t{i}", {"status": "done"})
    c.delete("tasks", "t20")
    sync.sync(server, c, cfg)
    assert not urgency.active()


def test_files_across_folders_add_up():
    cfg = config.load()
    assert urgency.count_files(200, 5000, cfg, now=0, folder="notes") is None
    assert urgency.count_files(150, 3000, cfg, now=100, folder="alpha") is None
    reason = urgency.count_files(200, 4000, cfg, now=300, folder="photos")
    assert reason and "550 files" in reason, "each folder alone is fine; together they are not"
    assert urgency.count_files(0, 4000, cfg, now=2000) is None, "ten minutes later the count starts again"
    assert urgency.count_files(80, 1200, cfg, now=2100, folder="small") is not None, "5% of a folder of 1200"


def test_disconnect_answer(monkeypatch):
    from curo_desktop import connect

    urgency.block("records", "60 tasks are about to be deleted at once")
    monkeypatch.setattr(connect, "disconnect", lambda: "Disconnected")
    assert urgency.resolve("disconnect") == "Disconnected" and not urgency.active()


@pytest.mark.skipif(not __import__("os").environ.get("CURO_HIDDEN"), reason="the window runs on the hidden display")
def test_the_window_shows_the_stop_and_its_four_answers():
    import gi

    gi.require_version("Adw", "1")
    from gi.repository import Adw

    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.UrgencyTest")
    app.register(None)
    win = W.Window(app)
    assert not win.banner.get_revealed()
    urgency.block("files", "900 files were removed or rewritten across your folders within ten minutes")
    win.refresh()
    assert win.banner.get_revealed() and win.banner.get_title().startswith("Sync stopped: 900 files")
    assert win.banner.get_button_label() == "Choose"
    seen = []
    orig = Adw.AlertDialog.present
    Adw.AlertDialog.present = lambda d, parent: seen.append([d.get_response_label(r) for r in ("later", "disconnect", "keep", "restore")])
    try:
        win.banner_clicked()
    finally:
        Adw.AlertDialog.present = orig
    assert seen == [["Later", "Disconnect", "Keep the Changes", "Restore"]]
    win.destroy()
