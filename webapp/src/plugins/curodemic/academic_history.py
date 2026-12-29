"""Academic's part of the API history: a semester, everything of one discipline in one semester, and a discipline's rename.

The snapshots and restores of api_history (the undoable changes made through the API and MCP) for Academic; they register
themselves in api_history.SNAPSHOTS and RESTORES, so the hub's history never reads Curodemic's tables (MG-3).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ... import db
from ...api_history import RESTORES, SNAPSHOTS, _in, _put_rows, _rows
from ...api_write import EditError


def _semester(conn: sqlite3.Connection, uid: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM university_semesters WHERE uid = ?", (uid,)).fetchone()
    return {"row": dict(row)} if row else None


_SCOPED = ("university_sheet", "university_slots", "university_topics", "university_milestones", "university_readings",
           "university_grades", "university_lessons")


def _discipline(conn: sqlite3.Connection, key: list[str]) -> dict[str, Any]:
    """Every row of one discipline in one semester, and the events and tasks they own."""
    sem, name = key
    by = "WHERE semester_uid = ? AND discipline_tag = ? COLLATE NOCASE"
    tables = {t: _rows(conn, f"SELECT * FROM {t} {by} ORDER BY rowid", (sem, name)) for t in _SCOPED}
    series = [r["series_uid"] for r in tables["university_slots"]]
    topics = [r["uid"] for r in tables["university_topics"]]
    tables["event_series"] = _rows(conn, f"SELECT * FROM event_series WHERE uid IN ({_in(series)}) ORDER BY uid", series)
    tables["university_topic_classes"] = _rows(conn, f"SELECT * FROM university_topic_classes WHERE topic_uid IN ({_in(topics)}) "
                                                     "ORDER BY topic_uid, event_uid", topics)
    event_uids = {r["uid"] for r in conn.execute(f"SELECT uid FROM events WHERE series_uid IN ({_in(series)})", series)}
    event_uids |= {r["event_uid"] for r in tables["university_milestones"] if r["event_uid"]}
    task_uids = {r["task_uid"] for r in tables["university_milestones"] if r["task_uid"]}
    task_uids |= {r["task_uid"] for r in tables["university_readings"]}
    task_uids |= {r[0] for r in conn.execute("SELECT object_id FROM object_labels WHERE object_type = 'task' AND label_name = ? COLLATE NOCASE", (name,))}
    events, tasks = sorted(event_uids), sorted(task_uids)
    tables["university_attendance"] = _rows(conn, f"SELECT * FROM university_attendance WHERE event_uid IN ({_in(events)}) ORDER BY event_uid", events)
    links = events + tasks
    for t in ("object_labels", "object_contacts"):
        tables[t] = _rows(conn, f"SELECT * FROM {t} WHERE object_type IN ('event', 'task') AND object_id IN ({_in(links)}) "
                                f"ORDER BY object_type, object_id, {'label_name' if t == 'object_labels' else 'contact_uid'}", links)
    tables["teacher_tags"] = _rows(conn, "SELECT * FROM object_labels WHERE object_type = 'contact' AND label_name = ? COLLATE NOCASE ORDER BY object_id", (name,))
    return {"tables": tables, "events": db.get_events(conn, events), "tasks": db.get_tasks(conn, tasks)}


_FOLD = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")  # what COLLATE NOCASE folds: ASCII letters only


def _fold(text: str) -> str:
    return (text or "").translate(_FOLD)


def _each(values) -> str:
    return json.dumps(sorted(set(values)))


def disciplines(conn: sqlite3.Connection, keys: list[tuple[str, str]]) -> dict[tuple[str, str], dict[str, Any]]:
    """`take(conn, "discipline", key)` for many disciplines at once, each the same snapshot, in about twenty queries in all
    instead of about twenty a discipline (a backup's window compares every discipline of the backup with now)."""
    keys = [tuple(k) for k in keys]
    if not keys:
        return {}
    sems = _each(k[0] for k in keys)
    scoped: dict[str, dict[tuple[str, str], list[dict[str, Any]]]] = {}
    for t in _SCOPED:
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for r in _rows(conn, f"SELECT * FROM {t} WHERE semester_uid IN (SELECT value FROM json_each(?)) ORDER BY rowid", (sems,)):
            grouped.setdefault((r["semester_uid"], _fold(r["discipline_tag"])), []).append(r)
        scoped[t] = grouped
    own = {k: {t: scoped[t].get((k[0], _fold(k[1])), []) for t in _SCOPED} for k in keys}
    every_series = [r["series_uid"] for tables in own.values() for r in tables["university_slots"]]
    every_topic = [r["uid"] for tables in own.values() for r in tables["university_topics"]]
    series_rows = _rows(conn, "SELECT * FROM event_series WHERE uid IN (SELECT value FROM json_each(?)) ORDER BY uid", (_each(every_series),))
    topic_rows = _rows(conn, "SELECT * FROM university_topic_classes WHERE topic_uid IN (SELECT value FROM json_each(?)) ORDER BY topic_uid, event_uid",
                       (_each(every_topic),))
    events_of: dict[str, set[str]] = {}
    for r in conn.execute("SELECT uid, series_uid FROM events WHERE series_uid IN (SELECT value FROM json_each(?))", (_each(every_series),)):
        events_of.setdefault(r["series_uid"], set()).add(r["uid"])
    names = _each(k[1] for k in keys)
    tagged: dict[str, set[str]] = {}
    for r in conn.execute("SELECT object_id, label_name FROM object_labels WHERE object_type = 'task' "
                          "AND label_name COLLATE NOCASE IN (SELECT value FROM json_each(?))", (names,)):
        tagged.setdefault(_fold(r["label_name"]), set()).add(r["object_id"])
    teachers = _rows(conn, "SELECT * FROM object_labels WHERE object_type = 'contact' AND label_name COLLATE NOCASE IN (SELECT value FROM json_each(?)) "
                           "ORDER BY object_id", (names,))
    links_of: dict[tuple[str, str], tuple[list[str], list[str]]] = {}
    for k, tables in own.items():
        series = {r["series_uid"] for r in tables["university_slots"]}
        event_uids = set().union(*(events_of.get(s, set()) for s in series))
        event_uids |= {r["event_uid"] for r in tables["university_milestones"] if r["event_uid"]}
        task_uids = {r["task_uid"] for r in tables["university_milestones"] if r["task_uid"]}
        task_uids |= {r["task_uid"] for r in tables["university_readings"]}
        task_uids |= tagged.get(_fold(k[1]), set())
        links_of[k] = (sorted(event_uids), sorted(task_uids))
    all_events = sorted({u for e, _ in links_of.values() for u in e})
    all_links = _each([u for e, t in links_of.values() for u in e + t])
    attendance = _rows(conn, "SELECT * FROM university_attendance WHERE event_uid IN (SELECT value FROM json_each(?)) ORDER BY event_uid", (_each(all_events),))
    linked = {t: _rows(conn, f"SELECT * FROM {t} WHERE object_type IN ('event', 'task') AND object_id IN (SELECT value FROM json_each(?)) "
                             f"ORDER BY object_type, object_id, {'label_name' if t == 'object_labels' else 'contact_uid'}", (all_links,))
              for t in ("object_labels", "object_contacts")}
    event_rows = {e["uid"]: e for e in db.get_events(conn, all_events)}
    task_rows = {t["uid"]: t for t in db.get_tasks(conn, sorted({u for _, t in links_of.values() for u in t}))}
    out = {}
    for k, tables in own.items():
        events, tasks = links_of[k]
        series, topics = {r["series_uid"] for r in tables["university_slots"]}, {r["uid"] for r in tables["university_topics"]}
        ev, links = set(events), set(events) | set(tasks)
        snap = dict(tables)
        snap["event_series"] = [r for r in series_rows if r["uid"] in series]
        snap["university_topic_classes"] = [r for r in topic_rows if r["topic_uid"] in topics]
        snap["university_attendance"] = [r for r in attendance if r["event_uid"] in ev]
        for t, rows in linked.items():
            snap[t] = [r for r in rows if r["object_id"] in links]
        snap["teacher_tags"] = [r for r in teachers if _fold(r["label_name"]) == _fold(k[1])]
        out[k] = {"tables": snap, "events": [event_rows[u] for u in events if u in event_rows], "tasks": [task_rows[u] for u in tasks if u in task_rows]}
    return out


def _restore_semester(conn: sqlite3.Connection, uid: str, snap: dict[str, Any] | None) -> None:
    if snap is None:
        if conn.execute("SELECT 1 FROM university_slots WHERE semester_uid = ? UNION SELECT 1 FROM university_sheet WHERE semester_uid = ?",
                        (uid, uid)).fetchone():
            raise EditError("invalid", "The period has disciplines with details now; undo those changes first")
        conn.execute("DELETE FROM university_semesters WHERE uid = ?", (uid,))
    else:
        _put_rows(conn, "university_semesters", [snap["row"]])
    conn.commit()


def _restore_discipline(conn: sqlite3.Connection, key: list[str], snap: dict[str, Any] | None) -> None:
    from . import university_plan as up

    sem_uid, name = key
    if snap is None:
        semester = up.get_semester(conn, sem_uid)
        if semester is None:
            return
        try:
            up.remove_discipline(conn, semester, name)
        except up.PlanError as exc:
            raise EditError("invalid", f"{exc} Undo the later changes to {name} first.") from None
        return
    now = _discipline(conn, key)
    keep_events = {e["uid"] for e in snap["events"]}
    keep_tasks = {t["uid"] for t in snap["tasks"]}
    with up._owner():
        for e in now["events"]:
            if e["uid"] not in keep_events:
                db.delete_event(conn, e["uid"])
        for t in now["tasks"]:
            if t["uid"] not in keep_tasks:
                db.delete_task(conn, t["uid"])
        by = "WHERE semester_uid = ? AND discipline_tag = ? COLLATE NOCASE"
        for t in _SCOPED:
            conn.execute(f"DELETE FROM {t} {by}", (sem_uid, name))
        series = [r["series_uid"] for r in now["tables"]["university_slots"]]
        topics = [r["uid"] for r in now["tables"]["university_topics"]]
        conn.execute(f"DELETE FROM event_series WHERE uid IN ({_in(series)})", series)
        conn.execute(f"DELETE FROM university_topic_classes WHERE topic_uid IN ({_in(topics)})", topics)
        links = [e["uid"] for e in now["events"]] + [t["uid"] for t in now["tasks"]]
        conn.execute(f"DELETE FROM university_attendance WHERE event_uid IN ({_in(links)})", links)
        for t in ("object_labels", "object_contacts"):
            conn.execute(f"DELETE FROM {t} WHERE object_type IN ('event', 'task') AND object_id IN ({_in(links)})", links)
        conn.execute("DELETE FROM object_labels WHERE object_type = 'contact' AND label_name = ? COLLATE NOCASE", (name,))
        conn.commit()
        for e in snap["events"]:
            db.upsert_event(conn, dict(e))
        for t in snap["tasks"]:
            db.upsert_task(conn, dict(t))
        for table, rows in snap["tables"].items():
            _put_rows(conn, "object_labels" if table == "teacher_tags" else table, rows)
        conn.commit()


def _rename_state(conn: sqlite3.Connection, key: list[str]) -> dict[str, Any]:
    from . import university_plan as up

    sem_uid, _old, new = key
    semester = up.get_semester(conn, sem_uid)
    names = {d["name"] for d in up.disciplines(conn, semester)} if semester else set()
    return {"name": new if new in names else None}


def _restore_rename(conn: sqlite3.Connection, key: list[str], snap: Any) -> None:
    from . import university_plan as up
    from ...api_university import _colors

    sem_uid, old, new = key
    semester = up.get_semester(conn, sem_uid)
    look = next((d for d in up.disciplines(conn, semester) if d["name"] == new), None) if semester else None
    if look is None:
        raise EditError("not_found", f"No discipline named {new} to rename back")
    up.save_discipline(conn, semester, old=new, name=old, color=look.get("color") or "gray", icon=look.get("icon") or "",
                       teacher_names=None, colors=_colors())


def _undo_rename(conn: sqlite3.Connection, key: list[str], before: Any) -> None:
    if before == "renamed-from":
        _restore_rename(conn, key, before)
    else:
        sem_uid, old, new = key
        _restore_rename(conn, [sem_uid, new, old], before)


def semester_names(conn: sqlite3.Connection) -> dict[str, str]:
    """{uid: name} of every semester; empty for a database (a backup, say) without Academic's tables."""
    try:
        return {r["uid"]: r["name"] for r in conn.execute("SELECT uid, name FROM university_semesters")}
    except sqlite3.Error:
        return {}


def discipline_keys(conn: sqlite3.Connection) -> set[tuple[str, str]]:
    """(semester uid, discipline) of every discipline that has a detail anywhere, as `disciplines` takes them."""
    keys: set[tuple[str, str]] = set()
    for table in ("university_sheet", "university_slots", "university_milestones", "university_topics", "university_readings", "university_lessons"):
        try:
            keys |= {(r[0], r[1]) for r in conn.execute(f"SELECT DISTINCT semester_uid, discipline_tag FROM {table}")}  # noqa: S608
        except sqlite3.Error:
            pass
    return keys


SNAPSHOTS.update({"semester": _semester, "discipline": _discipline, "rename": _rename_state})
RESTORES.update({"semester": _restore_semester, "discipline": _restore_discipline, "rename": _undo_rename})
