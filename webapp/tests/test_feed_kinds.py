"""Each kind of feed shown its own way (István 2026-12-31): what a feed is (kinds.py), the social addresses people type, and the whole
text of an article, safe to show (fulltext.py), fetched from its page when the feed sends an excerpt."""

from __future__ import annotations

import json

import pytest

from src.plugins.curocast import feed_parse, feeds, fulltext, kinds
from tests.test_feeds import fake
from tests.test_music import client  # noqa: F401

ORIGIN = {"Origin": "http://testserver"}

YOUTUBE = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"
 xmlns:media="http://search.yahoo.com/mrss/"><title>History Matters</title><link rel="alternate" href="https://www.youtube.com/channel/UCabc"/>
<entry><id>yt:video:aaa</id><yt:videoId>aaa</yt:videoId><title>The fall of Rome</title><link rel="alternate" href="https://www.youtube.com/watch?v=aaa"/>
<published>2026-12-30T10:00:00+00:00</published><media:group><media:title>The fall of Rome</media:title>
<media:thumbnail url="https://i.ytimg.com/vi/aaa/hqdefault.jpg" width="480" height="360"/><media:description>Why it fell.</media:description></media:group></entry>
</feed>"""

MASTODON = b"""<?xml version="1.0"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>Ana</title>
<link>https://mastodon.social/@ana</link>
<item><guid>https://mastodon.social/@ana/1</guid><link>https://mastodon.social/@ana/1</link><pubDate>Wed, 30 Dec 2026 10:00:00 +0000</pubDate>
<description>&lt;p&gt;Found a 1848 &lt;a href="https://archive.example/map"&gt;map&lt;/a&gt; today&lt;/p&gt;&lt;script&gt;steal()&lt;/script&gt;</description>
<media:content url="https://files.mastodon.social/a.png" type="image/png" medium="image"/></item>
<item><guid>https://mastodon.social/@ana/2</guid><link>https://mastodon.social/@ana/2</link><pubDate>Tue, 29 Dec 2026 10:00:00 +0000</pubDate>
<description>&lt;p&gt;Second post&lt;/p&gt;</description></item>
</channel></rss>"""

REDDIT = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>History</title>
<entry><id>t3_x</id><title>Roman roads still used</title><link href="https://www.reddit.com/r/history/comments/x/roman/"/><updated>2026-12-30T10:00:00+00:00</updated>
<content type="html">&lt;!-- SC_OFF --&gt;&lt;div class="md"&gt;&lt;p&gt;Some are 2000 years old.&lt;/p&gt;&lt;/div&gt;&lt;!-- SC_ON --&gt; &amp;#32; submitted by &amp;#32; &lt;a href="https://www.reddit.com/user/x"&gt; /u/x &lt;/a&gt; &lt;span&gt;&lt;a href="https://www.reddit.com/r/history/comments/x/"&gt;[comments]&lt;/a&gt;&lt;/span&gt;</content></entry>
</feed>"""

BLOG_EXCERPT = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Slow History</title><link>https://slow.example</link>
<item><guid>s1</guid><title>On archives</title><link>https://slow.example/archives</link><pubDate>Wed, 30 Dec 2026 10:00:00 +0000</pubDate>
<description>&lt;img src="https://slow.example/head.jpg"&gt;&lt;p&gt;Archives keep more than they show [&#8230;]&lt;/p&gt;</description></item>
<item><guid>s2</guid><title>On maps</title><link>https://slow.example/maps</link><pubDate>Tue, 29 Dec 2026 10:00:00 +0000</pubDate>
<description>&lt;img src="https://slow.example/maps.jpg"&gt;&lt;p&gt;Maps lie a little, always, and that is a long story that goes on for a while longer than this.&lt;/p&gt;</description></item>
</channel></rss>"""

PAGE = ("<html><head><title>On archives</title><meta property='og:title' content='On archives'></head><body>"
        "<nav><a href='/'>Home</a> <a href='/about'>About</a></nav><div class='layout'><aside>Popular posts</aside><article><h1>On archives</h1>"
        + "".join(f"<p>Paragraph {n}: archives keep more than they show, and every box holds letters nobody has read for a century.</p>" for n in range(12))
        + "<p><img src='/fig1.jpg' alt='A box of letters'></p><div class='share-buttons'>Share on everything</div></article></div>"
        "<footer>Copyright</footer><script>track()</script></body></html>").encode()


def test_shortcuts_find_the_social_and_channel_feeds():
    assert kinds.shortcut("@ana@mastodon.social") == "https://mastodon.social/@ana.rss"
    assert kinds.shortcut("https://mastodon.social/@ana") == "https://mastodon.social/@ana.rss"
    assert kinds.shortcut("https://bsky.app/profile/ana.bsky.social") == "https://bsky.app/profile/ana.bsky.social/rss"
    assert kinds.shortcut("r/history") == "https://www.reddit.com/r/history/.rss"
    assert kinds.shortcut("https://www.reddit.com/r/AskHistorians/top/") == "https://www.reddit.com/r/AskHistorians/.rss"
    assert kinds.shortcut("!history@lemmy.world") == "https://lemmy.world/feeds/c/history.xml?sort=New"
    assert kinds.shortcut("https://lemmy.world/c/history") == "https://lemmy.world/feeds/c/history.xml?sort=New"
    assert kinds.shortcut("https://www.youtube.com/channel/UCabc") == "https://www.youtube.com/feeds/videos.xml?channel_id=UCabc"
    assert kinds.shortcut("https://www.youtube.com/playlist?list=PL1") == "https://www.youtube.com/feeds/videos.xml?playlist_id=PL1"
    assert kinds.shortcut("https://www.youtube.com/@history") == "https://www.youtube.com/@history", "a handle page: its own feed link is found on it"
    assert kinds.shortcut("blog.example") == "blog.example"


def _shape(url: str, data: bytes) -> str:
    feed = feed_parse.parse(data, url)
    return kinds.shape_of(url, feed.site_url, feed.items)


def test_each_kind_is_told_apart():
    assert _shape("https://www.youtube.com/feeds/videos.xml?channel_id=UCabc", YOUTUBE) == "videos"
    assert _shape("https://tube.example/feeds/videos.xml", YOUTUBE.replace(b"www.youtube.com", b"tube.example")) == "videos", "yt:videoId alone tells it"
    assert _shape("https://mastodon.social/@ana.rss", MASTODON) == "posts"
    assert _shape("https://social.example/feed", MASTODON.replace(b"mastodon.social", b"social.example")) == "posts", "posts without titles"
    assert _shape("https://www.reddit.com/r/history/.rss", REDDIT) == "posts"
    assert _shape("https://lemmy.world/feeds/c/history.xml", REDDIT) == "posts"
    assert _shape("https://www.royalroad.com/fiction/syndication/1", BLOG_EXCERPT) == "episodes"
    assert _shape("https://slow.example/feed", BLOG_EXCERPT) == "articles", "a blog with a picture on every post is still a blog"
    art = b"""<rss version="2.0"><channel><title>Sketches</title>""" + b"".join(
        f"""<item><guid>{n}</guid><title>Sketch {n}</title><link>https://art.example/{n}</link><description>&lt;img src="https://art.example/{n}.jpg"&gt;Ink.</description></item>""".encode()
        for n in range(6)) + b"</channel></rss>"
    assert _shape("https://art.example/rss", art) == "pictures"
    assert _shape("https://someone.tumblr.com/rss", BLOG_EXCERPT) == "pictures"
    assert kinds.shape({"kind": "podcast", "shape": "articles", "shape_pick": ""}) == "podcast"
    assert kinds.shape({"kind": "articles", "shape": "articles", "shape_pick": "posts"}) == "posts", "the Details' pick wins"


def test_the_text_is_cleaned_into_a_safe_tree():
    pictures: list[str] = []
    tree = fulltext.clean('<p onclick="x()">Hi <b>there</b> <a href="/x">in</a> <a href="javascript:alert(1)">js</a></p><script>bad()</script>'
                          '<iframe src="https://evil.example"></iframe><img src="a.jpg" alt="A"><style>p{}</style><div>loose<br><br>next</div>',
                          "https://ex.example/post", pictures)
    flat = json.dumps(tree)
    assert "bad()" not in flat and "evil" not in flat and "javascript" not in flat and "onclick" not in flat and "p{}" not in flat
    assert tree[0] == ["p", {}, ["Hi ", ["strong", {}, ["there"]], " ", ["a", {"href": "https://ex.example/x"}, ["in"]], " js"]]
    assert ["img", {"n": 0, "alt": "A"}, []] in tree[1][2] and pictures == ["https://ex.example/a.jpg"], "a picture is a number in the item's list"
    assert [b[2] for b in tree[-2:]] == [["loose"], ["next"]], "a div's lines become paragraphs"


def test_the_article_is_found_in_its_page():
    pictures: list[str] = []
    title, tree = fulltext.extract(PAGE.decode(), "https://slow.example/archives", pictures)
    flat = json.dumps(tree)
    assert title == "On archives"
    assert "Paragraph 0" in flat and "Paragraph 11" in flat
    assert "Popular posts" not in flat and "Copyright" not in flat and "Share on" not in flat and "Home" not in flat and "track()" not in flat
    assert tree[0][0] == "p", "the page's own title is not repeated"
    assert pictures == ["https://slow.example/fig1.jpg"]


@pytest.fixture
def web(client, monkeypatch):  # noqa: F811
    routes = {"https://slow.example/feed": BLOG_EXCERPT, "https://slow.example/archives": PAGE, "https://mastodon.social/@ana.rss": MASTODON,
              "https://www.youtube.com/feeds/videos.xml?channel_id=UCabc": YOUTUBE}
    getter = fake(routes)
    monkeypatch.setattr(feeds, "http_get", getter)
    client.calls = getter.calls
    return client


def _follow(web, url: str) -> dict:
    got = web.post("/curocast/data/add", json={"url": url}, headers=ORIGIN).json()
    assert "feed" in got, got
    return got["feed"]


def test_an_excerpt_reads_whole_from_its_page_once(web):
    feed = _follow(web, "https://slow.example/feed")
    assert feed["shape"] == "articles" and feed["pictures"] is False, "a blog with a header picture shows as a list, not cards"
    first = web.get(f"/curocast/data/items?state=all&source={feed['uid']}").json()["items"][0]
    assert first["title"] == "On archives" and first["shape"] == "articles"
    got = web.get(f"/curocast/data/items/{first['uid']}/text").json()
    assert got["from"] == "page" and got["words"] > 150 and "Paragraph 5" in json.dumps(got["blocks"])
    asked = len(web.calls)
    again = web.get(f"/curocast/data/items/{first['uid']}/text").json()
    assert again["blocks"] == got["blocks"] and len(web.calls) == asked, "the page is fetched once, then kept"
    phone = web.get("/api/v1/feeds/items?state=all", headers={"Authorization": "Bearer nope"})
    assert phone.status_code in (401, 403)


def test_posts_come_whole_and_videos_never_fetch_a_page(web):
    posts = _follow(web, "@ana@mastodon.social")
    assert posts["url"] == "https://mastodon.social/@ana.rss" and posts["shape"] == "posts"
    items = web.get(f"/curocast/data/items?state=all&source={posts['uid']}").json()["items"]
    assert items[0]["blocks"][0][2][1] == ["a", {"href": "https://archive.example/map"}, ["map"]]
    assert "steal" not in json.dumps(items[0]["blocks"]) and items[0]["pictures"] == 1
    videos = _follow(web, "https://www.youtube.com/channel/UCabc")
    assert videos["shape"] == "videos"
    video = web.get(f"/curocast/data/items?state=all&source={videos['uid']}").json()["items"][0]
    asked = len(web.calls)
    assert web.get(f"/curocast/data/items/{video['uid']}/text").json()["from"] in ("", "feed") and len(web.calls) == asked
    changed = web.patch(f"/curocast/data/feeds/{videos['uid']}", json={"shape_pick": "articles"}, headers=ORIGIN).json()
    assert (changed["shape"], changed["shape_pick"]) == ("articles", "articles")
    assert web.patch(f"/curocast/data/feeds/{videos['uid']}", json={"shape_pick": "films"}, headers=ORIGIN).status_code == 400
    back = web.patch(f"/curocast/data/feeds/{videos['uid']}", json={"shape_pick": ""}, headers=ORIGIN).json()
    assert back["shape"] == "videos"



def test_a_feed_takes_a_picture_and_a_pace_of_its_own(web):
    """Details (István 2026-12-31): a picture picked by hand wins over the letter and stays until removed; how often it is fetched can be picked."""
    import io

    from PIL import Image

    feed = _follow(web, "https://slow.example/feed")
    assert feed["own_picture"] is False and feed["every_pick"] == 0 and feed["interval_min"] >= 15
    url = f"/curocast/data/feeds/{feed['uid']}/picture"
    assert web.get(url).status_code == 404
    assert web.put(url, content=b"not a picture", headers=ORIGIN).status_code == 400
    png = io.BytesIO()
    Image.new("RGB", (900, 500), (200, 40, 40)).save(png, "PNG")
    got = web.put(url, content=png.getvalue(), headers={**ORIGIN, "Content-Type": "image/png"}).json()
    assert got["own_picture"] is True and got["has_image"] is True
    shown = web.get(url)
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/webp"
    assert Image.open(io.BytesIO(shown.content)).size == (600, 333), "kept no larger than 600"
    side = web.get("/curocast/data/side").json()
    assert next(f for f in side["feeds"] if f["uid"] == feed["uid"])["own_picture"] is True
    web.post(f"/curocast/data/feeds/{feed['uid']}/refresh", headers=ORIGIN)
    assert web.get(url).status_code == 200, "a fetch never takes the picture away"
    assert web.delete(url, headers=ORIGIN).json()["own_picture"] is False and web.get(url).status_code == 404

    hourly = web.patch(f"/curocast/data/feeds/{feed['uid']}", json={"every_pick": 60}, headers=ORIGIN).json()
    assert hourly["every_pick"] == 60
    for wrong in (7, "60", True):
        assert web.patch(f"/curocast/data/feeds/{feed['uid']}", json={"every_pick": wrong}, headers=ORIGIN).status_code == 400
    web.post(f"/curocast/data/feeds/{feed['uid']}/refresh", headers=ORIGIN)
    assert web.get("/curocast/data/side").json()["feeds"][0]["interval_min"] == 60, "the next fetch keeps the picked pace"
