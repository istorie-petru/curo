"""What the Today views show, from the cache only (so it works offline): today's events, open tasks due by today or overdue,
and habits with today's state."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from ..cache import Cache

OPEN = ("active", "in_progress", "waiting")


def _day(value: str | None) -> str:
    return (value or "")[:10]


def events_on(cache: Cache, day: date) -> list[dict[str, Any]]:
    key = day.isoformat()
    out = [e for e in cache.items("events") if _day(e.get("start_at")) <= key <= _day(e.get("end_at") or e.get("start_at"))
           and e.get("status") != "CANCELLED"]
    return sorted(out, key=lambda e: (not e.get("all_day"), e.get("start_at") or ""))


def upcoming(cache: Cache, days: int = 30, start: date | None = None) -> list[dict[str, Any]]:
    start = start or date.today()
    first, last = start.isoformat(), date.fromordinal(start.toordinal() + days).isoformat()
    out = [e for e in cache.items("events") if first <= _day(e.get("start_at")) <= last and e.get("status") != "CANCELLED"]
    return sorted(out, key=lambda e: e.get("start_at") or "")


def open_tasks(cache: Cache, recurring: bool = False) -> list[dict[str, Any]]:
    out = [t for t in cache.items("tasks") if t.get("status") in OPEN and (recurring or not t.get("recurring"))]
    return sorted(out, key=lambda t: (not t.get("due_at"), t.get("due_at") or "", t.get("title") or ""))


def due_today(cache: Cache, day: date | None = None) -> list[dict[str, Any]]:
    key = (day or date.today()).isoformat()
    return [t for t in open_tasks(cache) if t.get("due_at") and _day(t["due_at"]) <= key]


def is_overdue(task: dict[str, Any], day: date | None = None) -> bool:
    return bool(task.get("due_at")) and _day(task["due_at"]) < (day or date.today()).isoformat()


def when(item: dict[str, Any]) -> str:
    """A short time label: 10:00 – 11:50, All day, or a date."""
    if item.get("all_day"):
        return "All day"
    start, end = item.get("start_at") or item.get("due_at") or "", item.get("end_at") or ""
    if len(start) >= 16:
        label = start[11:16]
        if len(end) >= 16 and end[:10] == start[:10]:
            label += " – " + end[11:16]
        return label
    return start[:10]


def contact_line(c: dict[str, Any]) -> str:
    bits = [c.get("org") or "", ", ".join(p.get("value", p) if isinstance(p, dict) else str(p) for p in (c.get("phones") or [])[:1]),
            ", ".join(e.get("value", e) if isinstance(e, dict) else str(e) for e in (c.get("emails") or [])[:1])]
    return " · ".join(b for b in bits if b)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="minutes")
