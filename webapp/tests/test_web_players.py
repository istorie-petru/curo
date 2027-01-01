"""Library and Movies (Curoread, Curofinn) inside Tracker's page since Curo 7 (MG-9): their addresses, the one +, the profile menu,
and the collections the phones still keep per part."""

from __future__ import annotations

import re

from tests.test_web_plack import ORIGIN, client  # noqa: F401  (the same app, library and videos)


def _marked(page: str) -> list[str]:
    """The apps the profile menu marks as the one you are in."""
    return [re.sub(r"<[^>]+>", "", m).strip() for m in re.findall(r'role="menuitem" href="[^"]*" aria-current="page">(.*?)</a>', page, re.S)]


def test_library_and_movies_live_in_trackers_page(client):  # noqa: F811
    """MG-9 (István 2026-12-31, "Tracker takes them in"): one page; Library's and Movies' addresses lead to it, an asked entry along,
    and the page names the parts that are on, so their entries read and play there."""
    html = {"accept": "text/html"}
    for old in ("/curoread", "/curofinn", "/library", "/movies"):
        got = client.get(old, headers=html, follow_redirects=False)
        assert got.status_code in (301, 302, 307, 308) and got.headers["location"].startswith("/curotrack"), old
    got = client.get("/curoread?open=abc", headers=html, follow_redirects=False)
    assert got.headers["location"] == "/curotrack?open=abc"
    page = client.get("/curotrack", headers=html).text
    assert re.search(r'data-parts="[^"]*read', page) and re.search(r'data-parts="[^"]*finn', page)
    assert "players.js" not in page and "data-part=" not in page and 'href="#/browse"' in page


def test_the_profile_menu_marks_tracker_alone(client):  # noqa: F811
    """Library and Movies have no menu link of their own any more (MG-9); Tracker's page marks Tracker."""
    page = client.get("/curotrack").text
    assert _marked(page) == ["Tracker"]
    links = re.findall(r'class="action-menu-item" role="menuitem" href="([^"]+)"', page)
    assert "/curoread" not in links and "/curofinn" not in links
    assert _marked(client.get("/").text) == ["Curodesk"]


def test_add_takes_every_kind_of_file(client):  # noqa: F811
    """The one + of Tracker's page takes books and films alike (István 2026-12-27: it says what the page holds)."""
    m = re.search(r'data-plk-add data-accept="([^"]*)" title="([^"]*)"', client.get("/curotrack").text)
    accept, name = set(m.group(1).split(",")), m.group(2)
    assert name == "Add to Tracker"
    assert {".epub", ".pdf", ".cbz", ".mp4", ".mkv", ".webm"} <= accept


def test_the_profile_menu_is_homes_in_every_app(client):  # noqa: F811
    """István 2026-12-26: the same menu on every page (only the marked app differs); an app's settings sit in its own sidebar."""
    for path in ("/", "/curotrack", "/sound"):
        page = client.get(path).text
        rows = re.findall(r'class="action-menu-item" role="menuitem" href="([^"]+)">', page)
        assert rows[:3] == ["/settings", "/settings/logs", "/settings/backups"], path
        assert "#/settings" not in rows, path
        if path != "/":
            assert 'href="#/settings" data-nav="settings"' in page, path

def test_a_players_collection_is_its_own_and_stays_where_it_was_made(client):  # noqa: F811
    made = client.post("/api/v1/media/collections", json={"name": "Summer shelf", "part": "read"}, headers=ORIGIN).json()["uid"]
    track = client.post("/api/v1/media/collections", json={"name": "Ranked"}, headers=ORIGIN).json()["uid"]
    parts = {c["uid"]: c["part"] for c in client.get("/api/v1/media/library").json()["collections"]}
    assert parts[made] == "read" and parts[track] == ""
    assert client.patch(f"/api/v1/media/collections/{made}", json={"part": "finn"}, headers=ORIGIN).status_code == 422
    assert client.post("/api/v1/media/collections", json={"name": "X", "part": "elsewhere"}, headers=ORIGIN).status_code == 422
    assert client.patch(f"/api/v1/media/collections/{made}", json={"name": "Winter shelf"}, headers=ORIGIN).status_code == 200
    kept = next(c for c in client.get("/api/v1/media/library").json()["collections"] if c["uid"] == made)
    assert kept["name"] == "Winter shelf" and kept["part"] == "read"


