"""Settings > Web apps: each app under Curo's one address (D31), their links in the profile menu, switching one off, and each app's own view."""

from src import db, header_views, modules, web_apps
from src.plugins.curosound import lyrics as music_lyrics
from tests.test_music import client  # noqa: F401

ORIGIN = {"Origin": "http://testserver"}


def _post(client, key, what, **form):
    return client.post(f"/settings/web-apps/{key}/{what}", data=form, headers=ORIGIN, follow_redirects=False)


def _menu(client, on, key="sound"):
    return _post(client, key, "menu", **({"on": "1"} if on else {}))


def _active(client, on, key="sound"):
    return _post(client, key, "active", **({"on": "1"} if on else {}))


def test_every_app_opens_under_curos_one_address_with_everything_it_loads(monkeypatch, tmp_path):
    """D31: no host name per app; each page, its scripts, styles, pictures and manifest work under its path."""
    import json
    import re

    from fastapi.testclient import TestClient

    from src import main
    from src.routers.auth import _safe_next

    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "all.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setenv("CC_MODULES", ",".join(["library"] + [module for *_, module in web_apps.APPS]))
    with TestClient(main.create_app()) as client:
        _every_app_under_its_path(client, _safe_next, json, re)


def _every_app_under_its_path(client, _safe_next, json, re):
    keys = web_apps.shown_keys()
    assert keys == [key for key, *_ in web_apps.APPS]
    for key in keys:
        path = web_apps.path(key)
        page = client.get(path)
        assert page.status_code == 200, key
        assets = set(re.findall(r'(?:src|href)="(/static/[^"?#]+)', page.text))
        assert assets, key
        for asset in assets:
            assert client.get(asset).status_code == 200, (key, asset)
        manifest = re.search(r'rel="manifest" href="([^"?]+)', page.text)
        if manifest and manifest.group(1) != "/static/manifest.webmanifest":
            data = json.loads(client.get(manifest.group(1)).text)
            assert data["start_url"] == path and data["scope"] == path, key  # installed beside Curo, it keeps to its own pages
        assert _safe_next(path) == path  # signed out, the sign-in brings one back to the app's page
    assert client.get("/", headers={"Host": "sound.example.test"}, follow_redirects=False).status_code != 303
    page = client.get("/settings/web-apps/sound").text
    assert "Opens at /sound" in page and "/address" not in page
    assert "curo-ctl apps add" not in client.get("/settings/web-apps").text


def _profile_menu(client) -> str:
    """The profile menu only: the sidebar links Music to Sound's page whatever the menu shows."""
    page = client.get("/settings").text
    start = page.index('<cd-menu class="header-profile"')
    return page[start:page.index("</cd-menu>", start)]


def test_the_profile_menu_links_an_app_until_it_is_turned_off(client):
    assert 'href="/sound"' in _profile_menu(client)
    assert _menu(client, False).status_code == 303
    assert 'href="/sound"' not in _profile_menu(client)
    _menu(client, True)
    assert 'href="/sound"' in _profile_menu(client)


def test_saving_one_app_leaves_the_other_alone(client):
    _menu(client, False)
    assert 'href="/curotrack"' in _profile_menu(client) and 'href="/sound"' not in _profile_menu(client)


def test_a_deactivated_app_stops_answering(client):
    assert _active(client, False).status_code == 303
    assert client.get("/sound").status_code == 404
    assert client.post("/web-token/sound", headers={"Origin": "http://testserver"}).status_code == 404  # its page gets no token either
    assert client.get("/curotrack").status_code == 200
    assert 'href="/sound"' not in _profile_menu(client)
    assert "Turn on" in client.get("/settings/web-apps").text
    assert _post(client, "sound", "active", on="1", back="list").headers["location"] == "/settings/web-apps"
    assert client.get("/sound").status_code == 200
    assert 'href="/sound"' in _profile_menu(client)


def test_without_a_login_only_local_names_are_answered(client):
    assert client.get("/settings/web-apps", headers={"Host": "box.local"}).status_code == 200
    assert client.get("/settings/web-apps", headers={"Host": "anything.test"}).status_code == 421


def test_an_unknown_app_or_an_address_is_refused(client):
    assert _post(client, "sound", "address", address="music.example.test").status_code in (404, 405)
    assert _menu(client, True, "nope").status_code == 404
    assert client.get("/settings/web-apps/nope").status_code == 404


def test_each_app_has_a_page_under_apps_in_the_sidebar_order(client):
    apps = next(g for g in header_views.current_settings_groups() if g["name"] == "Plugins")["items"]
    urls = [u for _, u in apps]
    assert urls[0] == "/settings/plugins" and urls[-1] == "/settings/web-apps"  # the plugins first, the web addresses last
    assert urls.index("/settings/calendar") < urls.index("/settings/web-apps/plack") < urls.index("/settings/web-apps/sound") < urls.index("/settings/web-apps/curocast")
    assert "/settings/web-apps" not in [u for _, u in modules.settings_items()]
    apps_page = client.get("/settings/plugins").text
    assert 'href="/settings/web-apps/sound"' in apps_page and "Services beside Curo" not in apps_page
    for key, words in (("sound", ("Music folder", "Look for lyrics online", "Recognise songs by sound", "Curosound")),
                       ("plack", ("Online sources", "Reader", "Word lookups", "Ratings", "Curotrack")),
                       ("curocast", ("Feeds followed", "Articles kept", "Open Curocast"))):
        page = client.get(f"/settings/web-apps/{key}").text
        assert all(w in page for w in words), key
        assert "In the profile menu" in page and f'Opens at {web_apps.path(key)}' in page


def test_the_music_folder_and_lyrics_moved_to_sound(client, tmp_path):
    assert client.get("/settings/music", follow_redirects=False).headers["location"] == "/settings/web-apps/sound"
    plack = client.get("/settings/web-apps/plack").text
    assert "Music folder" not in plack and "Scan the music folder" not in plack
    _post(client, "sound", "lyrics-online", on="1")
    with db.connect(tmp_path / "c.sqlite") as conn:
        assert music_lyrics.online(conn)
    _post(client, "sound", "lyrics-online")
    with db.connect(tmp_path / "c.sqlite") as conn:
        assert not music_lyrics.online(conn)
    back = client.post("/settings/library/sources/acoustid", data={"on": "1", "back": "/settings/web-apps/sound"}, headers=ORIGIN, follow_redirects=False)
    assert back.headers["location"] == "/settings/web-apps/sound"
    elsewhere = client.post("/settings/library/sources/acoustid", data={"on": "1", "back": "https://evil.test/"}, headers=ORIGIN, follow_redirects=False)
    assert elsewhere.headers["location"] == "/settings/web-apps/plack?view=find"
