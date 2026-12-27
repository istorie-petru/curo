"""The one profile Curodav owns: its stored links, its pictures, who may read it and where it shows."""

from __future__ import annotations

import pytest

from src import db, user_profile
from tests.test_api_access import app_client  # noqa: F401
from tests.api_helpers import _h, _png, client  # noqa: F401

ART = "/api/v1/media/art"


def test_links_are_cleaned_and_scripts_refused(client):
    with db.connect(client.app.state.settings.db_path) as conn:
        _check_links(conn)


def _check_links(conn):
    user_profile.set_links(conn, [{"name": "", "url": "www.example.org/a"}, {"name": "", "url": ""}, {"name": "Mail", "url": "mailto:a@b.org"}])
    assert user_profile.links(conn) == [{"name": "example.org", "url": "https://www.example.org/a"}, {"name": "Mail", "url": "mailto:a@b.org"}]
    for bad in ("javascript:alert(1)", "javascript://%0aalert(1)", "has space.org", ""):
        with pytest.raises(ValueError):
            user_profile.set_links(conn, [{"name": "x", "url": bad}])
    assert len(user_profile.links(conn)) == 2


def test_profile_tells_the_theme_and_accent_and_health_tells_the_version(client):
    from src import deps, release

    assert client.get("/health").json() == {"status": "ok", "version": release.VERSION}
    token = _h(client, "read:media")
    mine = client.get("/api/v1/profile", headers=token).json()
    assert mine["theme"] == "fidelity" and mine["accent"].startswith("#") and len(mine["accent"]) == 7
    with db.connect(client.app.state.settings.db_path) as conn:
        db.set_app_meta(conn, deps.COLOR_THEME_KEY, "nord")
        db.set_app_meta(conn, deps.accent_meta_key("nord"), "custom:#AB12CD")
    assert {k: v for k, v in client.get("/api/v1/profile", headers=token).json().items() if k in ("theme", "accent")} == {"theme": "nord", "accent": "#ab12cd"}
    with db.connect(client.app.state.settings.db_path) as conn:
        db.set_app_meta(conn, deps.COLOR_THEME_KEY, "oled")
    assert client.get("/api/v1/profile", headers=token).json()["theme"] == "black"


def test_profile_tells_the_web_interface_language(client):
    from src import i18n
    token = _h(client, "read:media")
    assert client.get("/api/v1/profile", headers=token).json()["language"] == i18n.DEFAULT
    with db.connect(client.app.state.settings.db_path) as conn:
        db.set_app_meta(conn, i18n.INTERFACE_KEY, "ro")
    assert client.get("/api/v1/profile", headers=token).json()["language"] == "ro"
    assert "profile.language" in client.get("/api/v1/server", headers=token).json()["features"]


def test_every_app_token_reads_the_hubs_all_apps(client):
    """GET /api/v1/apps: the sidebar's All apps, for an app that runs on its own (Captures) to show the same panel."""
    groups = client.get("/api/v1/apps", headers=_h(client, "read:media")).json()["groups"]
    apps = [a for g in groups for a in g["apps"]]
    assert groups and all(g["title"] for g in groups)
    assert {"key": "dashboard", "name": "Home", "icon": "home", "href": "/"} in apps
    assert all(a["href"].startswith("/") for a in apps) and "spaces" not in {a["key"] for a in apps}
    assert client.get("/api/v1/apps").status_code == 401
