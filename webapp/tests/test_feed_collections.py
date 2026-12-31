"""Curocast's collections (István 2026-12-26): one stream from several sources, articles and episodes together; a source may sit in
several collections, and the keyword folders became collections."""

from __future__ import annotations

import sqlite3

from src.plugins.curocast import collections as feeds_collections
from tests.test_music import client  # noqa: F401
from tests.test_podcasts import ORIGIN, SHOW, web  # noqa: F401

TECH = "https://tech.example/feed.xml"


def _two(web) -> tuple[dict, dict]:  # noqa: F811
    show = web.post("/curocast/data/add", json={"url": SHOW}, headers=ORIGIN).json()["feed"]
    tech = web.post("/curocast/data/add", json={"url": TECH}, headers=ORIGIN).json()["feed"]
    return show, tech


def test_a_collection_streams_articles_and_episodes_together(web):  # noqa: F811
    show, tech = _two(web)
    made = web.post("/curocast/data/collections", json={"name": " Morning  news ", "sources": [show["uid"], tech["uid"], "gone"]}, headers=ORIGIN)
    assert made.status_code == 201
    news = made.json()
    assert (news["name"], sorted(news["sources"]), news["new"]) == ("Morning news", sorted([show["uid"], tech["uid"]]), 5)
    assert web.post("/curocast/data/collections", json={"name": "morning news"}, headers=ORIGIN).status_code == 409
    got = web.get(f"/curocast/data/collections/{news['uid']}/items").json()["items"]
    assert {i["kind"] for i in got} == {"article", "episode"}
    assert [i["published"] for i in got] == sorted((i["published"] for i in got), reverse=True), "newest first, both kinds in one line"
    episode = next(i for i in got if i["kind"] == "episode")
    assert episode["show_title"] == "History Hour" and "duration" in episode and "audio_url" not in episode
    queue = web.get(f"/curocast/data/collections/{news['uid']}/items?only=episodes").json()["items"]
    assert [e["title"] for e in queue] == ["Ep 1: Troy", "Ep 2: Dacia", "Ep 3: Rome"], "Play the new episodes: oldest first, only with audio"
    side = web.get("/curocast/data/side").json()
    assert [c["name"] for c in side["collections"]] == ["Morning news"]


def test_mark_all_read_reads_the_articles_and_quiets_the_episodes(web):  # noqa: F811
    show, tech = _two(web)
    news = web.post("/curocast/data/collections", json={"name": "News", "sources": [show["uid"], tech["uid"]]}, headers=ORIGIN).json()
    assert web.post(f"/curocast/data/collections/{news['uid']}/read-all", headers=ORIGIN).json() == {"marked": 5}
    left = web.get(f"/curocast/data/collections/{news['uid']}/items").json()["items"]
    assert all(i["kind"] == "episode" and not i["new"] and not i["read"] for i in left), "episodes stay to be heard, quiet"
    assert web.get("/curocast/data/side").json()["collections"][0]["new"] == 0


def test_a_source_sits_in_several_collections_and_leaving_one_keeps_it_followed(web):  # noqa: F811
    show, tech = _two(web)
    news = web.post("/curocast/data/collections", json={"name": "News", "sources": [tech["uid"]]}, headers=ORIGIN).json()
    history = web.post("/curocast/data/collections", json={"name": "History"}, headers=ORIGIN).json()
    put = web.put(f"/curocast/data/feeds/{show['uid']}/collections", json={"collections": [news["uid"], history["uid"], "nope"]}, headers=ORIGIN).json()
    assert sorted(put["collections"]) == sorted([news["uid"], history["uid"]])
    renamed = web.patch(f"/curocast/data/collections/{history['uid']}", json={"name": "Past", "sources": []}, headers=ORIGIN).json()
    assert (renamed["name"], renamed["sources"]) == ("Past", [])
    assert web.delete(f"/curocast/data/collections/{news['uid']}", headers=ORIGIN).status_code == 200
    assert web.get(f"/curocast/data/collections/{news['uid']}/items").status_code == 404
    assert len(web.get("/curocast/data/side").json()["shows"]) == 1, "the sources stay followed"


def test_each_keyword_becomes_a_collection_once():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE feed_sources (uid TEXT PRIMARY KEY, keyword TEXT, deleted_at TEXT DEFAULT '', created_at TEXT DEFAULT '')")
    conn.executemany("INSERT INTO feed_sources (uid, keyword) VALUES (?, ?)", [("a", "news"), ("b", "News "), ("c", ""), ("d", "history")])
    feeds_collections.tables(conn)
    feeds_collections.tables(conn)
    rows = conn.execute("SELECT c.name, GROUP_CONCAT(cs.source_uid) FROM feed_collections c JOIN feed_collection_sources cs ON cs.collection_uid = c.uid "
                        "GROUP BY c.uid ORDER BY c.name").fetchall()
    assert [(r[0], sorted(r[1].split(","))) for r in rows] == [("History", ["d"]), ("News", ["a", "b"])]


def test_keywords_bring_feeds_by_themselves_and_an_icon_is_kept(web):  # noqa: F811
    """István 2026-12-31: a collection's keywords gather every feed or podcast filed under them, now and when followed later."""
    show, tech = _two(web)
    assert web.patch(f"/curocast/data/feeds/{tech['uid']}", json={"keyword": "Tech"}, headers=ORIGIN).status_code == 200
    made = web.post("/curocast/data/collections", json={"name": "Tech", "icon": "cpu", "keywords": [" TECH ", "tech", "science"]}, headers=ORIGIN).json()
    assert (made["icon"], made["keywords"], made["sources"], made["by_keyword"]) == ("cpu", ["tech", "science"], [], [tech["uid"]])
    assert made["new"] > 0
    got = web.get(f"/curocast/data/collections/{made['uid']}/items").json()["items"]
    assert got and {i["source"] for i in got} == {tech["uid"]}
    # Picked by hand as well: listed once, among the picked ones.
    both = web.patch(f"/curocast/data/collections/{made['uid']}", json={"add": [tech["uid"], show["uid"]]}, headers=ORIGIN).json()
    assert (sorted(both["sources"]), both["by_keyword"]) == (sorted([tech["uid"], show["uid"]]), [])
    left = web.patch(f"/curocast/data/collections/{made['uid']}", json={"leave": [tech["uid"], show["uid"]], "icon": ""}, headers=ORIGIN).json()
    assert (left["sources"], left["by_keyword"], left["icon"]) == ([], [tech["uid"]], ""), "a keyword's feed stays while its keyword fits"
    assert web.post(f"/curocast/data/collections/{made['uid']}/read-all", headers=ORIGIN).json()["marked"] > 0
    assert web.get("/curocast/data/side").json()["collections"][0]["new"] == 0
    assert web.patch(f"/curocast/data/collections/{made['uid']}", json={"icon": "<svg>"}, headers=ORIGIN).status_code == 400
    assert web.patch(f"/curocast/data/collections/{made['uid']}", json={"keywords": [f"w{n}" for n in range(21)]}, headers=ORIGIN).status_code == 400
    gone = web.patch(f"/curocast/data/collections/{made['uid']}", json={"keywords": "science, history"}, headers=ORIGIN).json()
    assert (gone["keywords"], gone["by_keyword"]) == (["science", "history"], [])


def test_the_icon_and_keyword_columns_come_with_migration_five():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE feed_sources (uid TEXT PRIMARY KEY, keyword TEXT, deleted_at TEXT DEFAULT '', created_at TEXT DEFAULT '')")
    feeds_collections.tables(conn)
    feeds_collections.own_columns(conn)
    feeds_collections.own_columns(conn)
    assert {"icon", "keywords"} <= {r[1] for r in conn.execute("PRAGMA table_info(feed_collections)")}


def test_a_feed_or_show_is_pinned_to_the_sidebar(web):  # noqa: F811
    """István 2026-12-31: with ~50 sources only the pinned favourites stay in the sidebar."""
    show, tech = _two(web)
    assert web.patch(f"/curocast/data/feeds/{tech['uid']}", json={"pinned": True}, headers=ORIGIN).json()["pinned"] is True
    assert web.patch(f"/curocast/data/feeds/{show['uid']}", json={"pinned": "yes"}, headers=ORIGIN).status_code == 400
    side = web.get("/curocast/data/side").json()
    assert [f["pinned"] for f in side["feeds"]] == [True] and side["shows"][0]["pinned"] is False
    assert web.patch(f"/curocast/data/feeds/{tech['uid']}", json={"title": "Tech"}, headers=ORIGIN).json()["pinned"] is True, "other changes keep the pin"


def test_home_counts_the_week_the_listening_and_the_busiest_feed():
    from datetime import datetime

    from src.plugins.curocast import db as curocast_db, feeds

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for _n, _what, step in curocast_db.DB.migrations:
        step(conn)
    conn.execute("INSERT INTO feed_sources (uid, url, title, kind, created_at) VALUES ('a', 'https://a.example/f', 'Aeon', 'articles', '2026-12-01'), "
                 "('b', 'https://b.example/f', 'Bellingcat', 'articles', '2026-12-01'), ('p', 'https://p.example/f', 'History Hour', 'podcast', '2026-12-01')")
    rows = [("a1", "a", "2026-12-31T08:00:00Z", "", 0, 0, 0, ""), ("a2", "a", "2026-12-30T08:00:00Z", "", 0, 0, 0, ""), ("b1", "b", "2026-12-28T08:00:00Z", "", 0, 0, 0, ""),
            ("old", "b", "2026-12-01T08:00:00Z", "", 0, 0, 0, ""),
            ("e1", "p", "2026-12-30T08:00:00Z", "https://p.example/1.mp3", 1800, 600, 0, ""),  # 20 min left
            ("e2", "p", "2026-12-29T08:00:00Z", "https://p.example/2.mp3", 1200, 1200, 1, "2026-12-30T09:00:00Z")]  # heard this week
    for uid, src, at, audio, dur, pos, played, heard in rows:
        conn.execute("INSERT INTO feed_items (uid, source_uid, guid, fetched_at, published, audio_url, duration, position, played, heard_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (uid, src, uid, at, at, audio, dur, pos, played, heard))
    st = feeds.home_stats(conn, now=datetime(2026, 12, 31, 12, 0))
    assert [d["articles"] for d in st["days"]] == [0, 0, 0, 1, 0, 1, 1] and st["days"][-1]["day"] == "2026-12-31"
    assert (st["today"], st["week"]) == (1, 3), "the article from the first of the month is not this week's"
    assert (st["episodes_waiting"], st["seconds_left"], st["seconds_heard_week"]) == (1, 1200, 1200)
    assert st["busiest"] == {"uid": "a", "title": "Aeon", "articles": 2}
