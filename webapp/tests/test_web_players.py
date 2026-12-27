"""Curotrack's players (Curoread, Curofinn, Curogame; István 2026-12-26): their own pages and sidebars, their own collections,
and the profile menu marking the app you are in."""

from __future__ import annotations

import re

from tests.test_web_plack import ORIGIN, client  # noqa: F401  (the same app, library and videos)


def _marked(page: str) -> list[str]:
    """The apps the profile menu marks as the one you are in."""
    return [re.sub(r"<[^>]+>", "", m).strip() for m in re.findall(r'role="menuitem" href="[^"]*" aria-current="page">(.*?)</a>', page, re.S)]


def test_a_player_has_home_browse_and_its_collections_not_tracking(client):  # noqa: F811
    page = client.get("/curoread").text
    assert 'href="#/browse"' in page and "plack/players.js" in page and "plack/players.css" in page
    assert 'href="#/tracking"' not in page and 'href="#/genres"' not in page
    track = client.get("/curotrack").text
    assert "players.js" not in track  # the old Tracking address leads Home now (plack.js, render)


def test_the_profile_menu_marks_the_player_you_are_in(client):  # noqa: F811
    """Curoread and Curofinn borrow Curotrack's page; the menu still marks themselves."""
    for path, name in (("/curoread", "Curoread"), ("/curofinn", "Curofinn"), ("/curogame", "Curogame"), ("/curotrack", "Curotrack")):
        page = client.get(path).text
        assert _marked(page) == [name], path
    assert _marked(client.get("/").text) == ["Curo"]


def test_add_fits_its_part_in_name_and_files(client):  # noqa: F811
    """István 2026-12-27: the + says what the part holds and takes only its files; Curotrack takes every kind."""
    def add(path):
        m = re.search(r'data-plk-add data-accept="([^"]*)" title="([^"]*)"', client.get(path).text)
        return set(m.group(1).split(",")), m.group(2)
    read, read_name = add("/curoread")
    finn, finn_name = add("/curofinn")
    track, track_name = add("/curotrack")
    assert read_name == "Add a book" and finn_name == "Add a film or series" and track_name == "Add to Curotrack"
    assert {".epub", ".pdf", ".cbz"} <= read and not read & {".mp4", ".mkv"}
    assert {".mp4", ".mkv", ".webm"} <= finn and not finn & {".epub", ".pdf"}
    assert read | finn <= track


def test_the_profile_menu_is_homes_in_every_app(client):  # noqa: F811
    """István 2026-12-26: the same menu on every page (only the marked app differs); an app's settings sit in its own sidebar."""
    for path in ("/", "/curoread", "/curofinn", "/curotrack", "/sound"):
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


def test_migration_193_moves_old_collections_to_their_player_safely_twice(tmp_path):
    import json
    import sqlite3

    from src import migrations_library

    conn = sqlite3.connect(tmp_path / "m.sqlite")
    migrations_library.plack_collections(conn)
    conn.execute("CREATE TABLE citations (uid TEXT PRIMARY KEY, type TEXT)")
    conn.executemany("INSERT INTO citations VALUES (?, ?)", [("b1", "book"), ("m1", "manga"), ("f1", "film"), ("a1", "article-journal")])
    made = {"books": ["b1", "m1"], "mixed": ["b1", "f1"], "films": ["f1"], "articles": ["a1"], "empty": []}
    for name, entries in made.items():
        conn.execute("INSERT INTO plack_collections (uid, name, created_at, updated_at) VALUES (?, ?, '', '')", (name, name))
        conn.executemany("INSERT INTO plack_collection_entries VALUES (?, ?, ?)", [(name, e, n) for n, e in enumerate(entries)])
    conn.execute("INSERT INTO plack_collections (uid, name, rules_json, created_at, updated_at) VALUES ('shows', 'Shows', ?, '', '')", (json.dumps({"view": "shows"}),))
    conn.execute("INSERT INTO plack_collections (uid, name, rules_json, created_at, updated_at) VALUES ('top', 'Top', ?, '', '')", (json.dumps({"order": "rating"}),))
    for _ in range(2):
        migrations_library.plack_collection_icons(conn)
        migrations_library.plack_collection_parts(conn)
    parts = dict(conn.execute("SELECT uid, part FROM plack_collections"))
    assert parts == {"books": "read", "mixed": "", "films": "finn", "articles": "", "empty": "", "shows": "finn", "top": ""}
