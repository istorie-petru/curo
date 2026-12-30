"""The problems a 193-entry AniList import into Tracker met through the connector (István 2026-12-30), one test each: Library care
looks an item up by the AniList page it names (its writers, genres and cover too, a light novel kept as a book included), waits out
a source's rate limit and says what it skipped and why, shows the worker's run, queues a second run; plack_import saves details and
tracking together and twice adds nothing; list_plack and plack_care narrow and shorten; plack_set_cover; decimals on 10 points;
covers kept and served sharp."""

from __future__ import annotations

import io
import json

import pytest

from src import db
from src.plugins.curotrack import media, media_metadata, media_service, plack_care
from tests.test_api_access import _conn, app_client  # noqa: F401
from tests.test_mcp_secretary_and_more import _call


def _media(ident, title, genres=("Drama", "Romance"), writer="Ichigo Takano"):
    return {"id": ident, "siteUrl": f"https://anilist.co/manga/{ident}", "format": "MANGA", "title": {"romaji": title, "english": None},
            "startDate": {"year": 2012}, "chapters": 22, "episodes": None, "volumes": 5, "description": "A letter from the future.",
            "coverImage": {"extraLarge": "https://s4.anilist.co/file/anilistcdn/media/manga/cover/large/x.jpg"}, "genres": list(genres),
            "tags": [{"name": "Time Skip", "rank": 80}, {"name": "Tragedy", "rank": 70}],
            "staff": {"edges": [{"role": "Story & Art", "node": {"name": {"full": writer}}}]}, "studios": {"nodes": []}}


@pytest.fixture()
def no_waits(monkeypatch):
    monkeypatch.setattr(media_metadata, "_ANILIST_PAUSE", 0)
    monkeypatch.setattr(media_metadata.time, "sleep", lambda s: None)
    monkeypatch.setattr(media_metadata, "download_cover", lambda url, thumbnail=False: None)


def _add(conn, **entry):
    from src import api_library

    return api_library.save_entry(conn, entry=entry, allow_duplicate=True)["uid"]


def test_care_looks_an_item_up_by_its_anilist_page_before_any_title_search(app_client, monkeypatch, no_waits):
    """"orange" and "Yuki to Sumi" got other works by title; a light novel (a book with an AniList page) got no author."""
    asked = []

    def anilist(body):
        q = json.loads(body)
        asked.append(q["variables"])
        ident = q["variables"]["id"]
        return {"data": {"Media": _media(ident, {65573: "orange", 99: "Yuki to Sumi", 7: "Spice and Wolf"}[ident],
                                         writer="Isuna Hasekura" if ident == 7 else "Ichigo Takano")}}

    monkeypatch.setattr(media_metadata, "_anilist_ask", anilist)
    monkeypatch.setattr(media_metadata, "search", lambda *a, **k: pytest.fail("no title search for an item that names its AniList page"))
    with _conn(app_client) as conn:
        orange = _add(conn, type="manga", title="orange", url="https://anilist.co/manga/65573")
        yuki = _add(conn, type="manga", title="Yuki to Sumi", url="https://anilist.co/manga/99/Yuki-to-Sumi/")
        novel = _add(conn, type="book", title="Spice and Wolf", url="https://anilist.co/manga/7")
        words = plack_care.tidy(conn, lambda *a, **k: None, [orange, yuki, novel])
        assert sorted(a["id"] for a in asked) == [7, 99, 65573]
        assert words.startswith("3 entries filled in")
        for uid in (orange, yuki):
            c = db.get_citation_raw(conn, uid)
            assert c["authors"] == [{"family": "Takano", "given": "Ichigo"}] and c["genres"] == ["Drama", "Romance"]
        assert db.get_citation_raw(conn, novel)["authors"] == [{"family": "Hasekura", "given": "Isuna"}]


def test_an_anilist_search_brings_genres_and_tags(monkeypatch, no_waits):
    monkeypatch.setattr(media_metadata, "_json", lambda url, data=None, headers=None, **k: {"data": {"Page": {"media": [_media(1, "orange")]}}})
    found = media_metadata.search("manga", "orange")
    assert found[0]["genres"] == ["Drama", "Romance", "Time Skip", "Tragedy"]
    assert media_metadata.anilist_id("https://anilist.co/anime/21/One-Piece") == ("anime", 21)
    assert media_metadata.anilist_id("", {"anilist": "42"}) == ("", 42) and media_metadata.anilist_id("https://example.com/manga/1") is None


def test_anilist_asked_too_often_is_waited_for_not_given_up(monkeypatch, no_waits):
    tries = []

    def answer(url, data=None, headers=None, **k):
        tries.append(1)
        if len(tries) < 3:
            raise media_metadata.LookupError_("HTTP Error 429", 429, 1)
        return {"data": {"Page": {"media": [_media(1, "orange")]}}}

    monkeypatch.setattr(media_metadata, "_json", answer)
    assert media_metadata.search("manga", "orange")[0]["title"] == "orange" and len(tries) == 3


def test_a_run_says_what_it_skipped_and_why(app_client, monkeypatch, no_waits):
    """A run on 193 items filled 29 and ended with an empty message; now each item it could not look up is listed with why."""
    def search(kind, q, *a, **k):
        if q.startswith("Slow"):
            raise media_metadata.LookupError_("HTTP Error 429", 429)
        return [{"title": q, "authors": ["Ann Bee"], "publisher": "Polirom", "provider": "openlibrary"}]

    monkeypatch.setattr(media_metadata, "search", search)
    with _conn(app_client) as conn:
        fine = _add(conn, type="book", title="Fine", authors=["Ann Bee"])
        slow = _add(conn, type="book", title="Slow one", authors=["Ann Bee"])
        words = plack_care.tidy(conn, lambda *a, **k: None, [fine, slow])
        assert "1 skipped (1 because Open Library asked to slow down" in words
        skipped = plack_care.last_skipped(conn)
        assert [(x["uid"], x["title"]) for x in skipped["items"]] == [(slow, "Slow one")] and "slow down" in skipped["items"][0]["why"]
        care = _call(conn, "plack_care", {"compact": True}, "read:media")["structuredContent"]
        assert care["last_run_skipped"]["count"] == 1 and care["last_run_skipped"]["items"][0]["uid"] == slow


def test_the_run_in_the_worker_shows_its_progress_and_a_second_run_waits(app_client, monkeypatch):
    """While a run went on in the worker, plack_care showed done=0, total=0 and an empty message."""
    from src.plugins.curotrack import jobs

    monkeypatch.setattr(jobs, "worker_up", lambda: True)
    settings = app_client.app.state.settings
    first = plack_care.start(settings.db_path, ["a"])
    second = plack_care.start(settings.db_path, ["b"])
    again = plack_care.start(settings.db_path, ["b"])
    assert first["running"] and second["queued"] and again["queued"]
    with _conn(app_client) as conn:
        assert [j["args"]["uids"] for j in jobs.open_jobs(conn, "care")] == [["a"], ["b"]]  # the same run asked twice waits once
        running = jobs.take(conn)
        jobs.progress(conn, running["id"], 40, 193, "12 written, 3 for you")
        assert running["args"]["uids"] == ["a"]
        run = plack_care.overview(conn)["job"]
        assert (run["running"], run["done"], run["total"], run["note"]) == (True, 40, 193, "12 written, 3 for you")
        assert _call(conn, "plack_care", {"compact": True}, "read:media")["structuredContent"]["run"]["done"] == 40


def test_plack_import_saves_details_and_tracking_together_and_twice_adds_nothing(app_client, monkeypatch):
    from datetime import date

    from src import api_service, clock

    monkeypatch.setattr(clock, "today", lambda: date(2026, 12, 30))
    items = [{"type": "manga", "title": "orange", "url": "https://anilist.co/manga/65573", "status": "dropped", "progress": 22, "progress_total": 39,
              "started_on": "2023-09-01", "finished_on": "2023-10-12", "rating": 5.5, "criteria": {"Story": 5, "Characters": 3}, "notes": "From AniList"},
             {"type": "anime", "title": "Frieren", "url": "https://anilist.co/anime/154587", "status": "finished"},
             {"type": "anime", "title": "Bad", "status": "watching"}]
    with _conn(app_client) as conn:
        db.set_rating_scale(conn, "points10dec")
        first = _call(conn, "plack_import", {"items": items}, "write:library")["structuredContent"]
        assert (first["added"], first["updated"]) == (2, 0) and [f["index"] for f in first["failed"]] == [2] and first["change_uid"]
        orange = first["items"][0]["uid"]
        got = api_service.get_citation(conn, orange)
        assert got["note"] == "From AniList" and got["media"]["status"] == "dropped" and got["media"]["progress"] == 22
        assert (got["media"]["started_on"], got["media"]["finished_on"]) == ("2023-09-01", "2023-10-12")
        assert got["media"]["criteria"] == {"Story": 5.0, "Characters": 3.0}
        frieren = api_service.get_citation(conn, first["items"][1]["uid"])["media"]
        assert frieren["status"] == "finished" and frieren["finished_on"] is None  # no invented history
        second = _call(conn, "plack_import", {"items": items[:2]}, "write:library")["structuredContent"]
        assert (second["added"], second["updated"]) == (0, 2) and second["items"][0]["uid"] == orange
        assert api_service.list_citations(conn)["total"] == 2
        assert not _call(conn, "plack_undo", {"change_uid": second["change_uid"]}, "write:media").get("isError")  # one Undo for the call
        assert api_service.get_citation(conn, orange)["media"]["progress"] == 22


def test_list_plack_and_care_narrow_and_shorten(app_client):
    with _conn(app_client) as conn:
        a = _add(conn, type="manga", title="orange", url="https://anilist.co/manga/65573")
        b = _add(conn, type="book", title="Ion", authors=["Liviu Rebreanu"], year="1920")
        full = _call(conn, "list_plack", {}, "read:notes")["structuredContent"]
        short = _call(conn, "list_plack", {"compact": True}, "read:notes")["structuredContent"]
        assert len(json.dumps(short)) < len(json.dumps(full)) / 2
        assert set(short["items"][0]) <= {"uid", "type", "title", "authors", "year", "url", "genres", "lacks", "has_file", *media_service_fields()}
        assert [i["uid"] for i in _call(conn, "list_plack", {"item_uids": [b], "compact": True}, "read:notes")["structuredContent"]["items"]] == [b]
        assert [i["uid"] for i in _call(conn, "list_plack", {"lacks": ["Author"]}, "read:notes")["structuredContent"]["items"]] == [a]
        assert _call(conn, "list_plack", {"added_since": "2999-01-01"}, "read:notes")["structuredContent"]["items"] == []
        care = _call(conn, "plack_care", {"item_uids": [a], "compact": True}, "read:media")["structuredContent"]
        assert care["lacking"] == [{"uid": a, "title": "orange", "lacks": ["Author", "Year", "Cover", "Genres"]}] and "look_doubled" not in care


def media_service_fields():
    from src.mcp_more import COMPACT_MEDIA

    return COMPACT_MEDIA


def _png(width=1200, height=1800):
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 60)).save(out, "PNG")
    return out.getvalue()


def test_a_cover_is_set_by_hand_from_a_public_address(app_client, monkeypatch):
    from src import link_preview

    asked = []
    monkeypatch.setattr(link_preview, "fetch_image", lambda url, most=0: asked.append(url) or _png())
    with _conn(app_client) as conn:
        uid = _add(conn, type="book", title="Spice and Wolf")
        done = _call(conn, "plack_set_cover", {"uid": uid, "url": "https://example.com/cover.png"}, "write:media")
        assert not done.get("isError") and asked == ["https://example.com/cover.png"]
        assert db.get_citation_raw(conn, uid)["cover_custom"]
        assert _call(conn, "plack_set_cover", {"uid": uid, "url": "http://example.com/c.png"}, "write:media")["isError"]
        assert "read:files" in _call(conn, "plack_set_cover", {"uid": uid, "path": "Home/c.png"}, "write:media")["content"][0]["text"]
        assert _call(conn, "plack_set_cover", {"uid": uid}, "write:media")["isError"]


def test_ten_points_with_decimals_keeps_anilists_decimals():
    assert media.to_scale(media.from_scale("8.5", "points10dec"), "points10dec") == 8.5
    assert media.to_scale(media.from_scale("8.5", "points10"), "points10") == 9  # whole points round, as that scale says
    assert media.to_scale(85.0, "points10dec") == 8.5 and media.scale_choices("points10dec") == []  # typed, not a 100-row menu


def test_covers_are_kept_large_and_served_sharp_for_the_item_page(app_client):
    from PIL import Image

    kept = media_metadata.to_webp(_png(1500, 2250))
    with Image.open(io.BytesIO(kept)) as img:
        assert img.size == (1200, 1800)
    with _conn(app_client) as conn:
        uid = _add(conn, type="book", title="Sharp")
        db.set_cover(conn, uid, kept, "custom")
        small = media_service.cover_image(conn, uid, 360)
        big = media_service.cover_image(conn, uid, 720)
        with Image.open(io.BytesIO(small)) as a, Image.open(io.BytesIO(big)) as b:
            assert max(a.size) == 600 and max(b.size) == 1200  # sizes snap to images.SIZES, so every app finds the same copies
        assert media_service.cover_image(conn, uid, 0) == db.cover_path(conn, uid)  # the item page: the cover as kept


def test_a_film_lookup_says_why_each_one_failed_and_what_films_need(app_client, monkeypatch, no_waits):
    """2026-12-30: plack_look_up failed for all 29 films (The Truman Show, Amadeus) with no reason; TV series worked."""
    from src.plugins.curotrack import media_metadata as mm

    clock = [0.0]
    monkeypatch.setattr(mm.time, "monotonic", lambda: clock.__setitem__(0, clock[0] + 1) or clock[0])  # each look at the clock: a second later
    asked = []

    def apple(url, data=None, headers=None, **k):
        asked.append(url)
        raise mm.LookupError_("HTTP Error 403: Forbidden", 403)

    monkeypatch.setattr(mm, "_json", apple)
    with _conn(app_client) as conn:
        films = [_add(conn, type="film", title=t, year=y) for t, y in (("The Truman Show", "1998"), ("Amadeus", "1984"))]
        got = _call(conn, "plack_look_up", {"item_uids": films}, "write:media")["structuredContent"]
        assert got["failed"] == 2 and {f["uid"] for f in got["failures"]} == set(films)
        assert all(f["why"].startswith("iTunes asked to slow down") for f in got["failures"])
        assert len(asked) > 2  # Apple's 403 was waited out and asked again before giving up
        assert "iTunes" in got["films"] and "TMDB key" in got["films"]


def test_a_refused_tmdb_key_falls_back_to_itunes(monkeypatch, no_waits):
    from src.plugins.curotrack import media_metadata as mm

    def answer(url, data=None, headers=None, **k):
        if "themoviedb" in url:
            raise mm.LookupError_("HTTP Error 401: Unauthorized", 401)
        return {"results": [{"trackId": 1, "trackName": "Amadeus", "artistName": "Miloš Forman", "releaseDate": "1984-09-19T07:00:00Z"}]}

    monkeypatch.setattr(mm, "_json", answer)
    assert [(f["provider"], f["title"], f["year"]) for f in mm.search("film", "Amadeus", "bad-key")] == [("itunes", "Amadeus", "1984")]
    assert "TMDB" in mm.film_lookup_needs("key") and "switched off" in mm.film_lookup_needs("", frozenset({"itunes"}))


def test_a_lookup_that_found_nothing_says_so(app_client, monkeypatch, no_waits):
    monkeypatch.setattr(media_metadata, "search", lambda kind, q, *a, **k: [] if q == "Zzz" else [{"title": "Something else", "provider": "tvmaze"}])
    with _conn(app_client) as conn:
        none = _add(conn, type="tv", title="Zzz")
        other = _add(conn, type="tv", title="Quiet Show")
        got = _call(conn, "plack_look_up", {"item_uids": [none, other]}, "write:media")["structuredContent"]
        why = {x["uid"]: x["why"] for x in got["nothing_found"]}
        assert why[none] == "TVmaze found no work with this title" and why[other] == "no result of 1 had a close enough title"
        assert "films" not in got


def test_tmdb_takes_the_api_key_or_the_read_access_token(monkeypatch):
    from src.plugins.curotrack import media_metadata as mm

    seen = []
    monkeypatch.setattr(mm, "_json", lambda url, data=None, headers=None, **k: seen.append((url, headers)) or {"results": []})
    mm.tmdb_get("search/movie", "abc123", {"query": "Amadeus"})
    mm.tmdb_get("search/movie", "eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiJ4In0.sig", {"query": "Amadeus"})
    assert seen[0] == ("https://api.themoviedb.org/3/search/movie?query=Amadeus&api_key=abc123", None)
    assert seen[1] == ("https://api.themoviedb.org/3/search/movie?query=Amadeus", {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiJ4In0.sig"})


def test_the_largest_free_cover_is_kept(monkeypatch):
    """István 2026-12-30: Open Library, Wikimedia and Comic Vine as cover sources; of the covers found the largest is kept."""
    from PIL import Image

    from src.plugins.curotrack import media_metadata as mm

    assert mm.ol_isbn_cover("978-0-14-032872-1") == "https://covers.openlibrary.org/b/isbn/9780140328721-L.jpg?default=false"
    assert mm.ol_isbn_cover("not an isbn") == ""
    sizes = {"https://books.google.com/small": (128, 190), "https://covers.openlibrary.org/big": (800, 1200)}

    def picture(url, thumbnail=False):
        if url not in sizes:
            return None  # Open Library's 404 for an ISBN it has no cover for
        out = io.BytesIO()
        Image.new("RGB", sizes[url]).save(out, "WEBP")
        return out.getvalue()

    monkeypatch.setattr(mm, "download_cover", picture)
    best = mm.best_cover(["https://books.google.com/small", "https://covers.openlibrary.org/none", "https://covers.openlibrary.org/big"])
    with Image.open(io.BytesIO(best)) as img:
        assert img.size == (800, 1200)
    assert mm.cover_allowed("https://commons.wikimedia.org/wiki/Special:FilePath/X.jpg") and mm.cover_allowed("https://comicvine.gamespot.com/a/uploads/x.jpg")


def test_wikimedia_gives_a_films_poster_by_its_tmdb_id(monkeypatch):
    from src.plugins.curotrack import media_metadata as mm

    def answer(url, data=None, headers=None, **k):
        if "list=search" in url:
            assert "haswbstatement%3AP4947%3D860" in url
            return {"query": {"search": [{"title": "Q12345"}]}}
        return {"claims": {"P3383": [{"mainsnak": {"datavalue": {"value": "Amadeus poster.jpg"}}}]}}

    monkeypatch.setattr(mm, "_json", answer)
    assert mm.wikidata_cover("860") == "https://commons.wikimedia.org/wiki/Special:FilePath/Amadeus_poster.jpg?width=1200"
    assert mm.wikidata_cover("") == ""


def test_comic_vine_answers_for_a_comic_anilist_does_not_know(app_client, monkeypatch, no_waits):
    from src.plugins.curotrack import media_metadata as mm

    def answer(url, data=None, headers=None, **k):
        if "anilist" in url:
            return {"data": {"Page": {"media": []}}}
        assert "comicvine.gamespot.com/api/search/" in url and "api_key=cv-key" in url
        return {"results": [{"id": 4050, "name": "Saga", "start_year": "2012", "publisher": {"name": "Image"}, "deck": "Space opera.",
                             "image": {"original_url": "https://comicvine.gamespot.com/a/uploads/original/saga.jpg"}, "count_of_issues": 66}]}

    monkeypatch.setattr(mm, "_json", answer)
    with _conn(app_client) as conn:
        saga = _add(conn, type="manga", title="Saga", year="2012")
        assert _call(conn, "plack_look_up", {"item_uids": [saga]}, "write:media")["structuredContent"]["found"] == 0  # no key: AniList only
        db.set_comicvine_key(conn, "cv-key")
        assert _call(conn, "plack_look_up", {"item_uids": [saga]}, "write:media")["structuredContent"]["found"] == 1
        proposal = _call(conn, "plack_review", {}, "read:media")["structuredContent"]["items"][0]
        assert proposal["source"] == "comicvine" and proposal["fields"]["publisher"] == "Image"
        assert proposal["fields"]["cover_url"].endswith("saga.jpg")


def test_a_books_cover_candidates_include_open_library_by_isbn(app_client):
    with _conn(app_client) as conn:
        uid = _add(conn, type="book", title="The Witches", isbn="9780140328721")
        assert plack_care._cover_candidates(conn, uid, "https://books.google.com/x") == [
            "https://books.google.com/x", "https://covers.openlibrary.org/b/isbn/9780140328721-L.jpg?default=false"]


def test_a_date_can_be_a_year_a_month_or_a_day(app_client):
    """István 2026-12-30: started and finished dates as sure as he is of them."""
    from src.plugins.curotrack import media

    assert [media.track_date(x) for x in ("2024", "2024-5", "2024-05-02", "", None)] == ["2024", "2024-05", "2024-05-02", "", ""]
    for wrong in ("2024-13", "2024-02-30", "May 2024", "24"):
        with pytest.raises(ValueError):
            media.track_date(wrong)
    with _conn(app_client) as conn:
        uid = _add(conn, type="manga", title="Yotsuba")
        done = _call(conn, "plack_set_tracking", {"uid": uid, "status": "finished", "started_on": "2019", "finished_on": "2021-03"}, "write:library")
        assert not done.get("isError")
        row = db.get_citation_raw(conn, uid)
        assert (row["started_on"], row["finished_on"]) == ("2019", "2021-03")
        bad = _call(conn, "plack_set_tracking", {"uid": uid, "finished_on": "March 2021"}, "write:library")
        assert bad.get("isError")
        # A year or a month still counts in the year's numbers, from its first day.
        from datetime import date

        from src.plugins.curotrack import book_stats

        stats = book_stats.stats(conn, date(2019, 1, 1), date(2021, 12, 31))
        assert (stats["finished"]["total"], stats["started"]) == (1, 1)


def test_myanimelist_partial_dates_go_both_ways():
    from src.plugins.curotrack import media_exchange as mx

    assert [mx._mal_date(x) for x in ("2024", "2024-05", "2024-05-02", "")] == ["2024-00-00", "2024-05-00", "2024-05-02", "0000-00-00"]
    assert [mx._date(x) for x in ("2024-00-00", "2024-05-00", "2024-05-02", "0000-00-00", "2024-00-05")] == ["2024", "2024-05", "2024-05-02", "", ""]


def test_cover_copies_snap_to_a_few_sizes_are_kept_once_and_made_ahead(app_client, tmp_path):
    """2026-12-30 (István: "covers load slow"): 160, 200 and 240 are one copy, kept in the cache; the first cover asked for
    makes every cover's grid copies in the background."""
    from src import images

    kept = media_metadata.to_webp(_png(900, 1350))
    cache = tmp_path / "covers"
    with _conn(app_client) as conn:
        one, two = _add(conn, type="book", title="One"), _add(conn, type="book", title="Two")
        db.set_cover(conn, one, kept, "custom")
        db.set_cover(conn, two, kept, "custom")
        images._warmed.discard("tracker-covers")
        first = media_service.cover_image(conn, one, 160, cache)
        assert media_service.cover_image(conn, one, 240, cache) == first and first.parent == cache  # one copy, read from disk
        for thread in [t for t in __import__("threading").enumerate() if t.name == "warm-tracker-covers"]:
            thread.join(10)
        assert len(list(cache.glob("*_300q82_*.jpg"))) == 2 and len(list(cache.glob("*_600q90_*.jpg"))) == 2
    assert images.snap(0) == 0 and images.snap(80) == 96 and images.snap(361) == 600 and images.snap(5000) == 1200
