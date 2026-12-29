"""The Academic page's course list (István 2026-12-25, layout C): the courses you study and the courses you teach apart, beside the week,
each with the one thing to know about it."""

from datetime import date, datetime, timezone

import pytest

from src.plugins.curodemic import academic_teach as at
from src import clock, db
from src.plugins.curodemic import study_page
from src.plugins.curodemic import university_plan as up
from src.routers.labels import COLORS

TODAY = date(2026, 10, 26)


@pytest.fixture()
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_MODULES", "academic")
    clock.set_override(datetime(2026, 10, 26, 9, 0, tzinfo=timezone.utc))
    with db.connect(tmp_path / "c.sqlite") as c:
        yield c
    clock.set_override(None)


@pytest.fixture()
def sem(conn):
    uid = up.save_semester(conn, uid=None, name="Autumn 2026", shelf_name="", start_date="2026-10-05", end_date="2027-02-14", class_end_date="2026-12-18")
    s = up.get_semester(conn, uid)
    for name, color in (("Biology", "green"), ("History 9A", "red")):
        up.save_discipline(conn, s, old="", name=name, color=color, icon="book-open", teacher_names="", colors=COLORS)
    up.save_slot(conn, s, "Biology", {"weekday": 0, "start": "10:00", "end": "12:00", "kind": "lecture", "weeks": "all"})
    at.set_role(conn, s["uid"], "History 9A", "teach")
    return s


def test_study_and_teach_courses_are_listed_apart_and_a_course_without_classes_says_so(conn, sem):
    rail = study_page.rail(conn, sem, [], TODAY)
    assert [c["name"] for c in rail["study"]] == ["Biology"]
    assert [c["name"] for c in rail["teach"]] == ["History 9A"]
    taught = rail["teach"][0]
    assert (taught["note"], taught["tone"]) == ("No timetable yet", "quiet")
    assert rail["study"][0]["note"] == ""  # classes and nothing to warn about or sit: the row is only its name


def test_a_taught_course_says_whether_its_next_lesson_has_a_plan(conn, sem):
    up.save_slot(conn, sem, "History 9A", {"weekday": 2, "start": "08:00", "end": "09:00", "kind": "lecture", "weeks": "all"})
    row = study_page.rail(conn, sem, [], TODAY)["teach"][0]
    assert row["note"] == "No plan yet" and row["tone"] == "warn" and row["when"]
