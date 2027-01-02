"""Audit section 2 (docs/AUDIT.md): offline edits and edits made on the web and here at once, against a fake server."""

from curo_desktop.api import Unreachable
from curo_desktop.cache import Cache
from curo_desktop.secretary import sync


class Server:
    """Keeps tasks like the real one: a change sets only the fields sent."""

    def __init__(self):
        self.tasks = {"t": {"uid": "t", "title": "Essay", "status": "active"}}
        self.down = False
        self.n = 0
        self.t = self

    def _up(self):
        if self.down:
            raise Unreachable("down")

    def request(self, method, path, query=None, **k):
        return {"items": []}

    def list_tasks(self, **q):
        self._up()
        return {"items": [dict(v) for v in self.tasks.values()]}

    def list_events(self, **q):
        return {"items": []}

    def list_contacts(self):
        return {"items": []}

    def list_habits(self):
        return {"items": []}

    def create_task(self, body):
        self._up()
        self.n += 1
        item = {"uid": f"s{self.n}", "status": "active", **body}
        self.tasks[item["uid"]] = item
        return dict(item)

    def change_task(self, uid, body):
        self._up()
        self.tasks[uid].update(body)
        return dict(self.tasks[uid])

    def delete_task(self, uid):
        self._up()
        self.tasks.pop(uid, None)

    create_event = change_event = delete_event = create_contact = change_contact = delete_contact = None


def test_edits_made_offline_wait_in_order_and_go_when_back():
    srv, c = Server(), Cache()
    sync.sync(srv, c)
    srv.down = True
    made = c.create("tasks", {"title": "Call the dean"})
    c.change("tasks", made["uid"], {"status": "done"})
    c.change("tasks", "t", {"status": "in_progress"})
    try:
        sync.sync(srv, c)
    except Unreachable:
        pass
    assert len(c.outbox()) == 3 and c.get("tasks", "t")["status"] == "in_progress", "kept here while away"
    srv.down = False
    sync.sync(srv, c)
    assert not c.outbox()
    dean = next(v for v in srv.tasks.values() if v["title"] == "Call the dean")
    assert dean["status"] == "done" and srv.tasks["t"]["status"] == "in_progress"
    assert c.get("tasks", dean["uid"])["status"] == "done" and not [i for i in c.items("tasks") if i["uid"].startswith("local-")]


def test_the_web_and_this_computer_editing_one_task():
    srv, c = Server(), Cache()
    sync.sync(srv, c)
    srv.tasks["t"]["title"] = "Essay, final"  # on the web
    c.change("tasks", "t", {"status": "done"})  # here, before the next sync
    sync.sync(srv, c)
    assert srv.tasks["t"] == {"uid": "t", "title": "Essay, final", "status": "done"}, "field by field: both edits kept"
    assert c.get("tasks", "t")["title"] == "Essay, final"
    srv.tasks["t"]["title"] = "Web title"
    c.change("tasks", "t", {"title": "Desktop title"})
    sync.sync(srv, c)
    assert srv.tasks["t"]["title"] == "Desktop title" == c.get("tasks", "t")["title"], "the same field: the later send wins"


def test_a_task_deleted_on_the_web_and_changed_here_is_dropped_calmly():
    from curo_desktop.api import ApiError

    srv, c = Server(), Cache()
    sync.sync(srv, c)
    del srv.tasks["t"]
    c.change("tasks", "t", {"status": "done"})

    def gone(uid, body):
        raise ApiError(404, "not_found", "Not Found")

    srv.change_task = gone
    out = sync.sync(srv, c)
    assert out["pushed"]["dropped"] == 1 and not c.outbox() and c.get("tasks", "t") is None


def test_a_change_the_server_refuses_again_and_again_is_told_once(monkeypatch):
    """2026-12-27: seven exam tasks were refused every round, each with a notice; the same refusal is told once now."""
    from curo_desktop import activity
    from curo_desktop.api import ApiError

    told = []
    monkeypatch.setattr(activity, "log", lambda text, level="info": told.append(text))
    srv, c = Server(), Cache()
    sync.sync(srv, c)

    def refuse(uid, body):
        raise ApiError(409, "conflict", "Change the deadline of an exam on the course sheet")

    srv.change_task = refuse
    for _ in range(3):
        c.change("tasks", "t", {"due_at": "2027-01-22"})
        assert sync.sync(srv, c)["pushed"]["dropped"] == 1 and not c.outbox()
    assert sum("refused" in t for t in told) == 1
    c.change("tasks", "t", {"due_at": "2027-01-23"})  # another change refused: told again
    sync.sync(srv, c)
    assert sum("refused" in t for t in told) == 2


def test_a_part_switched_off_on_the_server_keeps_what_this_computer_holds():
    """Curo 7 (PL-3): a part that is off answers 404 plugin_off. Its edits wait in the outbox instead of being dropped, its list is
    not pulled (what is here stays), and the rest syncs as before; on again, the waiting edit goes."""
    from curo_desktop.api import ApiError

    srv, c = Server(), Cache()
    sync.sync(srv, c)
    c.change("tasks", "t", {"status": "done"})
    real_change, real_list = srv.change_task, srv.list_tasks

    def off(*a, **k):
        raise ApiError(404, "plugin_off", "Tasks is off on this server.")

    srv.change_task, srv.list_tasks = off, off
    out = sync.sync(srv, c)
    assert out["pushed"] == {"sent": 0, "dropped": 0, "held": 1} and len(c.outbox()) == 1
    assert c.get("tasks", "t") is not None
    srv.change_task, srv.list_tasks = real_change, real_list
    assert sync.sync(srv, c)["pushed"]["sent"] == 1 and not c.outbox() and srv.tasks["t"]["status"] == "done"
