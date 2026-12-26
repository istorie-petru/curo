"""Reminder notifications: a task's Done marks it done and Snooze brings it back later; an event's Snooze reminds again,
at its start at the latest; nothing is shown twice."""

from datetime import datetime, timedelta

from curo_desktop import config, notify
from curo_desktop.cache import Cache
from curo_desktop.secretary import reminders


def _capture(monkeypatch):
    shown = []
    monkeypatch.setattr(notify, "send", lambda title, body="", actions=None, on_action=None, **k:
                        shown.append({"title": title, "actions": actions or {}, "act": on_action}) or True)
    return shown


def test_task_done_and_snooze(monkeypatch):
    shown = _capture(monkeypatch)
    c = Cache()
    c.put("tasks", {"uid": "t1", "title": "Pay rent", "status": "active", "due_at": "2026-12-25T10:00:00"})
    c.put("tasks", {"uid": "t2", "title": "Call mum", "status": "active", "due_at": "2026-12-25T10:00:00"})
    cfg = config.load()
    cfg.snooze_minutes = 30
    now = datetime(2026, 12, 25, 10, 1)
    assert reminders.fire(c, now, cfg=cfg) == 2
    assert reminders.fire(c, now, cfg=cfg) == 0, "once"
    by = {n["title"]: n for n in shown}
    rent, mum = by["Pay rent"], by["Call mum"]
    assert list(rent["actions"].values()) == ["Done", "In 30 min", "Tomorrow"]
    rent["act"]("done")
    assert c.get("tasks", "t1")["status"] == "done" and c.outbox()[-1]["body"] == {"status": "done"}
    mum["act"]("hour")
    back = reminders.due(c, datetime.now() + timedelta(minutes=31), cfg)
    assert [r["uid"] for r in back] == ["t2"], "the snoozed task comes back, the done one doesn't"


def test_event_snooze_reminds_again_by_the_start(monkeypatch):
    shown = _capture(monkeypatch)
    c = Cache()
    start = datetime.now().replace(microsecond=0) + timedelta(minutes=20)
    c.put("events", {"uid": "e1", "title": "Dentist", "start_at": start.isoformat(), "end_at": (start + timedelta(hours=1)).isoformat(),
                     "reminders": [20]})
    cfg = config.load()
    cfg.snooze_minutes = 60
    assert reminders.fire(c, datetime.now(), cfg=cfg) == 1
    first = shown[0]
    assert list(first["actions"].values()) == ["At the Start"], "an hour's snooze would pass the start"
    first["act"]("again")
    again = reminders.due(c, start + timedelta(seconds=5), cfg)
    assert len(again) == 1 and again[0]["title"] == "Dentist now"
    cfg.snooze_minutes = 15
    shown.clear()
    reminders.fire(c, start + timedelta(seconds=5), cfg=cfg)
    assert shown[0]["actions"] == {}, "at the start there is nothing left to snooze"
