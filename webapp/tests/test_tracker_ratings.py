"""Ratings since the audit of 2026-12-31: one stored overall, shown in any scale and typed as people write it; worked out from the
criteria graded (or a show's seasons) unless given by hand; criteria kept per kind."""

from __future__ import annotations

import pytest

from src import api_library, db
from src.api_write import EditError
from src.plugins.curotrack import media, media_db, plack_web, ratings, seasons
from tests.test_api_access import _conn, app_client  # noqa: F401
from tests.test_mcp_secretary_and_more import _call


def _add(conn, **entry):
    return api_library.save_entry(conn, entry=entry, allow_duplicate=True)["uid"]


@pytest.mark.parametrize(("typed", "scale", "stored"), [
    ("8/10", "stars5", 80), ("8 out of 10", "faces3", 80), ("85%", "points10", 85), ("4½★", "points100", 90), ("4.5 stars", "stars5", 90),
    ("★★★", "points10dec", 60), (":)", "stars5", 100), ("so-so", "points10", 66.6667), ("7,5", "points10dec", 75), ("2", "faces3", 66.6667),
    ("4", "stars5", 80),
])
def test_a_rating_is_read_as_people_write_it(typed, scale, stored):
    assert media.from_scale(typed, scale, strict=True) == pytest.approx(stored, abs=0.01)


def test_every_scale_shows_the_same_value():
    assert [media.to_scale(80, s) for s in ("stars5", "stars5half", "points10", "points10dec", "points100", "faces3")] == [4, 4, 8, 8, 80, 2]
    assert media.stars(90, "faces3") == "Happy" and media.stars(30, "faces3") == "Sad"
    with pytest.raises(ValueError):
        media.from_scale("11/10", "stars5", strict=True)
    with pytest.raises(ValueError):
        media.from_scale("4", "faces3", strict=True)


def test_the_overall_follows_the_criteria_unless_given_by_hand(app_client):
    with _conn(app_client) as conn:
        media_db.set_rating_scale(conn, "points10dec")
        plack_web.save_criterion(conn, {"name": "Story", "weight": 2, "kinds": ["anime"]})
        plack_web.save_criterion(conn, {"name": "Art", "kinds": ["anime"]})
        plack_web.save_criterion(conn, {"name": "Prose", "kinds": ["book"]})
        uid = _add(conn, type="anime", title="Frieren")
        rated = plack_web.track(conn, uid, {"criteria": {"Story": 9, "Art": 6}})["rating"]
        assert (rated["overall"], rated["source"], rated["by_hand"]) == (8, "criteria", False)  # (9*2 + 6) / 3
        assert [c["name"] for c in rated["criteria"]] == ["Story", "Art"]  # Prose is for books
        assert db.get_citation_raw(conn, uid)["score"] == 80  # stored: the lists, the apps and the connector read it
        # Given by hand, it stays as given while the criteria change...
        rated = plack_web.track(conn, uid, {"rating": "9.5/10"})["rating"]
        assert (rated["overall"], rated["by_hand"], rated["automatic"], rated["source"]) == (9.5, True, 8, "hand")
        assert plack_web.track(conn, uid, {"criteria": {"Art": 9}})["rating"]["overall"] == 9.5
        # ...until Back to automatic, or until it is taken away.
        assert plack_web.track(conn, uid, {"automatic": True})["rating"]["overall"] == 9
        plack_web.track(conn, uid, {"rating": 7})
        assert plack_web.track(conn, uid, {"rating": 0})["rating"]["overall"] == 9
        # A weight changed or a criterion taken away moves the overall of what it graded.
        art = next(c["uid"] for c in plack_web.criteria(conn)["criteria"] if c["name"] == "Art")
        plack_web.save_criterion(conn, {"weight": 0.1}, art)
        assert db.get_citation_raw(conn, uid)["score"] == pytest.approx(90, abs=0.1)
        story = next(c["uid"] for c in plack_web.criteria(conn)["criteria"] if c["name"] == "Story")
        plack_web.remove_criterion(conn, story)
        assert db.get_citation_raw(conn, uid)["score"] == 90  # Art alone
        # Without criteria a rating is simply the one given.
        film = _add(conn, type="film", title="Heat")
        assert plack_web.track(conn, film, {"rating": "85%"})["rating"] == {**plack_web.track(conn, film, {})["rating"], "overall": 8.5}
        assert ratings.by_hand(conn, film) is False


def test_a_show_follows_its_criteria_else_its_seasons(app_client):
    with _conn(app_client) as conn:
        show = _add(conn, type="tv", title="Lost")
        seasons.save(conn, show, {"rating": 4})
        seasons.save(conn, show, {"rating": 3})
        assert db.get_citation_raw(conn, show)["score"] == 70
        plack_web.track(conn, show, {"criteria": {"Acting": 5}})
        assert db.get_citation_raw(conn, show)["score"] == 100
        assert plack_web.track(conn, show, {})["rating"]["source"] == "criteria"


def test_criteria_are_kept_per_kind_and_named_once(app_client):
    with _conn(app_client) as conn:
        got = plack_web.save_criterion(conn, {"name": "Art", "kinds": ["manga", "comic"]})
        art = got["criteria"][0]
        assert (art["name"], art["kinds"], art["weight"], art["graded"]) == ("Art", ["comic", "manga"], 1, 0)
        assert "comic" in [k["key"] for k in got["kinds"]]
        with pytest.raises(ValueError, match="already"):
            plack_web.save_criterion(conn, {"name": "art"})
        with pytest.raises(ValueError):
            plack_web.save_criterion(conn, {"name": ""})
        with pytest.raises(KeyError):
            plack_web.remove_criterion(conn, "nope")


def test_graded_entries_keep_their_shown_rating_through_the_migration(app_client):
    with _conn(app_client) as conn:
        uid = _add(conn, type="anime", title="Mushishi")
        story = media_db.save_rating_criterion(conn, "Story", 1, [])
        conn.execute("INSERT INTO citation_ratings (citation_uid, criterion_uid, value) VALUES (?, ?, 90)", (uid, story))
        conn.execute("UPDATE citations SET score = 40 WHERE uid = ?", (uid,))
        ratings.migrate(conn)
        assert db.get_citation_raw(conn, uid)["score"] == 90


def test_the_connector_grades_and_goes_back_to_automatic(app_client):
    with _conn(app_client) as conn:
        uid = _add(conn, type="anime", title="Monster")
        _call(conn, "plack_set_tracking", {"uid": uid, "criteria": {"Story": "9/10", "Art": "8/10"}}, "write:library")
        assert db.get_citation_raw(conn, uid)["score"] == 85
        _call(conn, "plack_set_tracking", {"uid": uid, "rating": "4/5"}, "write:library")
        assert ratings.by_hand(conn, uid)
        got = _call(conn, "plack_set_tracking", {"uid": uid, "automatic": True}, "write:library")
        assert not got.get("isError"), got
        assert db.get_citation_raw(conn, uid)["score"] == 85
        with pytest.raises(EditError):
            api_library.set_tracking(conn, uid=uid, rating="12/10")
