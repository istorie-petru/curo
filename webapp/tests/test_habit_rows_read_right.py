"""HB-1 (audit 2): a counted habit on Home shows its count, as its page counts it, not how often it repeats."""
from __future__ import annotations

from starlette.requests import Request

from src.deps import templates


def _row(x: dict) -> str:
    request = Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"", "scheme": "http",
                       "server": ("testserver", 80), "root_path": ""})
    page = templates.env.from_string('{% from "_sec_rows.html" import row %}{{ row(request, "habits", x) }}')
    return page.render(request=request, x=x)


BASE = {"uid": "h1", "title": "Drink water", "detail_url": "/habits/h1", "toggle_url": "/tasks/h1/completion/t/toggle",
        "plus_url": "/tasks/h1/completions", "recurrence_label": "Daily", "today": "2026-12-27", "next_value": 4}


def test_a_counted_habit_says_its_count():
    html = _row({**BASE, "is_quantity": True, "today_value": 3, "target": 8, "unit": "glasses"})
    assert "3/8 glasses" in html and ">Daily<" not in html


def test_a_plain_habit_says_how_often():
    assert "Daily" in _row({**BASE, "is_quantity": False})
