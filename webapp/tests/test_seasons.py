"""Seasons of a series or an anime (István 2026-12-31): each season tracked and rated on its own, the show's line worked out from
them, AniList's season entries joined into one show, the API, the connector and plack_import."""

from __future__ import annotations

from src import api_library, db
from src.plugins.curotrack import media_db, plack_care, plack_import, seasons
from tests.test_api_access import _bearer, _conn, _personal_token, app_client  # noqa: F401
from tests.test_mcp_secretary_and_more import _call


def _add(conn, **entry):
    return api_library.save_entry(conn, entry=entry, allow_duplicate=True)["uid"]


def _links(conn, links):
    """AniList's answer about links, as the worker keeps it (seasons_links.check)."""
    import json

    conn.executemany("INSERT OR REPLACE INTO track_anilist_links (anilist_id, links_json, checked_at) VALUES (?, ?, '2026-12-31')",
                     [(i, json.dumps(v)) for i, v in links.items()])
    conn.commit()


def _show(conn, uid):
    return db.get_citation_raw(conn, uid)


def test_the_shows_line_follows_its_seasons(app_client):
    with _conn(app_client) as conn:
        uid = _add(conn, type="anime", title="Oshi no Ko")
        one = seasons.save(conn, uid, {"episodes": 11, "status": "finished", "rating": 4, "finished_on": "2023-04"})["uid"]
        seasons.save(conn, uid, {"episodes": 13, "progress": 4, "status": "current", "rating": 3, "started_on": "2024-07"})
        got = seasons.shown(conn, uid)
        assert [(s["number"], s["label"], s["progress"], s["status"]) for s in got] == [(1, "Season 1", 11, "finished"), (2, "Season 2", 4, "current")]
        show = _show(conn, uid)
        assert (show["status"], show["progress"], show["progress_total"], show["season"]) == ("current", 15, 24, 2)
        assert show["score"] == 70  # the mean of 4 and 3 stars (80 and 60)
        assert show["started_on"] and show["finished_on"] == ""
        # Finishing every season finishes the show, with its last finish date.
        seasons.save(conn, uid, {"status": "finished", "finished_on": "2025-01-02"}, got[1]["uid"])
        show = _show(conn, uid)
        assert (show["status"], show["progress"], show["finished_on"]) == ("finished", 24, "2025-01-02")
        # A season seen and one still to see: still watching the show (István 2026-12-31); a season on hold puts it on hold.
        seasons.save(conn, uid, {"status": "planned", "progress": 0}, got[1]["uid"])
        assert _show(conn, uid)["status"] == "current"
        seasons.save(conn, uid, {"status": "paused"}, got[1]["uid"])
        assert _show(conn, uid)["status"] == "paused"
        assert seasons.remove(conn, uid, one)["seasons"][0]["number"] == 1  # the seasons after it move up (audit 2026-12-31)


def test_a_rating_given_to_the_show_stays_until_taken_away(app_client):
    with _conn(app_client) as conn:
        uid = _add(conn, type="tv", title="Suits")
        seasons.save(conn, uid, {"rating": 4})
        api_library.set_tracking(conn, uid=uid, rating=2)
        seasons.save(conn, uid, {"rating": 5})
        assert _show(conn, uid)["score"] == 40  # set by hand: the seasons leave it
        api_library.set_tracking(conn, uid=uid, rating=0)
        assert _show(conn, uid)["score"] == 90  # taken away: the seasons' mean again


def test_finished_picked_for_the_show_finishes_its_seasons(app_client):
    with _conn(app_client) as conn:
        uid = _add(conn, type="anime", title="Spy x Family")
        seasons.save(conn, uid, {"episodes": 12, "progress": 3, "status": "current"})
        seasons.save(conn, uid, {"episodes": 13, "status": "dropped"})
        api_library.set_tracking(conn, uid=uid, status="finished")
        assert [(s["status"], s["progress"]) for s in seasons.shown(conn, uid)] == [("finished", 12), ("dropped", 0)]


def test_only_a_series_or_an_anime_has_seasons(app_client):
    with _conn(app_client) as conn:
        book = _add(conn, type="book", title="Dune")
        try:
            seasons.save(conn, book, {"episodes": 3})
        except Exception as exc:
            assert "series or an anime" in str(exc)
        else:
            raise AssertionError("a book took a season")


def test_anilist_seasons_join_into_one_show_oldest_first(app_client):
    with _conn(app_client) as conn:
        first = _add(conn, type="anime", title="Haikyu!!", year="2014", url="https://anilist.co/anime/20464")
        api_library.set_tracking(conn, uid=first, status="finished", progress_total=25, rating=4, fill_dates=False)
        top2 = _add(conn, type="anime", title="Haikyu!! To the Top Part 2", year="2020", url="https://anilist.co/anime/113538")
        second = _add(conn, type="anime", title="Haikyu!! 2nd Season", year="2015", url="https://anilist.co/anime/20992")
        api_library.set_tracking(conn, uid=second, status="finished", progress_total=25, rating=5, fill_dates=False)
        top = _add(conn, type="anime", title="Haikyu!! To the Top", year="2020", url="https://anilist.co/anime/106625")
        api_library.set_tracking(conn, uid=top, status="current", progress=5, progress_total=13, fill_dates=False)
        film = _add(conn, type="anime", title="Haikyu!! The Dumpster Battle", year="2024", url="https://anilist.co/anime/153658")
        api_library.set_tracking(conn, uid=film, status="finished", progress_total=1, rating=3, fill_dates=False)
        movie = _add(conn, type="film", title="Haikyu!! The Movie: Battle of Concepts", year="2017")
        other = _add(conn, type="anime", title="Haikyuu fan cut", year="2020")
        # AniList's links (seasons_links): 2nd Season follows the first; To the Top follows Karasuno (not held) and Part 2 follows it;
        # the Dumpster Battle is a sequel of Part 2. "To the Top" and the film share no season mark, so only the links group them.
        _links(conn, {20464: [(20992, "SEQUEL")], 20992: [(20464, "PREQUEL"), (21698, "SEQUEL")], 106625: [(21698, "PREQUEL"), (113538, "SEQUEL")],
                      113538: [(106625, "PREQUEL"), (153658, "SEQUEL")], 153658: [(113538, "PREQUEL")]})

        db.set_cover(conn, second, b"RIFF0000WEBPVP8 cover", "custom")
        groups = seasons.suggestions(conn)
        assert [g["show"]["uid"] for g in groups] == [first]
        # The films come as films (István 2026-12-31: inside the show, as specials); the other title is left out.
        assert [(s["uid"], s["kind"]) for s in groups[0]["seasons"]] == [
            (second, "season"), (top, "season"), (top2, "season"), (movie, "film"), (film, "film")]

        got = seasons.join(conn, first, [top2, top, second, film, movie])
        assert got["joined"] == 5
        assert [(s["kind"], s["number"], s["label"], s["status"], s["rating"]) for s in got["seasons"]] == [
            ("season", 1, "Season 1", "finished", 4), ("season", 2, "Season 2", "finished", 5), ("season", 3, "To the Top", "current", None),
            ("season", 4, "To the Top Part 2", "", None), ("film", 0, "The Movie: Battle of Concepts", "", None), ("film", 0, "The Dumpster Battle", "finished", 3)]
        for gone in (top2, top, second, film, movie):
            assert _show(conn, gone) is None
        assert _show(conn, other)
        show = _show(conn, first)  # the films keep their own line: not in the show's episodes, status or rating
        assert (show["status"], show["progress"], show["season"], show["score"]) == ("current", 55, 3, 90)
        assert seasons.suggestions(conn) == []
        assert seasons.now_all(conn)[first] == {"count": 4, "number": 3, "label": "To the Top", "progress": 5, "episodes": 13}

        # One Undo puts the entries back with their tracking, and the show as it was.
        plack_care.undo(conn, got["change"])
        assert seasons.rows(conn, first) == []
        back = _show(conn, second)
        assert (back["title"], back["status"], back["progress_total"], back["score"]) == ("Haikyu!! 2nd Season", "finished", 25, 100)
        assert _show(conn, top)["progress"] == 5 and _show(conn, top2) is not None
        assert _show(conn, film)["score"] == 60 and _show(conn, movie)["type"] == "film"
        assert media_db.cover_path(conn, second) is not None  # its cover file was kept for the Undo
        assert (_show(conn, first)["status"], _show(conn, first)["score"]) == ("finished", 80)
        assert [g["show"]["uid"] for g in seasons.suggestions(conn)] == [first]
        # A film added by hand gets number 0 and one episode, and leaves the show's line as it was.
        added = seasons.save(conn, other, {"kind": "film", "name": "Talent and Sense", "status": "finished", "rating": 1})
        assert [(s["kind"], s["number"], s["episodes"]) for s in added["seasons"]] == [("film", 0, 1)]
        assert _show(conn, other)["status"] == "" and seasons.now_all(conn).get(other) is None


def test_an_import_of_a_joined_season_tracks_that_season(app_client):
    with _conn(app_client) as conn:
        first = _add(conn, type="anime", title="Jujutsu Kaisen", year="2020", url="https://anilist.co/anime/113415")
        second = _add(conn, type="anime", title="Jujutsu Kaisen Season 2", year="2023", url="https://anilist.co/anime/145064")
        seasons.join(conn, first, [second])
        got = plack_import.run(conn, [{"type": "anime", "title": "Jujutsu Kaisen Season 2", "url": "https://anilist.co/anime/145064/",
                                       "status": "finished", "progress": 23, "progress_total": 23, "rating": 4.5}])
        assert got["added"] == 0 and got["items"][0]["uid"] == first
        s2 = seasons.shown(conn, first)[1]
        assert (s2["status"], s2["progress"], s2["episodes"], s2["finished_on"]) == ("finished", 23, 23, "")  # no invented date
        assert _show(conn, first)["title"] == "Jujutsu Kaisen"
        # Seasons given with a show, matched by number.
        plack_import.run(conn, [{"type": "anime", "title": "Jujutsu Kaisen", "url": "https://anilist.co/anime/113415",
                                 "seasons": [{"number": 1, "status": "finished", "episodes": 24}, {"number": 3, "name": "The Culling Game", "status": "planned"}]}])
        assert [(s["number"], s["label"], s["status"]) for s in seasons.shown(conn, first)] == [
            (1, "Season 1", "finished"), (2, "Season 2", "finished"), (3, "The Culling Game", "planned")]


def test_the_api_adds_changes_and_joins_seasons(app_client):
    h = _bearer(_personal_token(app_client, "read:media write:media")[1])
    with _conn(app_client) as conn:
        uid = _add(conn, type="tv", title="House")
        other = _add(conn, type="tv", title="House Season 2")
    base = f"/api/v1/media/items/{uid}"
    made = app_client.post(base + "/seasons", json={"episodes": 22, "status": "finished", "rating": 4}, headers=h)
    assert made.status_code == 201, made.text
    body = made.json()
    assert body["status"] == "finished" and body["rating"]["overall"] == 4 and body["seasons"][0]["progress"] == 22
    season = body["seasons"][0]["uid"]
    changed = app_client.patch(f"{base}/seasons/{season}", json={"name": "Pilot year"}, headers=h).json()
    assert changed["seasons"][0]["label"] == "Pilot year"
    assert app_client.get(base, headers=h).json()["seasons"][0]["name"] == "Pilot year"
    assert app_client.get("/api/v1/media/seasons/joinable", headers=h).json()["groups"][0]["seasons"][0]["uid"] == other
    joined = app_client.post(base + "/join", json={"uids": [other]}, headers=h).json()
    assert joined["joined"] == 1 and [s["number"] for s in joined["seasons"]] == [1, 2]
    gone = app_client.delete(f"{base}/seasons/{season}", headers=h).json()
    assert len(gone["seasons"]) == 1
    assert app_client.patch(f"{base}/seasons/nope", json={"progress": 1}, headers=h).status_code == 404


def test_the_connector_tracks_a_season_and_lists_them(app_client):
    with _conn(app_client) as conn:
        uid = _add(conn, type="anime", title="Mushoku Tensei")
        _call(conn, "plack_set_season", {"uid": uid, "number": 1, "episodes": 11, "status": "finished", "rating": 4}, "write:library read:library")
        _call(conn, "plack_set_season", {"uid": uid, "number": 1, "progress": 10}, "write:library read:library")
        item = _call(conn, "get_plack_item", {"uid": uid}, "read:notes read:library")["structuredContent"]
        assert [(s["number"], s["progress"], s["status"]) for s in item["seasons"]] == [(1, 10, "finished")]
