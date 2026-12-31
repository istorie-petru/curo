"""What a feed is, so each kind is shown its own way (István 2026-12-31), and the addresses people type for social feeds.

Five shapes beside the podcasts (feed_sources.kind "podcast", podcasts.py):

- articles: blogs, newspapers, Substack, journals. A list and the quiet reader with the whole text (fulltext.py fetches the page when
  the feed sends only an excerpt).
- pictures: webcomics, art blogs, Tumblr, Flickr, Pixiv or DeviantArt through RSSHub. A grid of pictures and the picture viewer.
- episodes: webtoons, manga chapters, serial fiction (Royal Road, AO3). Picture episodes read in the scroll reader (comics.py), text
  ones in the reader with the next episode at its end; either can be listed in Tracker.
- videos: YouTube channels and playlists, PeerTube, Vimeo. Thumbnails only: a click opens the site, Curo has no video player (István
  2026-12-17, video-app plan shelved).
- posts: Mastodon and Bluesky accounts, subreddits, Lemmy communities. A timeline of whole posts with their pictures; posts only, never
  their comments.

`shape_of` guesses the shape from the address and what the feed holds; the feed's Details can pick another (feed_sources.shape_pick).
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from . import feed_parse

SHAPES = ("articles", "pictures", "episodes", "videos", "posts")

PICTURE_HOSTS = ("flickr.com", "deviantart.com", "pixiv.net", "artstation.com", "tumblr.com", "imgur.com", "behance.net", "500px.com")
EPISODE_HOSTS = ("royalroad.com", "archiveofourown.org", "webtoons.com", "tapas.io", "mangadex.org", "scribblehub.com", "wattpad.com",
                 "fanfiction.net", "mangaupdates.com", "comick.io", "globalcomix.com")
POST_HOSTS = ("bsky.app", "reddit.com", "lemmy.world", "lemmy.ml", "kbin.social", "mbin.social", "threads.net", "pixelfed.social")
VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com", "dailymotion.com", "odysee.com", "rumble.com", "nebula.tv")
_MASTODON_PATH = re.compile(r"^/(?:@[\w.-]+|users/[\w.-]+|tags/[\w-]+)(?:/tagged/[\w-]+)?\.rss$", re.IGNORECASE)
_LEMMY_PATH = re.compile(r"^/feeds/(?:c|u)/[\w.@-]+\.xml$", re.IGNORECASE)
_RSSHUB_PICTURES = re.compile(r"/(?:pixiv|deviantart|artstation|danbooru|yande|konachan|pinterest|instagram|behance|dribbble)/", re.IGNORECASE)
_RSSHUB_EPISODES = re.compile(r"/(?:webtoons|manga|mangadex|copymanga|dmzj|comic|tapas|royalroad|ao3)/", re.IGNORECASE)
_RSSHUB_VIDEOS = re.compile(r"/(?:youtube|bilibili/user/video|vimeo|peertube|twitch)/", re.IGNORECASE)


_EXCERPT = re.compile(r"(?:…|\.\.\.|\[…\]|\[\.\.\.\]|read more|continue reading)\W*$", re.IGNORECASE)


def _on(host: str, hosts: tuple[str, ...]) -> bool:
    return any(host == h or host.endswith("." + h) for h in hosts)


def shortcut(text: str) -> str:
    """The feed address behind what was typed, when it names a social account or a channel: "@me@mastodon.social", a Bluesky profile,
    "r/history", "!history@lemmy.world", a Lemmy community page, a YouTube channel or playlist page. Else the text as it came."""
    text = (text or "").strip()
    m = re.fullmatch(r"@?([\w.-]+)@([\w-]+(?:\.[\w-]+)+)", text)  # a fediverse account
    if m:
        return f"https://{m.group(2)}/@{m.group(1)}.rss"
    m = re.fullmatch(r"!([\w-]+)@([\w-]+(?:\.[\w-]+)+)", text)  # a Lemmy community
    if m:
        return f"https://{m.group(2)}/feeds/c/{m.group(1)}.xml?sort=New"
    m = re.fullmatch(r"/?r/([\w]+)/?", text)
    if m:
        return f"https://www.reddit.com/r/{m.group(1)}/.rss"
    url = text if urlparse(text).scheme else "https://" + text
    u = urlparse(url)
    host, path = (u.hostname or "").lower(), u.path or "/"
    if path.lower().endswith((".rss", ".xml", ".atom", "/rss", "/feed")):
        return text  # a feed address already
    if _on(host, ("bsky.app",)):
        m = re.match(r"^/profile/([^/]+)/?$", path)
        if m:
            return f"https://bsky.app/profile/{m.group(1)}/rss"
    if _on(host, ("reddit.com",)) and host not in ("redd.it",):
        m = re.match(r"^/(r|user|u)/([\w-]+)", path)
        if m and not path.endswith((".rss", ".xml")):
            kind = "r" if m.group(1) == "r" else "user"
            return f"https://www.reddit.com/{kind}/{m.group(2)}/.rss"
    if _on(host, ("youtube.com",)):
        query = parse_qs(u.query)
        if path.startswith("/playlist") and query.get("list"):
            return "https://www.youtube.com/feeds/videos.xml?playlist_id=" + quote(query["list"][0])
        m = re.match(r"^/channel/(UC[\w-]+)", path)
        if m:
            return "https://www.youtube.com/feeds/videos.xml?channel_id=" + m.group(1)
    m = re.match(r"^/c/([\w.-]+)/?$", path)  # a Lemmy community's page (lemmy.world/c/history)
    if m and not _on(host, ("youtube.com",)):
        return f"https://{host}/feeds/c/{m.group(1)}.xml?sort=New"
    m = re.match(r"^/@([\w.-]+)/?$", path)  # a Mastodon profile page
    if m and not _on(host, ("youtube.com", "medium.com", "tiktok.com", "threads.net")):
        return f"https://{host}/@{m.group(1)}.rss"
    return text


def by_address(url: str) -> str:
    """The shape an address tells by itself, or ""."""
    u = urlparse(url)
    host, path = (u.hostname or "").lower(), u.path or ""
    if _on(host, VIDEO_HOSTS) or (_on(host, ("rsshub.app",)) and _RSSHUB_VIDEOS.search(path)):
        return "videos"
    if _MASTODON_PATH.match(path) or _LEMMY_PATH.match(path) or _on(host, POST_HOSTS) or "/@" in path and path.endswith(".rss"):
        return "posts"
    if _on(host, EPISODE_HOSTS) or (_on(host, ("rsshub.app",)) and _RSSHUB_EPISODES.search(path)):
        return "episodes"
    if _on(host, PICTURE_HOSTS) or _RSSHUB_PICTURES.search(path):
        return "pictures"
    return ""


def shape_of(url: str, site: str, items: list[Any]) -> str:
    """The shape of a feed from its address, its site and what its newest items hold (feed_parse.Item: title, body, images, video)."""
    known = by_address(url) or by_address(site)
    if known:
        return known
    items = list(items)[:30]
    if not items:
        return "articles"
    n = len(items)
    if sum(1 for i in items if i.video) * 2 >= n:
        return "videos"
    if sum(1 for i in items if not (i.title or "").strip()) * 5 >= n * 3:
        return "posts"  # most have no title: short posts, as a fediverse account sends them
    many = sum(1 for i in items if len(i.images) >= 3)
    if many * 2 >= n:
        return "episodes"  # each item brings several pages: a webcomic sent whole
    texts = [feed_parse.plain(i.body or i.summary, 100_000) for i in items]
    lengths = sorted(len(x) for x in texts)
    pictured = sum(1 for i in items if i.images)
    excerpts = sum(1 for x in texts if _EXCERPT.search(x))
    if pictured * 3 >= n * 2 and lengths[n // 2] < 100 and excerpts * 3 < n:
        return "pictures"  # a picture and a caption: the picture is the post (a blog's excerpt under a header picture is longer)
    return "articles"


def shape(source: dict[str, Any] | Any) -> str:
    """The shape a source is shown in: the one picked in its Details, else the one guessed; a podcast is a podcast."""
    kind, pick, guess = source["kind"], source["shape_pick"], source["shape"]
    if kind == "podcast":
        return "podcast"
    return pick if pick in SHAPES else guess if guess in SHAPES else "articles"
