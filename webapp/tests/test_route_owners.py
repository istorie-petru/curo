"""Every route has an owner (law L1.5): a route a plugin's folder defines belongs to that plugin's pages (`plugins.PAGES`), its part
of the API (`plugins.API_PARTS`) or its settings (`plugins.SETTINGS`), so switching the plugin off reaches it. The routes that do not
yet are in route_owners_known.txt, which may only shrink; a line whose route is gone or owned fails too."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from src import main, plugins

KNOWN = Path(__file__).with_name("route_owners_known.txt")


@pytest.fixture()
def app(monkeypatch, tmp_path):
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files")}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("CC_MODULES", raising=False)
    made = main.create_app()
    with TestClient(made):
        yield made


def _routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif inner := getattr(route, "original_router", None) or getattr(route, "router", None):
            yield from _routes(inner.routes)


def _settings_paths() -> tuple[str, ...]:
    return tuple(path for pages in plugins.SETTINGS.values() for _label, path in pages)


def unowned(app) -> set[str]:
    settings = _settings_paths()
    out = set()
    for route in _routes(app.routes):
        module = route.endpoint.__module__
        if not module.startswith("src.plugins."):
            continue  # the shell's own routes
        path = route.path
        owner = plugins.api_owner(path) if path.startswith("/api/") else plugins.page_owner(path)
        if owner is None and not path.startswith(settings):
            out.add(f"{module} {path}")
    return out


def test_every_route_of_a_plugin_is_reached_by_its_switch(app):
    known = {line for line in KNOWN.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")}
    found = unowned(app)
    assert not found - known, "Add the route to its plugin's PAGES, API_PARTS or SETTINGS: " + "; ".join(sorted(found - known))
    assert not known - found, "Owned or gone now, take the line out of route_owners_known.txt: " + "; ".join(sorted(known - found))
