"""The views of one app swap in place, not as a whole new page (István 2026-12-27: "calendar switch from the sidebar should not
refresh all page"). Every page of an app marks its main with the same swap group (static/page_swap.js swaps between pages of one
group and loads any other page whole), so a view the group forgets would reload again."""

import re

from fastapi.testclient import TestClient

from src import main

GROUPS = {
    "calendar": ["/calendar/fourweek", "/calendar/plan", "/calendar/week"],
    "tasks": ["/tasks", "/tasks/board", "/habits"],
    "contacts": ["/contacts", "/contacts?view=org"],
    "finance": ["/finance/transactions", "/finance/accounts", "/finance/insights"],
    "notebook": ["/notebook", "/notebook/sources"],
    "settings": ["/settings", "/settings/general", "/settings/your-profile", "/settings/appearance", "/settings/notifications",
                 "/settings/storage", "/settings/data-maintenance", "/settings/logs"],
}


def _group(html: str) -> str | None:
    found = re.search(r'<main id="main-content"[^>]*\bdata-swap-group="([^"]+)"', html)
    return found.group(1) if found else None


def test_every_view_of_an_app_swaps_with_the_others(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setenv("CC_MODULES", "academic,finance,notebook")  # Purse and Curodemic (Sources) on
    with TestClient(main.create_app()) as client:
        for name, paths in GROUPS.items():
            for path in paths:
                page = client.get(path)
                assert page.status_code == 200, path
                assert _group(page.text) == name, path


def test_a_page_whose_scripts_do_not_draw_again_loads_whole(monkeypatch, tmp_path):
    """A Settings page with a script that binds only once (Library's book shelf) stays out of the group: a click to it loads it."""
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setenv("CC_MODULES", "library")
    with TestClient(main.create_app()) as client:
        page = client.get("/settings/library")
        assert page.status_code == 200
        assert _group(page.text) is None
