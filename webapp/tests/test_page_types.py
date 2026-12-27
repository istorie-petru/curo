"""Page types: Sections, Widget dashboard and Secretariat for Home, groups and labels."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from starlette.requests import Request

from src import clock, db
from src.routers import dashboard as dashboard_router
from src.routers import label_pages
from src.routers import secretariat_page


@pytest.fixture()
def conn(tmp_path):
    with db.connect(tmp_path / "cache.sqlite") as c:
        yield c


@pytest.fixture(autouse=True)
def pinned_clock(frozen_today):
    from datetime import date

    frozen_today(date(2026, 10, 7))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _request(path="/", query=b""):
    return Request({"type": "http", "method": "GET", "path": path, "query_string": query, "scheme": "http",
                    "server": ("testserver", 80), "root_path": "", "headers": []})


def _task(conn, uid, tags, due="2026-10-07"):
    db.upsert_task(conn, {"uid": uid, "title": f"Task {uid}", "description": "", "status": "active", "tags": tags,
                          "due_at": due, "created_at": _now()})


class TestStorage:
    def test_every_page_is_sections_whatever_the_old_flag(self, conn):
        db.upsert_label_config(conn, {"name": "Old", "has_dashboard": 1})
        db.upsert_label_config(conn, {"name": "Plain"})
        assert db.effective_label_config(conn, "Old")["page_type"] == "sections"
        assert db.effective_label_config(conn, "Plain")["page_type"] == "sections"

    def test_migration_sets_old_page_types_back_to_sections(self, conn):
        db.upsert_label_config(conn, {"name": "Gym"})
        conn.execute("UPDATE label_config SET page_type = 'dashboard' WHERE name = 'Gym'")
        db.ensure_group(conn, "Uni")
        conn.execute("UPDATE label_groups SET page_type = 'secretariat' WHERE name = 'Uni'")
        db.migrate_label_page_type(conn)
        assert db.get_label_config(conn, "Gym")["page_type"] == "sections"
        assert db.get_group(conn, "Uni")["page_type"] == "sections"

    def test_a_space_is_sections_and_the_other_page_types_are_gone(self, conn):
        db.ensure_group(conn, "Uni")
        assert db.get_group_page_type(conn, "Uni") == "sections"
        db.set_group_page_type(conn, "Uni", "secretariat")
        db.rename_group(conn, "Uni", "College")
        assert db.get_group_page_type(conn, "College") == "sections"
        assert list(db.page_types()) == ["sections"]


class TestPages:

    def test_home_secretariat_lists_everything(self, conn):
        _task(conn, "a", ["Gym"])
        _task(conn, "b", ["Work"])
        resp = dashboard_router.dashboard_view(_request(), conn=conn)
        body = resp.body.decode()
        assert resp.template.name == "secretariat.html"
        assert "Task a" in body and "Task b" in body

    @pytest.mark.parametrize("page_type", ["secretariat", "sections", "dashboard"])
    def test_group_page_is_the_overview_whatever_the_old_page_type(self, conn, page_type):
        db.set_group_members(conn, "Uni", [])
        db.upsert_label_config(conn, {"name": "Essay", "label_group": "Uni"})
        db.set_group_page_type(conn, "Uni", page_type)
        assert label_pages.group_page("Uni", _request("/groups/Uni"), conn=conn).template.name == "label_sections.html"

    @pytest.mark.parametrize("view, template", [("agenda", "secretariat.html"), ("board", "scope_board.html")])
    def test_group_and_home_views(self, conn, view, template):
        db.set_group_members(conn, "Uni", [])
        db.upsert_label_config(conn, {"name": "Essay", "label_group": "Uni"})
        query = f"view={view}".encode()
        assert label_pages.group_page("Uni", _request("/groups/Uni", query), conn=conn).template.name == template
        assert dashboard_router.dashboard_view(_request("/", query), conn=conn).template.name == template

    def test_group_sections_cover_the_member_labels_only(self, conn):
        db.upsert_label_config(conn, {"name": "Essay", "label_group": "Uni"})
        db.set_group_page_type(conn, "Uni", "secretariat")
        _task(conn, "in", ["Essay"])
        _task(conn, "out", ["Work"])
        body = label_pages.group_page("Uni", _request("/groups/Uni"), conn=conn).body.decode()
        assert "Task in" in body and "Task out" not in body


class TestSecretariatLayout:
    def _render(self, conn):
        return dashboard_router.dashboard_view(_request(), conn=conn).body.decode()

    def test_empty_sections_are_left_out_and_a_blank_page_says_so(self, conn, monkeypatch):
        monkeypatch.setattr("src.modules.is_enabled", lambda key: False)
        body = self._render(conn)
        assert "Events today" not in body and 'class="sec-section' not in body
        assert "A clean start." in body and 'action="/notebook"' not in body

    def test_a_blank_home_is_one_quiet_line(self, conn, monkeypatch):
        # HO-2 (audit 2): no buttons and no how-to; the header's + adds everything.
        monkeypatch.setattr("src.modules.is_enabled", lambda key: key == "notebook")
        body = self._render(conn)
        main = body[body.index("<main"):body.index("</main>")]
        assert "sec-actions" not in main and 'name="open_in" value="quick"' not in main

    def test_only_sections_with_content_appear(self, conn):
        _task(conn, "a", ["Gym"])
        body = self._render(conn)
        assert "Tasks due today" in body
        assert "Tasks due this week" not in body and "Events today" not in body

    def test_a_task_completed_just_now_stays_listed_as_done(self, conn):
        _task(conn, "a", ["Gym"])
        db.upsert_task(conn, {**db.get_task(conn, "a"), "status": "done", "completed_at": clock.now().isoformat()})
        body = self._render(conn)
        assert "Task a" in body and "sec-row is-done" in body

    def test_a_task_completed_long_ago_is_gone(self, conn):
        _task(conn, "a", ["Gym"])
        db.upsert_task(conn, {**db.get_task(conn, "a"), "status": "done"})
        conn.execute("UPDATE tasks SET completed_at = ? WHERE uid = 'a'",
                     ((clock.now() - timedelta(minutes=30)).isoformat(),))
        conn.commit()
        assert "Task a" not in self._render(conn)

    def test_rows_show_the_icon_and_the_date_but_no_label_pill(self, conn):
        _task(conn, "a", ["Gym"])
        body = self._render(conn)
        assert "label-pill-link" not in body and "pill-static" in body and 'data-start="' in body


class TestSmarterHome:
    """Home adapts (István 2026-12-26): "N more" goes to Tasks or Calendar, the hour shows (free time, rest), spaces show their people."""

    def _home(self, conn):
        return dashboard_router.dashboard_view(_request(), conn=conn).body.decode()

    def test_a_long_section_folds_into_n_more_that_goes_to_the_tasks_page(self, conn):
        for n in range(15):
            _task(conn, f"t{n:02}", ["Gym"])
        body = self._home(conn)
        assert 'href="/tasks?date_filter=today"' in body and "Task t14" not in body and "/home/list" not in body

    def test_free_time_offers_a_book_a_film_and_writing(self, conn, monkeypatch):
        monkeypatch.setattr("src.plugins.is_on", lambda key: True)
        monkeypatch.setattr("src.modules.is_enabled", lambda key: True)
        clock.set_override(datetime(2026, 10, 7, 12, 0).astimezone())  # noon on this machine's clock, whatever its time zone
        db.create_allocation(conn, "leisure", "2026-10-07", "11:00", "14:00")
        _task(conn, "a", ["Gym"])
        body = self._home(conn)
        assert "Free time until 14:00." in body
        assert 'href="/curoread"' in body and 'href="/curofinn"' in body and 'name="open_in" value="quick"' in body

    def test_a_space_view_shows_its_people_and_no_buttons(self, conn, monkeypatch):
        monkeypatch.setattr("src.plugins.is_on", lambda key: True)
        db.upsert_label_config(conn, {"name": "Family", "label_group": "Kin"})
        db.upsert_contact(conn, {"uid": "c1", "full_name": "Ana Pop", "tags": ["Family"]})
        conn.commit()
        body = secretariat_page.render(conn, _request("/groups/Kin"), scope_key=db.group_page_key("Kin"), title="Kin",
                                       icon_name="folder", icon_color=None, banner_ctx={}, page_url="/groups/Kin",
                                       space="Kin").body.decode()
        assert "People" in body and "Ana Pop" in body and "sec-actions-foot" not in body  # HO-3: no Add a task / Write a note under it
