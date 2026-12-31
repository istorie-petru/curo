"""Webtoons and picture feeds in Curocast (István 2026-12-31): an article keeps its pictures, they come through Curo, the reader
shows an episode's pages with the episodes around it, and a feed listed in Tracker counts each episode read once."""

from __future__ import annotations

import pytest

from src import db
from src.plugins.curocast import comics, feed_parse, feeds
from tests.test_feeds import fake
from tests.test_music import client  # noqa: F401

ORIGIN = {"Origin": "http://testserver"}
TOON = "https://toons.example/rss"
PAGES = "".join(f'<img src="https://cdn.toons.example/ep2/{n:03}.jpg" alt="">' for n in range(1, 4))
RSS = f"""<?xml version="1.0"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"
 xmlns:media="http://search.yahoo.com/mrss/"><channel><title>Night Bloom</title><link>https://toons.example/night-bloom</link>
<item><title>Episode 2</title><guid>ep2</guid><link>https://toons.example/night-bloom/2</link><pubDate>Sat, 05 Dec 2026 10:00:00 +0000</pubDate>
<description>Short teaser</description><content:encoded><![CDATA[<p>Episode two.</p>{PAGES}<img src="https://feeds.feedburner.com/~r/x/~4/pixel" width="1" height="1">]]></content:encoded></item>
<item><title>Episode 1</title><guid>ep1</guid><link>https://toons.example/night-bloom/1</link><pubDate>Fri, 04 Dec 2026 10:00:00 +0000</pubDate>
<media:thumbnail url="https://cdn.toons.example/ep1/thumb.jpg"/><enclosure url="https://cdn.toons.example/ep1/cover.png" type="image/png" length="9"/></item>
</channel></rss>""".encode()


def test_an_item_keeps_its_pictures_in_order_without_trackers():
    feed = feed_parse.parse(RSS, TOON)
    two, one = feed.items
    assert two.images == [f"https://cdn.toons.example/ep2/{n:03}.jpg" for n in range(1, 4)], "the episode's pages, in order, no 1-pixel tracker"
    assert one.images == ["https://cdn.toons.example/ep1/thumb.jpg", "https://cdn.toons.example/ep1/cover.png"]
    assert two.audio_url == "" and not feed.podcast, "an image enclosure is no podcast"
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>A</title><entry><id>1</id><title>T</title><link href="https://a.example/1"/>
    <content type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml"><img src="/p/1.webp"/><img src="data:image/png;base64,AA"/></div></content></entry></feed>"""
    assert feed_parse.parse(atom, "https://a.example/feed").items[0].images == ["https://a.example/p/1.webp"]
    escaped = b"""<rss version="2.0"><channel><title>Art</title><item><guid>a</guid><title>A</title>
    <description>&lt;img data-src="https://art.example/a.jpg" src="https://art.example/lazy.gif"&gt;</description></item></channel></rss>"""
    assert feed_parse.parse(escaped).items[0].images == ["https://art.example/a.jpg"], "a lazy page's real picture"


@pytest.fixture
def web(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(feeds, "http_get", fake({TOON: RSS}))
    return client


def _follow(web) -> dict:
    made = web.post("/curocast/data/add", json={"url": TOON}, headers=ORIGIN).json()
    return made["feed"]


def test_a_picture_feed_shows_cards_and_its_pictures_come_through_curo(web, monkeypatch):
    feed = _follow(web)
    side = web.get("/curocast/data/side").json()
    assert next(f for f in side["feeds"] if f["uid"] == feed["uid"])["pictures"] is True
    items = web.get(f"/curocast/data/items?state=all&source={feed['uid']}").json()["items"]
    assert [(i["title"], i["pictures"]) for i in items] == [("Episode 2", 3), ("Episode 1", 2)]
    asked = []

    def get(url, referer):
        asked.append((url, referer))
        return (200, b"\x89PNG..", "image/png") if url.endswith("002.jpg") else (200, b"<svg/>", "image/svg+xml")
    monkeypatch.setattr(comics, "fetch", get)
    got = web.get(f"/curocast/data/items/{items[0]['uid']}/pictures/1")
    assert (got.status_code, got.headers["content-type"], got.content) == (200, "image/png", b"\x89PNG..")
    assert "private" in got.headers["cache-control"]
    assert asked == [("https://cdn.toons.example/ep2/002.jpg", "https://toons.example/")], "the site's own address as the Referer"
    assert web.get(f"/curocast/data/items/{items[0]['uid']}/pictures/0").status_code == 404, "an SVG is never passed on"
    assert web.get(f"/curocast/data/items/{items[0]['uid']}/pictures/9").status_code == 404
    assert web.get("/curocast/data/items/nope/pictures/0").status_code == 404


def test_the_reader_knows_the_episodes_around_one(web, monkeypatch):
    monkeypatch.setattr(comics, "fetch_ahead", lambda *a, **k: None)
    feed = _follow(web)
    two, one = web.get(f"/curocast/data/items?state=all&source={feed['uid']}").json()["items"]
    first = web.get(f"/curocast/data/items/{one['uid']}/episode").json()
    assert (first["title"], first["pictures"], first["previous"], first["next"], first["track_uid"]) == ("Episode 1", 2, "", two["uid"], "")
    last = web.get(f"/curocast/data/items/{two['uid']}/episode").json()
    assert (last["previous"], last["next"]) == (one["uid"], "")


def test_a_feed_listed_in_tracker_counts_each_episode_read_once(web, tmp_path):
    feed = _follow(web)
    listed = web.put(f"/curocast/data/feeds/{feed['uid']}/track", json={"kind": "manga"}, headers=ORIGIN).json()
    assert listed["track_title"] == "Night Bloom"
    track = listed["track_uid"]
    with db.connect(tmp_path / "c.sqlite") as conn:
        entry = db.get_citation_raw(conn, track)
    assert (entry["type"], entry["status"], entry.get("progress") or 0) == ("manga", "current", 0)
    two, one = web.get(f"/curocast/data/items?state=all&source={feed['uid']}").json()["items"]
    for _ in range(2):  # read, unread, read again: one chapter
        web.post(f"/curocast/data/items/{one['uid']}", json={"read": True}, headers=ORIGIN)
        web.post(f"/curocast/data/items/{one['uid']}", json={"read": False}, headers=ORIGIN)
    web.post(f"/curocast/data/items/{two['uid']}", json={"seen": True}, headers=ORIGIN)
    with db.connect(tmp_path / "c.sqlite") as conn:
        assert db.get_citation_raw(conn, track)["progress"] == 1, "opening is not reading; reading again does not count again"
    found = web.get(f"/curocast/data/tracked/{track}").json()
    assert (found["source"], found["next"]["uid"], found["newest"]["uid"]) == (feed["uid"], one["uid"], two["uid"])
    web.post("/curocast/data/read-all", json={"source": feed["uid"]}, headers=ORIGIN)
    with db.connect(tmp_path / "c.sqlite") as conn:
        assert db.get_citation_raw(conn, track)["progress"] == 1, "catching up with Mark all read counts nothing"
    again = web.put(f"/curocast/data/feeds/{feed['uid']}/track", json={"kind": "comic"}, headers=ORIGIN).json()
    assert again["track_uid"] == track, "listed again, the same entry"
    assert web.delete(f"/curocast/data/feeds/{feed['uid']}/track", headers=ORIGIN).json()["track_uid"] == ""
    assert web.get(f"/curocast/data/tracked/{track}").status_code == 404
    with db.connect(tmp_path / "c.sqlite") as conn:
        assert db.get_citation_raw(conn, track) is not None, "the entry stays"
    assert web.put(f"/curocast/data/feeds/{feed['uid']}/track", json={"kind": "film"}, headers=ORIGIN).status_code == 400


def test_an_entry_of_the_same_name_is_taken_up(web, tmp_path):
    from src import api_library

    with db.connect(tmp_path / "c.sqlite") as conn:
        mine = api_library.save_entry(conn, entry={"type": "manga", "title": "Night Bloom"})["uid"]
        api_library.set_tracking(conn, uid=mine, status="finished", progress=40)
    feed = _follow(web)
    listed = web.put(f"/curocast/data/feeds/{feed['uid']}/track", json={}, headers=ORIGIN).json()
    assert listed["track_uid"] == mine
    with db.connect(tmp_path / "c.sqlite") as conn:
        assert db.get_citation_raw(conn, mine)["status"] == "finished", "an entry already further keeps its status"


def test_pages_are_fetched_ahead_once_and_kept(web, monkeypatch, tmp_path):
    feed = _follow(web)
    two = web.get(f"/curocast/data/items?state=all&source={feed['uid']}").json()["items"][0]
    asked = []

    def get(url, referer):
        asked.append(url)
        return (200, b"page " + url[-7:].encode(), "image/jpeg") if not url.endswith("003.jpg") else (404, b"", "")
    monkeypatch.setattr(comics, "fetch", get)
    with db.connect(tmp_path / "c.sqlite") as conn:
        comics.fetch_ahead(conn, two["uid"], wait=True)
    assert sorted(asked) == [f"https://cdn.toons.example/ep2/{n:03}.jpg" for n in range(1, 4)]
    asked.clear()
    assert web.get(f"/curocast/data/items/{two['uid']}/pictures/0").content == b"page 001.jpg"
    assert asked == [], "a kept page costs the site nothing"
    assert web.get(f"/curocast/data/items/{two['uid']}/pictures/2").status_code == 404
    assert asked == ["https://cdn.toons.example/ep2/003.jpg"], "a page that did not come is asked again"
    with db.connect(tmp_path / "c.sqlite") as conn:
        base = comics._folder(conn)
    (base / "gone-article").mkdir()
    monkeypatch.setattr(comics, "KEEP_EPISODES", 5)
    one = web.get(f"/curocast/data/items?state=all&source={feed['uid']}").json()["items"][1]
    with db.connect(tmp_path / "c.sqlite") as conn:
        comics.fetch_ahead(conn, one["uid"], wait=True)
    assert sorted(p.name for p in base.iterdir()) == sorted([one["uid"], two["uid"]]), "an article no longer kept leaves the folder"


def test_the_reader_keeps_its_place_and_reads_with_the_library_readers_settings(web, monkeypatch):
    monkeypatch.setattr(comics, "fetch_ahead", lambda *a, **k: None)
    feed = _follow(web)
    two = web.get(f"/curocast/data/items?state=all&source={feed['uid']}").json()["items"][0]
    first = web.get(f"/curocast/data/items/{two['uid']}/episode").json()
    assert first["place"] == 0 and first["reader"]["values"] == {"theme": "app", "brightness": "100", "margin": "6", "zoom": "100"}
    assert ["sepia", "Sepia"] in first["reader"]["choices"]["theme"]
    assert web.post(f"/curocast/data/items/{two['uid']}/place", json={"fraction": 0.4567}, headers=ORIGIN).json() == {"place": 0.4567}
    for bad in ({"fraction": 2}, {"fraction": "x"}, {"fraction": True}, {}):
        assert web.post(f"/curocast/data/items/{two['uid']}/place", json=bad, headers=ORIGIN).status_code == 400
    saved = web.post("/curocast/data/reader", json={"theme": "sepia", "margin": "10", "font": "mono", "brightness": "7", "zoom": "150"}, headers=ORIGIN).json()
    assert saved["values"] == {"theme": "sepia", "brightness": "100", "margin": "10", "zoom": "150"}, "only its four, and only allowed values"
    assert web.post("/curocast/data/reader", json={"zoom": "999"}, headers=ORIGIN).json()["values"]["zoom"] == "150"
    assert ["300", "300%"] in saved["choices"]["zoom"]
    again = web.get(f"/curocast/data/items/{two['uid']}/episode").json()
    assert (again["place"], again["reader"]["values"]["theme"]) == (0.4567, "sepia")
