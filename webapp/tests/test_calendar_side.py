"""The Calendar's three views carry Academic's right panel (István 2026-12-27): the same width, drag edge, header button and fold."""

from datetime import date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient

from src import db, main

VIEWS = ("/calendar/fourweek", "/calendar/plan", "/calendar/week")


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    with TestClient(main.create_app()) as c:
        today = date.today()
        with db.connect(tmp_path / "c.sqlite") as conn:
            conn.execute("INSERT INTO events (uid, title, start_at, end_at, all_day) VALUES ('e1', 'Dentist', ?, ?, 0)",
                         (f"{today + timedelta(days=1)}T14:30", f"{today + timedelta(days=1)}T15:00"))
            conn.execute("INSERT INTO events (uid, title, start_at, end_at, all_day) VALUES ('old', 'Last week', ?, ?, 0)",
                         (f"{today - timedelta(days=3)}T09:00", f"{today - timedelta(days=3)}T10:00"))
            conn.execute("INSERT INTO tasks (uid, title, due_at) VALUES ('t1', 'Send the report', ?)", (str(today + timedelta(days=2)),))
            conn.commit()
        yield c


def test_every_view_has_academics_panel_with_its_button_and_drag_edge(client):
    for view in VIEWS:
        page = client.get(view).text
        assert 'data-rsb-toggle="calendar" data-rsb-overlay' in page, view
        assert 'class="project-calendar-layout cal-home' in page and 'data-rsb-handle="calendar"' in page, view
        assert "cal-rail cd-side" in page and "right_sidebar.js" in page, view
        assert "notebook-sidebar-toggle" not in page, view  # the old collapse button gave way to Academic's
        assert page.index("calendar-viewport") < page.index("cal-rail cd-side"), view  # the grid first, the panel on its right


def test_four_weeks_panel_lists_what_is_soon_from_today_on(client):
    page = client.get("/calendar/fourweek").text
    side = page[page.index('id="calendar-side"'):]
    assert "Dentist" in side and "Send the report" in side and "Last week" not in side
    assert side.index("Dentist") < side.index("Send the report")



def test_each_view_has_a_month_to_jump_from_that_keeps_the_view(client):
    today = date.today()
    for view in VIEWS:
        page = client.get(view).text
        assert f'href="{view}?date_={today.isoformat()}" aria-current="date"' in page, view  # today, marked, opens this view there
        first_next = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        assert f'href="{view}?date_={first_next.isoformat()}" aria-label="Next month"' in page, view
    labelled = client.get("/calendar/week?label=Work").text
    assert f'/calendar/week?date_={today.isoformat()}&amp;label=Work' in labelled  # a filter picked stays on


def test_today_at_a_glance_counts_events_and_tasks_and_names_the_next(client, tmp_path):
    from src import clock

    today = date.today()
    with db.connect(tmp_path / "c.sqlite") as conn:
        conn.execute("INSERT INTO events (uid, title, start_at, end_at, all_day) VALUES ('later', 'Evening run', ?, ?, 0)",
                     (f"{today}T23:58", f"{today}T23:59"))
        conn.execute("INSERT INTO tasks (uid, title, due_at) VALUES ('due', 'Pay rent', ?)", (str(today),))
        conn.execute("INSERT INTO tasks (uid, title, due_at) VALUES ('late', 'Call back', ?)", (str(today - timedelta(days=2)),))
        conn.commit()
    clock.set_override(datetime.combine(today, time(12)).astimezone())  # noon, so 23:58 is still to come
    try:
        for view in VIEWS:
            page = client.get(view).text
            glance = page[page.index("cal-side-today"):]
            glance = glance[:glance.index("</section>")]
            assert "Evening run" in glance and "1 event" in glance and "1 task due" in glance and "1 overdue" in glance, view
        far = client.get(f"/calendar/week?date_={(today + timedelta(days=60)).isoformat()}").text  # today off screen: read on its own
        assert "Evening run" in far[far.index("cal-side-today"):]
    finally:
        clock.set_override(None)
