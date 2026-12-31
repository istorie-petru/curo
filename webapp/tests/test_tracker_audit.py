"""The Tracker audit of 2026-12-31: ratings above the scale are refused instead of cut down, and the connector says the scale; a
re-import after a join invents no dates; Seasons to join groups by AniList's links, and by titles only when they read as a later
season; a dropped season with the next only planned is a dropped show."""

from __future__ import annotations

import json

import pytest

from src import api_library, db
from src.api_write import EditError
from src.plugins.curotrack import media, media_db, media_metadata, plack_import, seasons, seasons_links
from tests.test_api_access import _conn, app_client  # noqa: F401
from tests.test_mcp_secretary_and_more import _call


def _add(conn, **entry):
    return api_library.save_entry(conn, entry=entry, allow_duplicate=True)["uid"]


def _links(conn, links):
    conn.executemany("INSERT OR REPLACE INTO track_anilist_links (anilist_id, links_json, checked_at) VALUES (?, ?, '2026-12-31')",
                     [(i, json.dumps(v)) for i, v in links.items()])
    conn.commit()


def test_a_rating_above_the_scale_is_refused_never_cut_down(app_client):
    """Tracker starts on 5 stars: an AniList 9.4 became 5 stars without a word."""
    with _conn(app_client) as conn:
        uid = _add(conn, type="film", title="The Truman Show")
        with pytest.raises(EditError, match="above 5"):
            api_library.set_tracking(conn, uid=uid, rating=9.4)
        assert db.get_citation_raw(conn, uid)["score"] is None
        # Given on its own scale, it is read right whatever Tracker shows.
        api_library.set_tracking(conn, uid=uid, rating=9.4, rating_out_of=10)
        assert db.get_citation_raw(conn, uid)["score"] == 94
        api_library.set_tracking(conn, uid=uid, criteria={"Story": 85}, rating_out_of=100)
        assert list(media_db.citation_ratings(conn, uid).values()) == [85]
        with pytest.raises(EditError, match="criteria"):
            api_library.set_tracking(conn, uid=uid, criteria={"Story": 7})
        # An import fails that item and keeps the rest.
        got = plack_import.run(conn, [{"type": "film", "title": "Amadeus", "rating": 9}, {"type": "film", "title": "Heat", "rating": 4}])
        assert got["added"] == 1 and "above 5" in got["failed"][0]["why"]
        got = plack_import.run(conn, [{"type": "film", "title": "Amadeus", "rating": 9, "rating_out_of": 10}])
        assert db.get_citation_raw(conn, got["items"][0]["uid"])["score"] == 90
        # A season too.
        show = _add(conn, type="tv", title="House")
        with pytest.raises(EditError, match="above 5"):
            seasons.save(conn, show, {"rating": 8})
        assert seasons.save(conn, show, {"rating": 8, "rating_out_of": 10})["seasons"][0]["rating"] == 4
        # The web's own pickers stay lenient.
        assert media.from_scale(9, "stars5") == 100


def test_the_connector_says_the_rating_scale(app_client):
    with _conn(app_client) as conn:
        media_db.set_rating_scale(conn, "points10dec")
        info = _call(conn, "server_info", {}, "read:notes")["structuredContent"]
        assert info["rating_scale"] == {"key": "points10dec", "name": "10 points with decimals", "top": 10, "step": 0.1}


def test_a_reimport_after_a_join_invents_no_dates(app_client):
    """The show keeps its first season's AniList page: that row's Finished finished every season, dated today."""
    with _conn(app_client) as conn:
        rows = [{"type": "anime", "title": "Haikyu!!", "year": "2014", "url": "https://anilist.co/anime/20464", "status": "finished",
                 "progress": 25, "progress_total": 25},
                {"type": "anime", "title": "Haikyu!! To the Top", "year": "2020", "url": "https://anilist.co/anime/106625", "status": "current",
                 "progress": 6, "progress_total": 13}]
        first, top = (i["uid"] for i in plack_import.run(conn, rows)["items"])
        seasons.join(conn, first, [top])
        again = plack_import.run(conn, rows)
        assert again["added"] == 0 and {i["uid"] for i in again["items"]} == {first}
        got = seasons.shown(conn, first)
        assert [(s["label"], s["status"], s["progress"], s["started_on"], s["finished_on"]) for s in got] == [
            ("Season 1", "finished", 25, "", ""), ("To the Top", "current", 6, "", "")]
        # Only the first row, alone, still finishes nothing but its season.
        plack_import.run(conn, rows[:1])
        assert seasons.shown(conn, first)[1]["status"] == "current"
        # Finished picked for the show through the connector finishes its seasons undated.
        api_library.set_tracking(conn, uid=first, status="finished", fill_dates=False)
        assert [(s["status"], s["finished_on"]) for s in seasons.shown(conn, first)] == [("finished", ""), ("finished", "")]


def test_seasons_to_join_go_by_anilist_links_and_season_marks(app_client):
    with _conn(app_client) as conn:
        friends = _add(conn, type="tv", title="Friends")
        _add(conn, type="film", title="Friends with Benefits")
        house = _add(conn, type="tv", title="House")
        _add(conn, type="film", title="House of Gucci")
        lost = _add(conn, type="tv", title="Lost")
        _add(conn, type="tv", title="Lost in Space")
        suits2 = _add(conn, type="tv", title="Suits Season 2")
        suits = _add(conn, type="tv", title="Suits")
        movie = _add(conn, type="film", title="Friends: The Movie")
        aot = _add(conn, type="anime", title="Attack on Titan", url="https://anilist.co/anime/16498")
        aot_final = _add(conn, type="anime", title="Attack on Titan: The Final Season", url="https://anilist.co/anime/110277")
        spy = _add(conn, type="anime", title="Spy x Family", year="2022", url="https://anilist.co/anime/140960")
        code_white = _add(conn, type="anime", title="Spy x Family Code: White", year="2023", url="https://anilist.co/anime/158928")
        api_library.set_tracking(conn, uid=code_white, progress_total=1)
        spy2 = _add(conn, type="anime", title="Spy x Family Season 2", year="2023", url="https://anilist.co/anime/158927")
        # AniList says Season 2 follows Spy x Family and Code: White is a side story; "Spy x Family Mission" only shares the title.
        mission = _add(conn, type="anime", title="Spy x Family Season 9", year="2030", url="https://anilist.co/anime/999")
        _links(conn, {140960: [(158927, "SEQUEL"), (158928, "SIDE_STORY")], 158927: [(140960, "PREQUEL")], 158928: [(140960, "PARENT")], 999: []})
        groups = {g["show"]["uid"]: [s["uid"] for s in g["seasons"]] for g in seasons.suggestions(conn)}
        assert groups.pop(spy) == [spy2, code_white]  # by AniList's links, though "Code: White" has no season mark
        assert groups.pop(suits) == [suits2]
        assert groups.pop(friends) == [movie]
        # Attack on Titan is not answered by AniList yet: its colon subtitle reads as a later season.
        assert groups.pop(aot) == [aot_final]
        assert groups == {}  # not Lost <- Lost in Space, House <- House of Gucci, nor the title AniList says is unlinked
        assert lost and house and mission
        assert seasons_links.unchecked(conn) == [16498, 110277]


def test_anilist_links_chain_through_a_season_not_held_and_set_the_order(app_client):
    with _conn(app_client) as conn:
        top = _add(conn, type="anime", title="Haikyu!! To the Top", year="2020", url="https://anilist.co/anime/106625")
        first = _add(conn, type="anime", title="Haikyu!!", year="2014", url="https://anilist.co/anime/20464")
        second = _add(conn, type="anime", title="Haikyu!! 2nd Season", year="2015", url="https://anilist.co/anime/20992")
        _links(conn, {20464: [(20992, "SEQUEL")], 20992: [(20464, "PREQUEL"), (21698, "SEQUEL")], 106625: [(21698, "PREQUEL")]})
        (group,) = seasons.suggestions(conn)
        assert group["show"]["uid"] == first and [s["uid"] for s in group["seasons"]] == [second, top]
        got = seasons.join(conn, top, [first, second])  # joined into the later entry: still AniList's order
        assert [s["url"].rsplit("/", 1)[1] for s in got["seasons"]] == ["20464", "20992", "106625"]


def test_the_links_check_asks_anilist_once_per_id(app_client, monkeypatch):
    asked = []
    monkeypatch.setattr(media_metadata, "_anilist_ask", lambda body: asked.append(json.loads(body)["variables"]["ids"]) or {"data": {"Page": {"media": [
        {"id": 140960, "relations": {"edges": [{"relationType": "SEQUEL", "node": {"id": 158927, "type": "ANIME"}},
                                                {"relationType": "ADAPTATION", "node": {"id": 5, "type": "MANGA"}}]}}]}}})
    with _conn(app_client) as conn:
        _add(conn, type="anime", title="Spy x Family", url="https://anilist.co/anime/140960")
        _add(conn, type="anime", title="Something", url="https://anilist.co/anime/77")
        assert "2 AniList links" in seasons_links.check(conn)
        assert seasons_links.check(conn) == ""
        assert asked == [[77, 140960]]
        assert seasons_links.checked(conn) == {77: [], 140960: [(158927, "SEQUEL")]}


def test_a_dropped_season_with_the_next_only_planned_is_a_dropped_show(app_client):
    s = seasons._status
    assert s(["dropped", "planned"]) == "dropped"
    assert s(["finished", "planned"]) == "current"  # between seasons
    assert s(["finished", "dropped"]) == "dropped"
    assert s(["dropped", "finished"]) == "finished"  # the furthest season reached decides
    assert s(["finished", "finished"]) == "finished"
    assert s(["planned", "", "planned"]) == "planned"
    assert s(["finished", "paused", "planned"]) == "paused"
    assert s(["dropped", "current"]) == "current"
    with _conn(app_client) as conn:
        uid = _add(conn, type="anime", title="Spy x Family")
        seasons.save(conn, uid, {"episodes": 12, "progress": 4, "status": "dropped"})
        seasons.save(conn, uid, {"episodes": 12, "status": "planned"})
        assert db.get_citation_raw(conn, uid)["status"] == "dropped"


def test_counting_by_hand_moves_the_status_and_the_reading_log(app_client):
    """Gap 5: the web counts pages, chapters and episodes; the last one finishes, a first one starts, and reading by hand is logged."""
    from src.plugins.curotrack import plack_web
    with _conn(app_client) as conn:
        uid = _add(conn, type="manga", title="Vinland Saga")
        got = plack_web.track(conn, uid, {"progress_total": 3})
        assert got["status"] == "" and got["progress_total"] == 3
        got = plack_web.track(conn, uid, {"progress": 1})
        assert (got["status"], got["progress"]) == ("current", 1)
        assert media_db.progress_log(conn, uid)[0]["delta"] == 1
        got = plack_web.track(conn, uid, {"progress": 3})
        assert got["status"] == "finished"
        assert sum(r["delta"] for r in media_db.progress_log(conn, uid)) == 3
        # A status picked with the count wins; a paused entry is not restarted by a count.
        plack_web.track(conn, uid, {"status": "paused", "progress": 1})
        assert plack_web.track(conn, uid, {"progress": 2})["status"] == "paused"
        with pytest.raises(ValueError):
            plack_web.track(conn, uid, {"title": "x"})
        item = next(x for x in plack_web.library(conn)["items"] if x["uid"] == uid)
        assert (item["progress"], item["progress_total"], item["unit"]) == (2, 3, "chapters")


def test_a_season_counted_by_hand_moves_its_status(app_client):
    with _conn(app_client) as conn:
        show = _add(conn, type="anime", title="Mob Psycho 100")
        s = seasons.save(conn, show, {"episodes": 2})["uid"]
        assert seasons.save(conn, show, {"progress": 1}, s)["seasons"][0]["status"] == "current"
        assert seasons.save(conn, show, {"progress": 2}, s)["seasons"][0]["status"] == "finished"
        # An import that says the status keeps it.
        s2 = seasons.save(conn, show, {"episodes": 12, "status": "planned"})["uid"]
        row = next(x for x in seasons.save(conn, show, {"progress": 3, "status": "planned"}, s2)["seasons"] if x["uid"] == s2)
        assert row["status"] == "planned"


def test_the_library_lists_a_shows_seasons_for_home(app_client):
    """Gap 6: Home counts each season and film as one and lists their own dates in the Activity."""
    from src.plugins.curotrack import plack_web
    with _conn(app_client) as conn:
        show = _add(conn, type="anime", title="Haikyu!!")
        seasons.save(conn, show, {"episodes": 25, "status": "finished", "finished_on": "2024-05-01", "rating": 4})
        seasons.save(conn, show, {"kind": "film", "status": "planned", "name": "The Dumpster Battle"})
        seasons.save(conn, show, {"episodes": 25, "progress": 3, "status": "current"})
        item = next(x for x in plack_web.library(conn)["items"] if x["uid"] == show)
        assert [(s["kind"], s["label"], s["status"]) for s in item["seasons"]] == [
            ("season", "Season 1", "finished"), ("season", "Season 2", "current"), ("film", "The Dumpster Battle", "planned")]
        assert item["seasons"][0]["finished_on"] == "2024-05-01" and item["seasons"][0]["score"] == 80
        alone = _add(conn, type="anime", title="Mushishi")
        assert next(x for x in plack_web.library(conn)["items"] if x["uid"] == alone)["seasons"] == []


def test_comics_are_a_kind_of_their_own(app_client, monkeypatch):
    """Gap 8: Comic Vine's series were saved as manga and the connector refused "comic"."""
    from src import api_discover
    from src.plugins.curotrack import db as track_db, plack_web
    with _conn(app_client) as conn:
        got = _call(conn, "plack_save_item", {"entry": {"type": "comic", "title": "Saga"}}, "write:library")
        assert not got.get("isError"), got
        item = next(x for x in plack_web.library(conn)["items"] if x["title"] == "Saga")
        assert (item["type"], item["unit"], item["kind_name"]) == ("comic", "issues", "Comic")
        assert media.kind_for("comic", {}).uploads
        # Comic Vine answers with comics, with its key; without one, Open Library is asked.
        assert media_metadata.provider_for("comic", comic_key="k") == "comicvine"
        assert media_metadata.provider_for("comic") == "openlibrary"
        monkeypatch.setattr(media_metadata, "_json", lambda url, *a, **k: {"results": [{"id": 1, "name": "Saga", "start_year": 2012, "count_of_issues": 66}]})
        found = media_metadata.search("comic", "Saga", comic_key="k")
        assert found[0]["type"] == "comic" and found[0]["total"] == 66
        assert "no lists" in api_discover.browse(conn, "comic")["note"]
        # What came from Comic Vine before is moved over once.
        old = _add(conn, type="manga", title="Hellboy", url="https://comicvine.gamespot.com/hellboy/4050-1/")
        manga = _add(conn, type="manga", title="Berserk", url="https://anilist.co/manga/30002")
        track_db._comics(conn)
        assert db.get_citation_raw(conn, old)["type"] == "comic" and db.get_citation_raw(conn, manga)["type"] == "manga"


def test_an_import_keeps_my_own_details(app_client):
    """Gap 9: "Keep my own details" held lookups off but a re-import wrote over the title, year and genres."""
    from src.plugins.curotrack import plack_care
    with _conn(app_client) as conn:
        first = plack_import.run(conn, [{"type": "anime", "title": "Shingeki no Kyojin", "year": "2013", "url": "https://anilist.co/anime/16498"}])
        uid = first["items"][0]["uid"]
        api_library.save_entry(conn, entry={"type": "anime", "title": "Attack on Titan", "year": "2013", "url": "https://anilist.co/anime/16498"}, uid=uid)
        plack_care.set_own(conn, [uid], True)
        got = plack_import.run(conn, [{"type": "anime", "title": "Shingeki no Kyojin", "year": "2014", "url": "https://anilist.co/anime/16498",
                                       "genres": ["Action"], "status": "finished", "progress": 25}])
        assert got["items"][0] == {"index": 0, "uid": uid, "title": "Shingeki no Kyojin", "action": "updated", "details_kept": True}
        row = db.get_citation_raw(conn, uid)
        assert (row["title"], row["year"], row["status"], row["progress"]) == ("Attack on Titan", "2013", "finished", 25)
        assert not row.get("genres")
        # Without the lock the import writes them as before.
        plack_care.set_own(conn, [uid], False)
        plack_import.run(conn, [{"type": "anime", "title": "Shingeki no Kyojin", "url": "https://anilist.co/anime/16498"}])
        assert db.get_citation_raw(conn, uid)["title"] == "Shingeki no Kyojin"


def test_removing_a_season_renumbers_and_undoes(app_client):
    """Gap 10: a removed season had a question but no Undo, and the seasons after it kept their numbers (1, 2, 4)."""
    from src.plugins.curotrack import plack_care, plack_web
    with _conn(app_client) as conn:
        show = _add(conn, type="tv", title="Lost")
        made = [seasons.save(conn, show, {"episodes": 10, "status": "finished"})["uid"] for _ in range(3)]
        seasons.save(conn, show, {"kind": "film", "name": "The Movie"})
        seasons.save(conn, show, {"name": "The Final Season"}, made[2])
        got = plack_web.remove_season(conn, show, made[1])
        assert got["change"]
        assert [(s["number"], s["label"]) for s in got["seasons"] if s["kind"] == "season"] == [(1, "Season 1"), (2, "The Final Season")]
        assert [s["label"] for s in got["seasons"] if s["kind"] == "film"] == ["The Movie"]
        assert db.get_citation_raw(conn, show)["progress"] == 20
        plack_care.undo(conn, got["change"])
        back = seasons.shown(conn, show)
        assert [(s["number"], s["label"]) for s in back if s["kind"] == "season"] == [(1, "Season 1"), (2, "Season 2"), (3, "The Final Season")]
        assert db.get_citation_raw(conn, show)["progress"] == 30
        with pytest.raises(EditError):
            seasons.remove(conn, show, "nope")
