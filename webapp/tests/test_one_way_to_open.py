"""WI-2 (audit 2, 2026-12-27): one object opens one way. A link typed or followed to a task or an event lands on its list with the
window open over it (?open=), as the list and Home open it; the bare page with no header is gone. A window's own request is answered."""
from __future__ import annotations

from starlette.requests import Request

from src.routers import calendar as calendar_router
from src.routers import tasks as tasks_router
from tests.test_detail_modals import _seed_task, conn  # noqa: F401  (the shared database fixture)


def _req(path, navigate, query=""):
    headers = [(b"sec-fetch-mode", b"navigate")] if navigate else []
    return Request({"type": "http", "method": "GET", "path": path, "headers": headers, "query_string": query.encode(),
                    "scheme": "http", "server": ("testserver", 80), "root_path": ""})


def test_a_followed_link_to_a_task_opens_the_list_with_its_window(conn):
    _seed_task(conn, "t1")
    resp = tasks_router.task_detail("t1", _req("/tasks/t1", True), conn=conn)
    assert resp.status_code == 303 and resp.headers["location"] == "/tasks?open=%2Ftasks%2Ft1"


def test_the_window_itself_still_gets_the_task(conn):
    _seed_task(conn, "t1", title="Pay rent")
    resp = tasks_router.task_detail("t1", _req("/tasks/t1", False), conn=conn)
    assert resp.status_code == 200 and "Pay rent" in resp.body.decode()


def test_a_followed_link_to_an_event_keeps_its_occurrence(conn):
    resp = calendar_router.event_detail("e1", _req("/events/e1", True, "occurrence_date=2026-09-01"), occurrence_date="2026-09-01", conn=conn)
    assert resp.status_code == 303 and resp.headers["location"] == "/calendar?open=%2Fevents%2Fe1%3Foccurrence_date%3D2026-09-01"


def test_the_calendar_root_passes_the_window_on(conn):
    resp = calendar_router.calendar_root_redirect(open="/events/e1", conn=conn)
    assert resp.headers["location"].endswith("?open=%2Fevents%2Fe1")
