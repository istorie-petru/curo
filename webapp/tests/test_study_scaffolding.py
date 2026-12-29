"""University module scaffolding: pasted-list parser, versioned JSON format, module tables and the module framework."""


import pytest
from starlette.requests import Request

from src import db, header_views, modules, study_format, study_lists
from src.plugins.curodemic import university


def _request(path="/"):
    return Request({"type": "http", "method": "GET", "path": path, "query_string": b"", "scheme": "http",
                    "server": ("testserver", 80), "root_path": "", "headers": []})


# ---- pasted list ----

def test_numbers_dots_and_stars():
    themes = study_lists.parse_themes("1. Cell structure ***\n2) Membranes\n3 Transport *\n")
    assert [(t.number, t.title, t.importance) for t in themes] == [(1, "Cell structure", 3), (2, "Membranes", 0), (3, "Transport", 1)]


def test_lines_without_a_number_continue_the_count():
    themes = study_lists.parse_themes("5. Start\nOsmosis\n\n  Diffusion **  \n")
    assert [(t.number, t.title, t.importance) for t in themes] == [(5, "Start", 0), (6, "Osmosis", 0), (7, "Diffusion", 2)]


def test_a_list_without_numbers_starts_at_one():
    assert [t.number for t in study_lists.parse_themes("A\nB\nC")] == [1, 2, 3]


def test_stars_are_capped_and_empty_lines_dropped():
    themes = study_lists.parse_themes("1. Big *****\n2.\n***\n")
    assert [(t.title, t.importance) for t in themes] == [("Big", 3)]


def test_digits_inside_a_title_are_kept():
    assert study_lists.parse_themes("2. Vitamin B12 and DNA 101")[0].title == "Vitamin B12 and DNA 101"
    assert study_lists.parse_themes("3D printing")[0].title == "3D printing"
    assert study_lists.parse_themes("")  == []


# ---- JSON format ----

DISCIPLINE = {"name": "Biology", "color": "green", "teachers": ["Dr Ionescu"],
              "timetable": [{"weekday": 0, "start": "10:00", "end": "12:00", "room": "A2", "weeks": "odd"}],
              "themes": [{"number": 1, "title": "Cells", "importance": 2}], "exams": [{"title": "Final", "date": "2027-01-20", "weight": 60}],
              "readings": [{"title": "Cell Biology", "author": "Alberts"}]}


def test_a_discipline_round_trips():
    kind, data = study_format.load(study_format.dump("discipline", DISCIPLINE))
    assert kind == "discipline" and data["name"] == "Biology" and data["timetable"][0]["weeks"] == "odd" and data["exams"][0]["weight"] == 60
    assert study_format.load(study_format.dump("discipline", data)) == (kind, data)


def test_a_semester_round_trips():
    kind, data = study_format.load(study_format.dump("semester", {"name": "Autumn", "start_date": "2026-10-01", "disciplines": [DISCIPLINE]}))
    assert kind == "semester" and data["disciplines"][0]["name"] == "Biology"


def test_the_file_carries_its_format_and_version():
    import json

    doc = json.loads(study_format.dump("discipline", DISCIPLINE))
    assert (doc["format"], doc["version"], doc["kind"]) == ("curodav.university", 1, "discipline")


@pytest.mark.parametrize("text, message", [
    ("not json", "valid JSON"),
    ('{"format": "other", "version": 1}', "not a curodav.university"),
    ('{"format": "curodav.university", "version": 2, "kind": "discipline", "data": {}}', "up to version 1"),
    ('{"format": "curodav.university", "version": 1, "kind": "mystery", "data": {}}', "kind must be"),
    ('{"format": "curodav.university", "version": 1, "kind": "discipline", "data": {}}', "name is required"),
    ('{"format": "curodav.university", "version": 1, "kind": "discipline", "data": {"name": "B", "timetable": [{"weekday": 9, "start": "1", "end": "2"}]}}', "weekday"),
    ('{"format": "curodav.university", "version": 1, "kind": "discipline", "data": {"name": "B", "exams": [{"title": "E", "weight": 200}]}}', "percentage"),
    ('{"format": "curodav.university", "version": 1, "kind": "discipline", "data": {"name": "B", "themes": [{"title": "T", "importance": 7}]}}', "0 to 3"),
])
def test_a_bad_file_is_refused_with_a_reason(text, message):
    with pytest.raises(study_format.FormatError, match=message):
        study_format.load(text)


def test_an_older_version_is_upgraded(monkeypatch):
    monkeypatch.setattr(study_format, "VERSION", 2)
    monkeypatch.setitem(study_format.UPGRADES, 1, lambda data: {**data, "name": data["name"] + " (upgraded)"})
    kind, data = study_format.load('{"format": "curodav.university", "version": 1, "kind": "discipline", "data": {"name": "Bio"}}')
    assert data["name"] == "Bio (upgraded)"


# ---- module tables ----


# ---- module framework ----

def test_the_university_module_is_registered_but_off_by_default(monkeypatch):
    monkeypatch.delenv("CC_MODULES", raising=False)
    assert "academic" in modules.MODULES and not modules.is_enabled("academic")
    assert modules.settings_items() == []
    assert all(label != "Academic" for _, label in [(u, t) for t, u in header_views.current_settings_groups()[3]["items"]])


def test_turning_the_module_on_adds_its_settings_entry_and_page(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_MODULES", "academic")
    assert ("Academic", "/settings/academic") in header_views.current_settings_groups()[2]["items"]
    with db.connect(tmp_path / "c.sqlite") as conn:
        assert "No period yet" in university.university_settings(_request("/settings/academic"), conn=conn).body.decode()


def test_the_settings_page_is_not_found_while_the_module_is_off(monkeypatch, tmp_path):
    from fastapi import HTTPException

    monkeypatch.delenv("CC_MODULES", raising=False)
    with pytest.raises(HTTPException) as exc:
        university._enabled()
    assert exc.value.status_code == 404
    assert any(d.dependency is university._enabled for d in university.router.dependencies)


# ---- turning a module on in Settings ----

def _legacy_exams(conn):
    """Puts a database back where it was before migrations 33 and 35: an exam table without the evaluation link and notes."""
    conn.execute("DROP TABLE university_milestones")
    conn.execute("CREATE TABLE university_exams (task_uid TEXT PRIMARY KEY, event_uid TEXT NOT NULL, semester_uid TEXT NOT NULL, discipline_tag TEXT NOT NULL, weight REAL)")
    conn.execute("ALTER TABLE university_semesters DROP COLUMN credits_target")
    conn.execute("DELETE FROM schema_migrations WHERE number IN (33, 35)")


