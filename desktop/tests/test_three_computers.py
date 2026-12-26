"""Three computers edit the same things while apart, then sync in any order. Records: a field only one changed keeps that
change whatever the order; a field two changed is never overwritten by an edit older than the server's last write of it (the
server keeps one time per item, not per field: an exact per-field time would need a server column). Files: the same note changed
on all three keeps the latest under its name and the other two in the Bin."""

import itertools
import os
import time
from datetime import datetime, timedelta, timezone

import pytest

from curo_desktop.api import ApiError
from curo_desktop.cache import Cache
from curo_desktop.files import conflicts
from curo_desktop.secretary import sync


class Server:
    """The task routes as Curo answers them: a change naming an older expected_updated is a 409 with the task now."""

    def __init__(self):
        self.tasks = {}
        self.clock = datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)

    def tick(self):
        self.clock += timedelta(seconds=1)
        return self.clock.isoformat()

    def create_task(self, body):
        uid = f"t{len(self.tasks) + 1}"
        self.tasks[uid] = {**body, "uid": uid, "updated_at": self.tick()}
        return dict(self.tasks[uid])

    def change_task(self, uid, body):
        body = dict(body)
        expected = body.pop("expected_updated", None)
        task = self.tasks[uid]
        if expected and expected != task["updated_at"]:
            raise ApiError(409, "conflict", "The task changed since it was read", dict(task))
        task.update(body, updated_at=self.tick())
        return dict(task)

    def delete_task(self, uid):
        self.tasks.pop(uid, None)


def _computer(tmp_path, name, server, uid):
    c = Cache(tmp_path / f"{name}.sqlite")
    c.put("tasks", dict(server.tasks[uid]))
    return c


def _edit_at(cache, uid, fields, when):
    cache.change("tasks", uid, fields)
    with cache.conn:  # the edit's own time, as if made then
        cache.conn.execute("UPDATE outbox SET created_at = ? WHERE id = (SELECT MAX(id) FROM outbox)", (when.isoformat(),))


@pytest.mark.parametrize("order", list(itertools.permutations("ABC")))
def test_fields_changed_on_one_computer_all_survive_any_order(tmp_path, monkeypatch, order):
    monkeypatch.setattr(sync, "_calls", lambda api, kind: (api.create_task, api.change_task, api.delete_task))
    server = Server()
    uid = server.create_task({"title": "Plan", "level": "todo", "notes": "", "priority": 0})["uid"]
    pcs = {n: _computer(tmp_path, n + "".join(order), server, uid) for n in "ABC"}
    later = server.clock + timedelta(hours=1)
    _edit_at(pcs["A"], uid, {"title": "Plan the trip"}, later)
    _edit_at(pcs["B"], uid, {"level": "in_progress"}, later + timedelta(minutes=1))
    _edit_at(pcs["C"], uid, {"notes": "passports"}, later + timedelta(minutes=2))
    _edit_at(pcs["A"], uid, {"priority": 2}, later + timedelta(minutes=3))
    server.clock = later + timedelta(minutes=10)  # they meet the server again after all the edits
    for n in order:
        sync.push(server, pcs[n])
        assert not pcs[n].outbox()
    got = server.tasks[uid]
    assert (got["title"], got["level"], got["notes"], got["priority"]) == ("Plan the trip", "in_progress", "passports", 2)


@pytest.mark.parametrize("c_first", [True, False])
def test_a_field_two_computers_changed_keeps_the_later_edit(tmp_path, monkeypatch, c_first):
    """B changes the level at 11:01 and C at 11:05; whichever reaches the server first, C's level stays."""
    monkeypatch.setattr(sync, "_calls", lambda api, kind: (api.create_task, api.change_task, api.delete_task))
    server = Server()
    uid = server.create_task({"title": "Plan", "level": "todo"})["uid"]
    b, c = _computer(tmp_path, "B", server, uid), _computer(tmp_path, "C", server, uid)
    at = server.clock + timedelta(hours=1)
    _edit_at(b, uid, {"level": "in_progress"}, at + timedelta(minutes=1))
    _edit_at(c, uid, {"level": "done"}, at + timedelta(minutes=5))
    if c_first:  # C comes home at 11:06, B only the next day
        server.clock = at + timedelta(minutes=6)
        sync.push(server, c)
        server.clock = at + timedelta(days=1)
        sync.push(server, b)
    else:  # B comes home at 11:02, C at 11:30
        server.clock = at + timedelta(minutes=2)
        sync.push(server, b)
        server.clock = at + timedelta(minutes=30)
        sync.push(server, c)
    assert server.tasks[uid]["level"] == "done"


def test_an_old_edit_from_a_computer_away_for_a_week_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(sync, "_calls", lambda api, kind: (api.create_task, api.change_task, api.delete_task))
    server = Server()
    uid = server.create_task({"title": "Plan", "level": "todo"})["uid"]
    away = _computer(tmp_path, "away", server, uid)
    _edit_at(away, uid, {"title": "Old idea", "level": "waiting"}, server.clock + timedelta(minutes=1))
    server.clock += timedelta(days=2)
    server.change_task(uid, {"title": "New idea"})  # the web, two days later
    server.clock += timedelta(days=5)
    sync.push(server, away)
    got = server.tasks[uid]
    assert got["title"] == "New idea" and got["level"] == "waiting", "its level nobody else touched still arrives"


def test_the_same_note_changed_on_three_computers(tmp_path):
    root, bin_root = tmp_path / "Notes", tmp_path / "bin"
    root.mkdir()
    now = time.time()
    for name, text, age in (("plan.md", "from A", 300), ("plan.sync-conflict-20261225-101500-BBBBBB2.md", "from B", 30),
                            ("plan.sync-conflict-20261225-101600-CCCCCC3.md", "from C", 120)):
        (root / name).write_text(text)
        os.utime(root / name, (now - age, now - age))
    conflicts.settle(root, bin_root)
    assert [p.name for p in root.iterdir()] == ["plan.md"] and (root / "plan.md").read_text() == "from B"
    assert sorted(p.read_text() for p in bin_root.rglob("*.md")) == ["from A", "from C"]
