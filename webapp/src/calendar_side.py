"""The Calendar's right panel (István 2026-12-27, Academic's panel on the three views): a month to jump from and today at a
glance. Built from what the view already read, so the panel asks the database nothing more while today is on screen."""

from __future__ import annotations

import calendar as py_calendar
from datetime import date, timedelta
from typing import Any

from . import clock, db, recurrence_expand

DONE = ("done", "archived", "cancelled")


def month(anchor: date, today: date, week_start: str, base: str, label_q: str = "") -> dict[str, Any]:
    """The anchor's month as weeks of days, each day a link that opens the view there; the arrows step a month."""
    cal = py_calendar.Calendar(firstweekday=6 if week_start == "sunday" else 0)
    first = anchor.replace(day=1)
    prev_first = (first - timedelta(days=1)).replace(day=1)
    next_first = (first + timedelta(days=32)).replace(day=1)
    link = lambda d: f"{base}?date_={d.isoformat()}{label_q}"  # noqa: E731
    weeks = [[{"day": d.day, "iso": d.isoformat(), "url": link(d), "in_month": d.month == first.month, "is_today": d == today,
               "is_anchor": d == anchor} for d in week] for week in cal.monthdatescalendar(first.year, first.month)]
    return {"first": first, "weeks": weeks, "prev": link(prev_first), "next": link(next_first),
            "this": link(today), "is_this": first.year == today.year and first.month == today.month}


def today_glance(conn, events: list[dict] | None, tasks: list[dict], window: tuple[date, date]) -> dict[str, Any]:
    """Today: what is still to come (the next timed event), how many events, tasks due and tasks overdue. `events` are the
    view's, used when today is inside `window`; otherwise today's are read on their own."""
    today = clock.today()
    if events is None or not (window[0] <= today <= window[1]):
        events = db.list_events(conn, start=today.isoformat(), end=today.isoformat() + "T23:59:59")
        events = recurrence_expand.expand_events(events, today, today, db.list_holidays_by_calendar(conn),
                                                 db.list_event_occurrence_overrides_by_master(conn))
    key = today.isoformat()
    todays = [e for e in events if (e.get("start_at") or "")[:10] <= key <= ((e.get("end_at") or e.get("start_at") or "")[:10] or key)
              and not e.get("skipped")]
    now = clock.local_now().isoformat(timespec="minutes")  # event times are local and naive
    coming = sorted((e for e in todays if len(e.get("start_at") or "") > 10 and e["start_at"][:16] >= now[:16]), key=lambda e: e["start_at"])
    open_tasks = [t for t in tasks if (t.get("status") or "") not in DONE and t.get("due_at")]
    return {"date": today, "events": len(todays), "next": coming[0] if coming else None,
            "due": sum(1 for t in open_tasks if t["due_at"][:10] == key), "overdue": sum(1 for t in open_tasks if t["due_at"][:10] < key)}
