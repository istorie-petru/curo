"""Content of the Secretariat page: an agenda-style list for one day.

Pure and clock-free: callers pass today's date and the already scoped
tasks, events and habits. Feature notes:
docs/canon.md (4. Home and search).
"""

from datetime import date, timedelta

from . import i18n

MAX_RECENT_NOTES = 2
SPACE_NOTES = 8  # a space's view of Home lists more of its notes: they are most of what a space holds
UPCOMING_EVENT_DAYS = 3  # Next days: the events of the next three days
AGENDA_DAYS = 30
# Home adapts to what there is (István 2026-12-26, "adaptive and modular, in one word smart"): the page holds about ROW_BUDGET rows,
# shared by the sections that have something, each between CAP_MIN and CAP_MAX before the rest folds into "N more" (MORE_URLS).
ROW_BUDGET = 26
CAP_MIN, CAP_MAX = 4, 10
# Coming up looks two weeks past this week's end, and past an empty stretch (holidays, then exams) up to four months, until it
# has COMING_MIN things ahead.
COMING_DAYS = 14
COMING_REACH = 120
COMING_MIN = 3
THIN_ROWS = 6  # a page with fewer rows offers its quick actions under them
LEFT = ("overdue", "events_today", "tasks_today", "tasks_week")  # bound to a time: they lead, in the first column
ORDER = LEFT + ("habits", "next_days", "in_progress", "coming", "someday", "people", "notes")  # then "money", which only a thin space's view takes (with_money)
# Where a section's "N more" row leads (István 2026-12-26: "it should simply go to tasks"): the page that holds them all.
MORE_URLS = {"overdue": "/tasks", "tasks_today": "/tasks?date_filter=today", "tasks_week": "/tasks?date_filter=this_week",
             "in_progress": "/tasks", "someday": "/tasks", "events_today": "/calendar", "next_days": "/calendar", "coming": "/calendar",
             "habits": "/habits", "people": "/contacts", "notes": "/notebook", "money": "/finance/transactions"}
TITLES = {"overdue": "Overdue", "events_today": "Events today", "tasks_today": "Tasks due today", "tasks_week": "Tasks due this week",
          "habits": "Habits", "next_days": "Next days", "in_progress": "In progress", "coming": "Coming up", "someday": "Someday",
          "people": "People", "notes": "Notes", "money": "Transactions"}


def greeting(hour: int, name: str | None = None) -> str:
    base = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    return f"{base}, {name}" if name else base


def _day(value: str | None) -> str:
    return (value or "")[:10]


def _hm(value: str | None) -> str:
    return (value or "")[11:16]


def _is_open(task: dict) -> bool:
    return task.get("status") not in ("done", "archived")


def notes_to_show(notes: list[dict], recent_uids: list[str], most: int = MAX_RECENT_NOTES) -> list[dict]:
    """Every pinned note, then the `most` unpinned notes opened most recently (`recent_uids`, latest first)."""
    pinned = [n for n in notes if n.get("pinned")]
    by_uid = {n["uid"]: n for n in notes if not n.get("pinned")}
    recent = [by_uid[u] for u in recent_uids if u in by_uid][:most]
    return pinned + recent


def end_of_week(today: date) -> date:
    return today + timedelta(days=6 - today.weekday())


def coming_up(today: date, ahead: list[dict]) -> list[dict]:
    """What lies ahead and is not listed above: everything up to COMING_DAYS past this week's end, or, when that is fewer than
    COMING_MIN, the first COMING_MIN within COMING_REACH (a quiet stretch does not hide the exams after it). Items carry `day` (ISO)."""
    start = today.isoformat()
    near = (end_of_week(today) + timedelta(days=COMING_DAYS)).isoformat()
    reach = (today + timedelta(days=COMING_REACH)).isoformat()
    rows = sorted((a for a in ahead if start < a["day"] <= reach), key=lambda a: (a["day"], a.get("at") or "", a.get("title") or ""))
    within = [a for a in rows if a["day"] <= near]
    return within if len(within) >= COMING_MIN else rows[:max(COMING_MIN, len(within))]


def in_words(today: date, day: str) -> str:
    """How far off a day is, for Coming up: "Tomorrow", "In 5 days", "In 3 weeks", "In 2 months"."""
    n = (date.fromisoformat(day[:10]) - today).days
    if n <= 1:
        return i18n.gettext("Today") if n <= 0 else i18n.gettext("Tomorrow")
    if n < 14:
        return i18n.ngettext("In %(num)s day", "In %(num)s days", n)
    if n < 60:
        return i18n.ngettext("In %(num)s week", "In %(num)s weeks", round(n / 7))
    return i18n.ngettext("In %(num)s month", "In %(num)s months", round(n / 30))


def cap_for(count: int) -> int:
    """How many rows each section shows when `count` sections have something."""
    return max(CAP_MIN, min(CAP_MAX, ROW_BUDGET // max(count, 1)))


def _fold(rows: list, cap: int) -> tuple[list, int]:
    """The rows shown and how many fold into "N more"; one row over is shown rather than folded."""
    return (rows, 0) if len(rows) <= cap + 1 else (rows[:cap], len(rows) - cap)


def _columns(sections: list[dict]) -> tuple[list[dict], list[dict]]:
    """Sections bound to a time lead the first column; the others go to the shorter column. When the first column runs much longer
    than the second, its last sections move over, so the page does not lean."""
    height = lambda s: 2 + len(s["rows"]) + (1 if s["more"] else 0) + (1 if s.get("earlier") else 0)
    left = [s for s in sections if s["key"] in LEFT]
    right: list[dict] = []
    for s in (s for s in sections if s["key"] not in LEFT):
        (left if sum(map(height, left)) <= sum(map(height, right)) else right).append(s)
    while len(left) > 1 and sum(map(height, left)) - sum(map(height, right)) > height(left[-1]):
        right.insert(0, left.pop())
    return left, right


def build(today: date, tasks: list[dict], events: list[dict], habits: list[dict], notes: list[dict] | None = None,
          recent_uids: list[str] | None = None, most_notes: int = MAX_RECENT_NOTES, *, now_hm: str = "",
          ahead: list[dict] | None = None, people: list[dict] | None = None, later_events: list[dict] | None = None) -> dict:
    """The sections of Home (or of a space's view of it), in ORDER, each {key, title, rows, all, more}, laid out in two columns.

    `events` must already be expanded into occurrences. Overdue open tasks have a section of their own. Events today that ended
    before `now_hm` (HH:MM) fold into `earlier`; the one running carries `now`. `ahead` holds the important things past this week
    (deadlines, exams, birthdays, holidays) as {kind, title, day, at, url, icon, color}; dated tasks past this week join them.
    `people` (a space's contacts) makes a People section. A section without rows is left out. `later_events` (further ahead than
    `events`) only tell a clear day what comes next.
    """
    today_iso = today.isoformat()
    week_end_iso = end_of_week(today).isoformat()
    soon_iso = (today + timedelta(days=UPCOMING_EVENT_DAYS)).isoformat()
    open_tasks = [t for t in tasks if _is_open(t)]
    # Tasks completed moments ago arrive in `tasks` too (the caller applies the check-off grace period); they stay in their list, done.
    listable = [t for t in tasks if t.get("status") != "archived"]
    by_due = lambda t: (not _is_open(t), t.get("due_at") or "", t.get("title") or "")

    events_today = sorted((e for e in events if _day(e.get("start_at")) == today_iso), key=lambda e: e.get("start_at") or "")
    for e in events_today:
        timed = not e.get("all_day") and len(e.get("start_at") or "") > 10
        end = _hm(e.get("end_at")) if _day(e.get("end_at")) == today_iso else ("24:00" if e.get("end_at") else _hm(e.get("start_at")))
        e["ended"] = bool(now_hm and timed and end and end <= now_hm)
        e["now"] = bool(now_hm and timed and _hm(e.get("start_at")) <= now_hm < (end or "24:00"))
        e["until"] = end if e["now"] and end != "24:00" else ""
    # A task checked off moments ago stays where it was, done: an overdue one in Overdue, never under "Tasks due today" (HO-5).
    overdue = sorted((t for t in listable if t.get("due_at") and _day(t["due_at"]) < today_iso), key=by_due)
    due_today = sorted((t for t in listable if t.get("due_at") and _day(t["due_at"]) == today_iso), key=by_due)
    due_week = sorted((t for t in listable if t.get("due_at") and today_iso < _day(t["due_at"]) <= week_end_iso), key=by_due)
    listed = {t["uid"] for t in overdue + due_today + due_week}
    in_progress = [t for t in open_tasks if t.get("status") == "in_progress" and t["uid"] not in listed]
    shown = listed | {t["uid"] for t in in_progress}
    someday = sorted((t for t in open_tasks if not t.get("due_at") and t["uid"] not in shown), key=lambda t: t.get("created_at") or "", reverse=True)
    later_tasks = [{"kind": "task", "item": t, "day": _day(t["due_at"]), "at": t["due_at"], "title": t.get("title")}
                   for t in open_tasks if t.get("due_at") and _day(t["due_at"]) > week_end_iso and t["uid"] not in shown]
    next_days = sorted((e for e in events if today_iso < _day(e.get("start_at")) <= soon_iso), key=lambda e: e.get("start_at") or "")
    rows = {
        "overdue": overdue,
        "events_today": [e for e in events_today if not e["ended"]],
        "tasks_today": due_today,
        "tasks_week": due_week,
        "habits": list(habits),
        "next_days": next_days,
        "in_progress": in_progress,
        "coming": coming_up(today, [a for a in (ahead or []) if a["day"] > soon_iso or a["kind"] != "event"] + later_tasks),
        "someday": someday,
        "people": list(people or []),
        "notes": notes_to_show(notes or [], recent_uids or [], most_notes),
    }
    for a in rows["coming"]:
        a["rel"] = in_words(today, a["day"])
        a["far"] = (date.fromisoformat(a["day"]) - today).days >= 14  # far off: the date shows beside "In 3 weeks"
    earlier = [e for e in events_today if e["ended"]]
    keys = [k for k in ORDER if rows[k]]  # events all over by now leave with their section (Calendar keeps them)
    cap = cap_for(len(keys))
    sections = []
    for k in keys:
        shown_rows, more = _fold(rows[k], cap)
        sections.append({"key": k, "title": TITLES[k], "rows": shown_rows, "all": rows[k], "more": more, "more_url": MORE_URLS[k],
                         **({"earlier": earlier} if k == "events_today" else {})})
    thin = sum(len(s["rows"]) for s in sections) < THIN_ROWS
    # A page with little on it reads top to bottom in one column, in ORDER, rather than scattered over two.
    left, right = ([], sections) if thin else _columns(sections)
    return {
        "sections": sections,
        "left": left,
        "right": right,
        "empty": not sections,
        "thin": thin,
        # Nothing left to do today: no event still to come, nothing overdue, no open task due today.
        "clear": not (rows["events_today"] or any(_is_open(t) for t in overdue + due_today)),
        "next": _next_thing(today_iso, now_hm, later_events if later_events is not None else events, open_tasks),
    }


def with_money(page: dict, rows: list[dict]) -> dict:
    """A thin page (a space's view of Home with little in it) takes the latest transactions as its last section, so it is not bare;
    a fuller page is left as it was. The page keeps its one column."""
    if not rows or not page["thin"]:
        return page
    section = {"key": "money", "title": TITLES["money"], "rows": list(rows), "all": list(rows), "more": 0, "more_url": MORE_URLS["money"]}
    sections = page["sections"] + [section]
    return {**page, "sections": sections, "left": [], "right": sections, "empty": False}


def _next_thing(today_iso: str, now_hm: str, events: list[dict], open_tasks: list[dict]) -> dict | None:
    """The first event or dated task still ahead (later today or after): what a clear day points to."""
    moment = f"{today_iso}T{now_hm or '00:00'}"
    # Compared to the minute, and never the event running now: one starting this minute was both "Now" and "Then" (HO-4).
    rows = [{"kind": "event", "item": e, "at": e.get("start_at") or ""} for e in events
            if (e.get("start_at") or "")[:16] > moment and not e.get("now")]
    rows += [{"kind": "task", "item": t, "at": t.get("due_at") or ""} for t in open_tasks if (t.get("due_at") or "")[:16] > moment]
    return min(rows, key=lambda r: r["at"]) if rows else None


def moment(now_hm: str, allocations: list[dict], page: dict, yesterday: list[dict] | None = None) -> dict:
    """What is happening now, for the line at the top of Home (István 2026-12-26: "dependent on what is happening at that moment"):
    rest or free time inside a sleep or leisure allocation, an event running, a work allocation, a clear day, or else a busy day
    with what is left of it. An allocation past midnight (end before start) runs into the next day: yesterday's late ones count
    until they end this morning."""
    def inside(a: dict, carried: bool) -> bool:
        start, end = a.get("start") or "", a.get("end") or "24:00"
        if end > start:
            return not carried and start <= now_hm < end
        return now_hm < end if carried else now_hm >= start

    def until(a: dict) -> str:
        end = a.get("end") or ""
        return "" if end >= "23:59" else end

    held = [(a, carried) for carried, items in ((True, yesterday or []), (False, allocations)) for a in items if inside(a, carried)]
    for kind in ("sleep", "leisure"):
        for a, _ in held:
            if a.get("kind") == kind:
                return {"kind": kind, "until": until(a), "label": a.get("label") or ""}
    rows = {s["key"]: s["all"] for s in page["sections"]}
    running = next((e for e in rows.get("events_today", []) if e.get("now")), None)
    if running:
        return {"kind": "now", "item": running, "until": running.get("until") or ""}
    if page["clear"]:
        return {"kind": "clear", "until": "", "label": ""}
    work = next((a for a, _ in held if a.get("kind") == "work"), None)
    left = {"overdue": sum(1 for t in rows.get("overdue", []) if _is_open(t)), "events": len(rows.get("events_today", [])),
            "tasks": sum(1 for t in rows.get("tasks_today", []) if _is_open(t))}
    if work:
        return {"kind": "work", "until": until(work), "label": work.get("aim") or work.get("label") or "", "left": left}
    return {"kind": "busy", "until": "", "label": "", "left": left}


def build_agenda(today: date, tasks: list[dict], events: list[dict], deadlines: list[dict] | None = None,
                 days: int = AGENDA_DAYS) -> list[dict]:
    """The Agenda view of a scoped page: overdue tasks and deadlines, then everything dated
    up to `days` ahead, as sections (Overdue, Today, This week, Later). No habits.

    `events` must already be expanded into occurrences; each deadline is
    {"title", "date" (ISO), "text", "color"}.
    """
    today_iso = today.isoformat()
    week_iso = end_of_week(today).isoformat()
    end_iso = (today + timedelta(days=days)).isoformat()
    entries = []
    for t in tasks:
        if _is_open(t) and t.get("due_at") and _day(t["due_at"]) <= end_iso:
            entries.append({"kind": "task", "item": t, "day": _day(t["due_at"]), "at": t["due_at"]})
    for e in events:
        if today_iso <= _day(e.get("start_at")) <= end_iso:
            entries.append({"kind": "event", "item": e, "day": _day(e["start_at"]), "at": e["start_at"]})
    for d in deadlines or []:
        if d["date"] <= end_iso:
            entries.append({"kind": "deadline", "item": d, "day": d["date"], "at": d["date"]})
    entries.sort(key=lambda x: (x["day"], x["at"], x["item"].get("title") or ""))
    sections = [("Overdue", lambda d: d < today_iso), ("Today", lambda d: d == today_iso),
                ("This week", lambda d: today_iso < d <= week_iso), ("Later", lambda d: d > week_iso)]
    out = []
    for title, test in sections:
        rows = [x for x in entries if test(x["day"])]
        if rows:
            out.append({"title": title, "entries": rows, "overdue": title == "Overdue"})
    return out
