"""Curocast's own page (István 2026-12-26: "not the same as Curodav"): the page, its sidebar counts, the one + and its settings."""

import pytest

from src.plugins.curocast import feeds
from tests.test_feeds import PAGE, RSS, fake
from tests.test_music import client  # noqa: F401

ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture
def web(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(feeds, "http_get", fake({"https://tech.example/": PAGE, "https://tech.example/feed.xml": RSS,
                                                  "https://plain.example/": b"<html><title>Plain page</title></html>"}))
    return client


def test_curocast_is_a_page_of_its_own_not_a_curo_page(web):
    page = web.get("/curocast").text
    assert '<body class="cst">' in page and "curocast/favicon.svg" in page and "curocast/curocast.css" in page
    assert 'id="cstSide"' in page and 'class="cst-tabbar"' in page and "data-cst-add" in page
    assert "Search in Curocast" in page and 'href="#/settings"' in page  # the header searches Curocast; its settings sit in its sidebar
    assert "main-sidebar" not in page and "page_header_narrow" not in page


def test_the_plus_follows_a_feed_or_keeps_a_link_and_the_sidebar_counts_them(web):
    assert web.get("/curocast/data/side").json() == {"unread": 0, "saved": 0, "podcasts": 0, "links": 0, "feeds": [], "shows": [], "collections": []}
    followed = web.post("/curocast/data/add", json={"url": "tech.example/"}, headers=ORIGIN).json()
    assert followed["kind"] == "feed" and followed["feed"]["title"] == "Tech Daily"
    assert web.post("/curocast/data/add", json={"url": "https://plain.example/"}, headers=ORIGIN).json()["kind"] == "link"
    assert web.post("/curocast/data/add", json={"url": " "}, headers=ORIGIN).status_code == 400
    assert web.post("/curocast/data/add", json={"url": "tech.example/"}, headers=ORIGIN).status_code == 409
    side = web.get("/curocast/data/side").json()
    assert (side["unread"], side["links"], len(side["feeds"])) == (2, 1, 1)
    uid = side["feeds"][0]["uid"]
    changed = web.patch(f"/curocast/data/feeds/{uid}", json={"keyword": "tech", "importance": "high", "uid": "x"}, headers=ORIGIN).json()
    assert (changed["keyword"], changed["importance"], changed["uid"]) == ("tech", "high", uid)
    assert len(web.get("/curocast/data/items?state=all&keyword=tech").json()["items"]) == 2
    assert web.get("/curocast/data/items?state=all&keyword=other").json()["items"] == []


def test_curocasts_settings_and_opml_live_in_the_page(web):
    kept = web.get("/curocast/data/settings").json()
    assert kept["new"] == {"importance": "medium", "keep_limit": 200} and kept["importance"] == ["high", "medium", "low"]
    assert web.post("/curocast/data/settings", json={"importance": "low"}, headers=ORIGIN).json()["new"]["importance"] == "low"
    assert web.post("/curocast/data/settings", json={"keep_limit": 3}, headers=ORIGIN).status_code == 400
    opml = b'<opml version="2.0"><body><outline text="Tech" title="Tech"><outline type="rss" text="Tech Daily" xmlUrl="https://tech.example/feed.xml"/></outline></body></opml>'
    done = web.post("/curocast/data/opml", content=opml, headers={**ORIGIN, "Content-Type": "text/x-opml"}).json()
    assert done == {"added": 1, "skipped": []}
    assert web.get("/curocast/data/side").json()["feeds"][0]["importance"] == "low"
    assert web.post("/curocast/data/opml", content=b"", headers=ORIGIN).status_code == 400


def test_opening_an_article_only_quiets_it_read_is_set_by_hand(web):
    """Curocast's one rule (István 2026-12-26): a click is not reading. Seen stops the count and the dot; read is by hand."""
    web.post("/curocast/data/add", json={"url": "tech.example/"}, headers=ORIGIN)
    first = web.get("/curocast/data/items?state=unread").json()["items"][0]
    seen = web.post(f"/curocast/data/items/{first['uid']}", json={"seen": True}, headers=ORIGIN).json()
    assert (seen["seen"], seen["read"]) == (True, False)
    side = web.get("/curocast/data/side").json()
    assert (side["unread"], side["feeds"][0]["unread"]) == (1, 1), "seen: not counted"
    assert first["uid"] in [i["uid"] for i in web.get("/curocast/data/items?state=unread").json()["items"]], "still listed as unread"
    assert web.post(f"/curocast/data/items/{first['uid']}", json={"read": True}, headers=ORIGIN).json()["read"] is True
    back = web.post(f"/curocast/data/items/{first['uid']}", json={"read": False}, headers=ORIGIN).json()
    assert (back["read"], back["seen"]) == (False, False), "marked unread by hand: it calls again"
    assert web.get("/curocast/data/side").json()["unread"] == 2
