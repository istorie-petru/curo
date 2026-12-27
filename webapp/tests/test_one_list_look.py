"""DL-2 and DL-3 (audit 2, 2026-12-27): one list look (rules K14): no lines between rows in Notebook and Habits, a row whose window is
open is the row's rounded tint (never a band over its title), and a phone's list title takes the width there is and ends in dots."""
from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src" / "static"


def _rule(css: str, selector: str) -> str:
    found = re.search(r"(?:^|\})\s*" + re.escape(selector) + r"\{([^}]*)\}", css, re.M)
    assert found, selector
    return found.group(1)


def test_notebook_and_habit_rows_have_no_lines_between_them():
    pages, style = (STATIC / "app_pages.css").read_text(), (STATIC / "style.css").read_text()
    assert "border-bottom" not in _rule(pages, ".nbp-row") and "border-radius" in _rule(pages, ".nbp-row")
    assert "border-bottom" not in _rule(style, ".habit-card")


def test_an_open_window_tints_its_whole_row():
    window = (STATIC / "ui" / "kit" / "window.js").read_text()
    assert 'a.closest(".contact-row-wrap, .kanban-card, tr, .sec-row, .habit-card")' in window


def test_a_phone_title_uses_the_width_and_ends_in_dots():
    pages, style = (STATIC / "app_pages.css").read_text(), (STATIC / "style.css").read_text()
    assert ".nbp-row-when{width:auto;}" in pages
    assert "display:block" in _rule(style, ".task-list .task-row-main .task-row-title")
