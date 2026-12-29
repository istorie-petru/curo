"""Time allocations (canon: Calendar, 2026-12-22): weekly rules and time made by hand on one day, the hours they give each day,
their phone API, and migration 185 that turned the old work sessions into Work allocations."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from src import db
from tests.test_api_access import _bearer, _conn, _personal_token, app_client  # noqa: F401

MONDAY = date(2026, 12, 21)


@pytest.fixture()
def conn(tmp_path):
    with db.connect(tmp_path / "cache.sqlite") as c:
        yield c


def _task(conn, uid="t1", title="Essay"):
    db.upsert_task(conn, {"uid": uid, "title": title, "description": "", "status": "active", "created_at": datetime.now(timezone.utc).isoformat()})


def _hours(items):
    return [(i["kind"], i["start"], i["end"], i["from_rule"]) for i in items]


def test_a_rule_gives_its_hours_on_its_weekdays_only(conn):
    db.upsert_time_block(conn, {"uid": "r1", "kind": "work", "start_time": "09:00", "end_time": "12:00", "days": "Monday,Wednesday"})
    days = db.day_allocations(conn, [MONDAY, date(2026, 12, 22)])
    assert _hours(days["2026-12-21"]) == [("work", "09:00", "12:00", True)]
    assert days["2026-12-22"] == []


def test_time_made_by_hand_takes_its_hours_out_of_a_rule_that_day_only(conn):
    db.upsert_time_block(conn, {"uid": "r1", "kind": "work", "start_time": "09:00", "end_time": "17:00", "days": "Monday,Tuesday"})
    db.create_allocation(conn, "transport", "2026-12-21", "12:00", "13:00")
    days = db.day_allocations(conn, [MONDAY, date(2026, 12, 22)])
    assert _hours(days["2026-12-21"]) == [("work", "09:00", "12:00", True), ("transport", "12:00", "13:00", False),
                                         ("work", "13:00", "17:00", True)]
    assert _hours(days["2026-12-22"]) == [("work", "09:00", "17:00", True)]
    assert db.list_time_blocks(conn)[0]["start_time"] == "09:00"  # the rule itself stays


def test_one_day_of_a_rule_changed_or_skipped_leaves_the_other_days(conn):
    db.upsert_time_block(conn, {"uid": "r1", "kind": "sleep", "start_time": "00:00", "end_time": "07:00", "days": "Monday,Tuesday"})
    uid = db.rule_day_uid(conn, "r1", "2026-12-21")
    assert db.rule_day_uid(conn, "r1", "2026-12-21") == uid  # made once
    db.update_allocation(conn, uid, start_time="01:00")
    db.update_allocation(conn, db.rule_day_uid(conn, "r1", "2026-12-22"), skipped=1)
    days = db.day_allocations(conn, [MONDAY, date(2026, 12, 22), date(2026, 12, 28)])
    assert _hours(days["2026-12-21"]) == [("sleep", "01:00", "07:00", True)]
    assert days["2026-12-22"] == []
    assert _hours(days["2026-12-28"]) == [("sleep", "00:00", "07:00", True)]


def test_time_made_by_hand_never_overlaps_other_time_made_by_hand(conn):
    _task(conn)
    old = db.create_allocation(conn, "work", "2026-12-21", "09:00", "17:00", aim="Chapter 2")
    db.set_allocation_tasks(conn, old, ["t1"])
    db.make_room(conn, db.create_allocation(conn, "leisure", "2026-12-21", "12:00", "13:00"))
    items = db.day_allocations(conn, [MONDAY])["2026-12-21"]
    assert _hours(items) == [("work", "09:00", "12:00", False), ("leisure", "12:00", "13:00", False), ("work", "13:00", "17:00", False)]
    assert [i["aim"] for i in items] == ["Chapter 2", "", "Chapter 2"]
    assert [[t["uid"] for t in i["tasks"]] for i in items] == [["t1"], [], ["t1"]]  # both halves keep the task
    db.make_room(conn, db.create_allocation(conn, "sleep", "2026-12-21", "08:00", "18:00"))
    assert _hours(db.day_allocations(conn, [MONDAY])["2026-12-21"]) == [("sleep", "08:00", "18:00", False)]


def test_sleep_and_transport_carry_no_aim_and_no_tasks(conn):
    _task(conn)
    uid = db.create_allocation(conn, "work", "2026-12-21", "09:00", "10:00", aim="Read")
    db.set_allocation_tasks(conn, uid, ["t1", "t1"])
    assert [t["uid"] for t in db.allocation_tasks(conn, [uid])[uid]] == ["t1"]
    db.update_allocation(conn, uid, kind="transport")
    row = db.get_allocation(conn, uid)
    assert row["aim"] == "" and db.allocation_tasks(conn, [uid]) == {}


def test_the_phones_read_make_and_take_away_time(app_client):
    h = _bearer(_personal_token(app_client, "read:calendar write:calendar")[1])
    with _conn(app_client) as c:
        _task(c)
        db.upsert_time_block(c, {"uid": "r1", "kind": "work", "start_time": "09:00", "end_time": "12:00", "days": "Monday"})
    made = app_client.post("/api/v1/time-allocations", json={"kind": "leisure", "day": "2026-12-21", "start": "10:00", "end": "11:00",
                                                             "aim": "Walk", "tasks": ["t1", "nope"]}, headers=h)
    assert made.status_code == 201
    got = made.json()
    assert (got["kind"], got["aim"], [t["uid"] for t in got["tasks"]]) == ("leisure", "Walk", ["t1"])
    listed = app_client.get("/api/v1/time-allocations", params={"start": "2026-12-21"}, headers=h).json()["items"]
    assert [(i["kind"], i["start"], i["end"]) for i in listed] == [
        ("work", "09:00", "10:00"), ("leisure", "10:00", "11:00"), ("work", "11:00", "12:00")]
    assert app_client.delete(f"/api/v1/time-allocations/{got['uid']}", headers=h).json() == {"ok": True}
    listed = app_client.get("/api/v1/time-allocations", params={"start": "2026-12-21"}, headers=h).json()["items"]
    assert [(i["start"], i["end"]) for i in listed] == [("09:00", "12:00")]


def test_the_phones_are_refused_bad_days_and_hours(app_client):
    h = _bearer(_personal_token(app_client, "read:calendar write:calendar")[1])
    bad = {"kind": "work", "day": "2026-12-21", "start": "11:00", "end": "10:00"}
    assert app_client.post("/api/v1/time-allocations", json=bad, headers=h).status_code == 400
    assert app_client.post("/api/v1/time-allocations", json={**bad, "kind": "nap", "end": "12:00"}, headers=h).status_code == 400
    assert app_client.get("/api/v1/time-allocations", params={"start": "2026-12-01", "end": "2027-02-01"}, headers=h).status_code == 400
    assert app_client.delete("/api/v1/time-allocations/nope", headers=h).status_code == 404


