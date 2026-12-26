"""Reminders fired from the desktop's own copy, so they come even when the server is away: an event's reminders (minutes
before it starts) and a task at its due time. Done and Snooze come back through the outbox. Each reminder fires once (kept
in the cache's meta), and nothing older than an hour fires late after the computer wakes up."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Callable

from .. import activity, notify
from ..cache import Cache
from . import today

LATE = timedelta(hours=1)
SNOOZE = timedelta(hours=1)


def _moment(value: str | None) -> datetime | None:
    if not value or len(value) < 16:
        return None
    try:
        return datetime.fromisoformat(value[:19])
    except ValueError:
        return None


def due(cache: Cache, now: datetime | None = None, cfg=None) -> list[dict]:
    """Reminders whose time has come and that haven't fired yet."""
    now = now or datetime.now()
    fired = set(json.loads(cache.meta("reminders_fired", "[]")))
    snoozed = json.loads(cache.meta("reminders_snoozed", "{}"))
    out = []
    for e in cache.items("events") if getattr(cfg, "remind_events", True) else []:
        start = _moment(e.get("start_at"))
        if start is None or e.get("all_day") or e.get("status") == "CANCELLED":
            continue
        for minutes in e.get("reminders") or []:
            at = start - timedelta(minutes=int(minutes))
            key = f"event:{e['uid']}:{e['start_at']}:{minutes}"
            if key not in fired and at <= now < at + LATE:
                label = "now" if not minutes else f"in {minutes} minutes" if minutes < 120 else f"in {minutes // 60} hours"
                out.append({"key": key, "kind": "events", "uid": e["uid"], "title": f"{e['title']} {label}", "start": start, "start_at": e["start_at"],
                            "body": today.when(e) + (" · " + e["location"] if e.get("location") else "")})
        again = _moment(snoozed.get(f"event:{e['uid']}:{e['start_at']}"))  # snoozed from an earlier reminder
        if again is not None:
            key = f"event:{e['uid']}:{e['start_at']}:again:{again.isoformat()}"
            if key not in fired and again <= now < again + LATE:
                label = "now" if again >= start else f"in {max(1, round((start - again).total_seconds() / 60))} minutes"
                out.append({"key": key, "kind": "events", "uid": e["uid"], "title": f"{e['title']} {label}", "start": start, "start_at": e["start_at"],
                            "body": today.when(e) + (" · " + e["location"] if e.get("location") else "")})
    for t in today.open_tasks(cache) if getattr(cfg, "remind_tasks", True) else []:
        at = _moment(snoozed.get(t["uid"])) or _moment(t.get("due_at"))
        if at is None:
            continue
        key = f"task:{t['uid']}:{at.isoformat()}"
        if key not in fired and at <= now < at + LATE:
            out.append({"key": key, "kind": "tasks", "uid": t["uid"], "title": t["title"], "body": "Due " + at.strftime("%H:%M")})
    return out


def mark(cache: Cache, key: str) -> None:
    fired = json.loads(cache.meta("reminders_fired", "[]"))
    fired = (fired + [key])[-2000:]
    cache.set_meta("reminders_fired", json.dumps(fired))


def snooze(cache: Cache, uid: str, until: datetime) -> None:
    snoozed = json.loads(cache.meta("reminders_snoozed", "{}"))
    snoozed[uid] = until.isoformat(timespec="seconds")
    cache.set_meta("reminders_snoozed", json.dumps(snoozed))


def _in(span: timedelta) -> str:
    """A snooze button's words: In 15 min, In 1 hour, In 2 hours."""
    minutes = max(1, round(span.total_seconds() / 60))
    if minutes % 60 == 0:
        return f"In {minutes // 60} hour{'s' if minutes >= 120 else ''}"
    return f"In {minutes} min"


def fire(cache: Cache, now: datetime | None = None, wake: Callable[[], None] | None = None, cfg=None) -> int:
    """Shows what is due. A task's Done marks it done (sent with the next sync); In 1 hour and Tomorrow snooze it."""
    count = 0
    later = timedelta(minutes=int(getattr(cfg, "snooze_minutes", 60) or 60))
    morning = int(getattr(cfg, "morning_hour", 9))
    for r in due(cache, now, cfg):
        mark(cache, r["key"])
        count += 1
        if r["kind"] == "tasks":
            def act(choice: str, uid: str = r["uid"], title: str = r["title"]) -> None:
                if choice == "done":
                    cache.change("tasks", uid, {"status": "done"})
                    activity.log(f"Done from the notification: {title}")
                elif choice in ("hour", "tomorrow"):
                    base = datetime.now()
                    until = base + later if choice == "hour" else (base + timedelta(days=1)).replace(hour=morning, minute=0, second=0)
                    snooze(cache, uid, until)
                    activity.log(f"Snoozed until {until:%a %H:%M}: {title}")
                if wake:
                    wake()

            notify.send(r["title"], r["body"], {"done": "Done", "hour": _in(later), "tomorrow": "Tomorrow"}, act, icon="task-due")
        else:  # an event: Snooze reminds again later, at its start at the latest
            start = r["start"]
            left = start - (now or datetime.now())
            if left.total_seconds() < 60:
                notify.send(r["title"], r["body"], icon="x-office-calendar")
                continue
            wait = min(later, left)
            ekey = f"event:{r['uid']}:{r['start_at']}"

            def act_event(choice: str, ekey: str = ekey, wait: timedelta = wait, title: str = r["title"]) -> None:
                if choice == "again":
                    until = datetime.now() + wait
                    snooze(cache, ekey, until)
                    activity.log(f"Reminds again at {until:%H:%M}: {title}")

            notify.send(r["title"], r["body"], {"again": _in(wait) if wait < left else "At the Start"}, act_event,
                        icon="x-office-calendar")
    return count
