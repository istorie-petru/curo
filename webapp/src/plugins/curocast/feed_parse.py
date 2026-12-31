"""Reading a feed: RSS 2.0, RSS 1.0 and Atom into plain items, finding the feed behind a page, and OPML.

Pure functions, no network. Only the title and the first lines of each article are kept (features/rss-reader.md). A podcast is
a feed whose items carry an audio enclosure: the item keeps the audio's address, type, size and length, the feed its picture and
author (Apple's itunes: names and the Podcasting 2.0 ones are read by their local name, whatever namespace they use).
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse

SUMMARY = 400
_TAGS = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")
_LINK = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_ATTR = re.compile(r'([\w:-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')
FEED_TYPES = ("application/rss+xml", "application/atom+xml", "application/feed+json", "application/xml", "text/xml")


@dataclass
class Item:
    guid: str
    title: str = ""
    link: str = ""
    author: str = ""
    published: str = ""
    summary: str = ""
    audio_url: str = ""
    audio_type: str = ""
    audio_bytes: int = 0
    duration: int = 0  # seconds, 0 when the feed does not say
    images: list[str] = field(default_factory=list)  # the item's pictures in order: a webcomic episode's pages, an art feed's picture
    body: str = ""  # the item's own markup, whole (content:encoded, Atom content, else the description): fulltext.clean makes it safe
    video: bool = False  # the item is a video (YouTube, PeerTube, Vimeo...): kinds.shape_of shows the feed as videos


@dataclass
class Feed:
    title: str = ""
    site_url: str = ""
    items: list[Item] = field(default_factory=list)
    image: str = ""
    author: str = ""
    about: str = ""

    @property
    def podcast(self) -> bool:
        """A feed is a podcast when at least one of its items carries audio."""
        return any(i.audio_url for i in self.items)


class FeedError(ValueError):
    pass


def plain(text: str | None, most: int = SUMMARY) -> str:
    """Text without tags, entities or runs of space, cut at a word boundary."""
    out = _SPACE.sub(" ", html.unescape(_TAGS.sub(" ", html.unescape(text or "")))).strip()
    if len(out) <= most:
        return out
    return out[:most].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def when(text: str | None) -> str:
    """A date from a feed as UTC text such as 2026-12-06T09:30:00; empty when it cannot be read."""
    text = (text or "").strip()
    if not text:
        return ""
    try:
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return ""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def _name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _children(node: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in node if _name(c.tag) == name]


def _text(node: ET.Element, *names: str) -> str:
    for name in names:
        for child in _children(node, name):
            value = "".join(child.itertext()).strip()
            if value:
                return value
    return ""


AUDIO_EXTENSIONS = (".mp3", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wav", ".flac", ".mp4")


def duration(text: str | None) -> int:
    """itunes:duration as seconds: "3725", "62:05" or "1:02:05"; 0 when it cannot be read."""
    parts = (text or "").strip().split(":")
    try:
        numbers = [float(p) for p in parts]
    except ValueError:
        return 0
    if not numbers or len(numbers) > 3 or any(n < 0 for n in numbers):
        return 0
    seconds = 0.0
    for n in numbers:
        seconds = seconds * 60 + n
    return int(seconds)


def _audio(node: ET.Element, base: str) -> tuple[str, str, int]:
    """The first audio enclosure of an item (RSS enclosure, or an Atom link rel="enclosure"): address, type, size in bytes."""
    for child in node:
        name = _name(child.tag)
        if name == "enclosure":
            url, kind, size = child.get("url", ""), child.get("type", ""), child.get("length", "")
        elif name == "link" and child.get("rel") == "enclosure":
            url, kind, size = child.get("href", ""), child.get("type", ""), child.get("length", "")
        else:
            continue
        url = urljoin(base, url.strip())
        path = urlparse(url).path.lower()
        if url.startswith(("http://", "https://")) and (kind.lower().startswith("audio/") or (not kind and path.endswith(AUDIO_EXTENSIONS))):
            return url, kind.lower(), int(size) if size.strip().isdigit() else 0
    return "", "", 0


def _image(node: ET.Element, base: str) -> str:
    """The feed's picture: itunes:image href, else the RSS <image><url>, else Atom's logo or icon."""
    for child in node:
        if _name(child.tag) == "image" and child.get("href"):
            return urljoin(base, child.get("href", "").strip())
    for child in _children(node, "image"):
        url = _text(child, "url")
        if url:
            return urljoin(base, url)
    found = _text(node, "logo", "icon")
    return urljoin(base, found) if found else ""


IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif")
MOST_IMAGES = 300  # a long webtoon episode is sliced in 50 to 150 pictures
_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_SMALL = re.compile(r"(?:feeds\.feedburner|pixel\.|/pixel|tracking|/1x1|spacer\.|emoji|gravatar\.com/avatar)", re.IGNORECASE)


def _is_image(url: str, kind: str = "", medium: str = "") -> bool:
    if medium:
        return medium.lower() == "image"
    if kind:
        return kind.lower().startswith("image/")
    return urlparse(url).path.lower().endswith(IMAGE_EXTENSIONS)


def _img_tags(markup: str) -> list[str]:
    """The pictures an item's HTML shows, in order: each <img>'s src (or data-src, as lazy pages give it), never a 1-pixel tracker."""
    out = []
    for tag in _IMG.finditer(markup or ""):
        attrs = {m.group(1).lower(): m.group(2) if m.group(2) is not None else m.group(3) for m in _ATTR.finditer(tag.group(0))}
        src = (attrs.get("data-src") or attrs.get("src") or "").strip()
        if not src or src.startswith("data:") or attrs.get("width") in ("0", "1") or attrs.get("height") in ("0", "1"):
            continue
        out.append(html.unescape(src))
    return out


_BODIES = ("encoded", "content", "description", "summary")


def images(node: ET.Element, base: str) -> list[str]:
    """An item's pictures (István 2026-12-31: webtoons and picture feeds), in order and each once: the pictures its HTML shows
    (content:encoded, the Atom content, the description), then Media RSS (media:content, media:group, media:thumbnail) and
    image enclosures. A feed that sends the whole episode carries every page here; one that only links sends its thumbnail."""
    found: list[str] = []
    bodies = sorted((c for c in node if _name(c.tag) in _BODIES and not c.get("url")), key=lambda c: _BODIES.index(_name(c.tag)))
    for body in bodies:
        if len(body):  # Atom's type="xhtml": the markup is elements, not text
            found += [el.get("src", "") for el in body.iter() if _name(el.tag) == "img"]
        found += _img_tags(body.text or "")
        if found:
            break  # the first body that shows pictures is the episode; the others repeat it shorter
    media = []
    for el in node.iter():
        name = _name(el.tag)
        if name == "content" and el.get("url") and _is_image(el.get("url", ""), el.get("type", ""), el.get("medium", "")):
            media.append(el.get("url", ""))
        elif name == "thumbnail" and el.get("url"):
            media.append(el.get("url", ""))
        elif (name == "enclosure" or (name == "link" and el.get("rel") == "enclosure")) and _is_image(el.get("url") or el.get("href") or "", el.get("type", "")):
            media.append(el.get("url") or el.get("href") or "")
    out: list[str] = []
    for url in found + media:
        url = urljoin(base, url.strip())
        if url.startswith(("http://", "https://")) and url not in out and not _SMALL.search(url):
            out.append(url)
        if len(out) >= MOST_IMAGES:
            break
    return out


MOST_BODY = 400_000
_VIDEO_HOSTS = ("youtube.com", "youtu.be", "vimeo.com", "dailymotion.com", "odysee.com", "rumble.com", "nebula.tv")
_VIDEO_PATH = re.compile(r"/(?:w|videos/watch|watch)/[\w-]{6,}", re.IGNORECASE)


def body(node: ET.Element) -> str:
    """The item's richest markup: content:encoded, the Atom content (its xhtml elements written back as markup), else the description
    or summary. Raw: fulltext.clean keeps only what is safe to show."""
    for name in _BODIES:
        for child in _children(node, name):
            if child.get("url"):
                continue  # media:content is a picture or a video, not text
            if len(child):
                markup = "".join(ET.tostring(el, encoding="unicode", method="html") for el in child)
                markup = re.sub(r"<(/?)[\w.-]+:", r"<\1", markup)  # the namespace prefixes ElementTree writes
                text = (child.text or "") + markup
            else:
                text = child.text or ""
            if text.strip():
                return text[:MOST_BODY]
    return ""


def is_video(node: ET.Element, link: str) -> bool:
    """A video: YouTube's yt:videoId, a Media RSS or enclosure video, a link to a video site, or a PeerTube watch page."""
    host = (urlparse(link).hostname or "").lower()
    if any(host == h or host.endswith("." + h) for h in _VIDEO_HOSTS):
        return True
    if link and _VIDEO_PATH.search(urlparse(link).path or ""):
        return True
    for el in node.iter():
        name = _name(el.tag)
        if name == "videoid":
            return True
        if name in ("content", "enclosure") and ((el.get("type") or "").lower().startswith("video/") or (el.get("medium") or "").lower() == "video"):
            return True
    return False


def _atom_link(node: ET.Element) -> str:
    links = _children(node, "link")
    for link in links:
        if link.get("rel", "alternate") == "alternate" and link.get("href"):
            return link.get("href", "")
    return links[0].get("href", "") if links and links[0].get("href") else ""


def parse(data: bytes, base: str = "") -> Feed:
    """A feed read from its bytes; FeedError when it is none of the three kinds."""
    if re.search(rb"<!ENTITY", data[:4096], re.IGNORECASE):
        raise FeedError("The feed declares entities")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise FeedError("This is not a feed") from exc
    kind = _name(root.tag)
    if kind == "feed":
        feed = Feed(plain(_text(root, "title"), 200), urljoin(base, _atom_link(root)))
        for entry in _children(root, "entry"):
            link = urljoin(base, _atom_link(entry))
            author = next((_text(a, "name") for a in _children(entry, "author")), "")
            audio, kind, size = _audio(entry, base)
            feed.items.append(Item(_text(entry, "id") or link, plain(_text(entry, "title"), 300), link, author,
                                   when(_text(entry, "published", "updated")), plain(_text(entry, "summary", "content")),
                                   audio, kind, size, duration(_text(entry, "duration")), images(entry, link or base), body(entry), is_video(entry, link)))
        feed.image = _image(root, base)
        feed.author = plain(next((_text(a, "name") for a in _children(root, "author")), ""), 200)
        feed.about = plain(_text(root, "subtitle"), 1000)
        return feed
    if kind in ("rss", "rdf"):
        channel = next(iter(_children(root, "channel")), root)
        feed = Feed(plain(_text(channel, "title"), 200), urljoin(base, _text(channel, "link")))
        holders = [root] if kind == "rdf" else [channel]
        for holder in holders:
            for item in _children(holder, "item"):
                link = urljoin(base, _text(item, "link"))
                audio, kind, size = _audio(item, base)
                guid = _text(item, "guid") or link or audio or _text(item, "title")
                feed.items.append(Item(guid, plain(_text(item, "title"), 300), link, plain(_text(item, "creator", "author"), 100),
                                       when(_text(item, "pubdate", "date", "published")), plain(_text(item, "description", "encoded", "summary")),
                                       audio, kind, size, duration(_text(item, "duration")), images(item, link or base), body(item), is_video(item, link)))
        feed.image = _image(channel, base)
        feed.author = plain(_text(channel, "author", "creator"), 200)
        feed.about = plain(_text(channel, "description", "summary", "subtitle"), 1000)
        return feed
    raise FeedError("This is not a feed")


def discover(page: str, base: str) -> list[str]:
    """The feed addresses a web page points to."""
    found: list[str] = []
    for tag in _LINK.finditer(page):
        attrs = {m.group(1).lower(): m.group(2) if m.group(2) is not None else m.group(3) for m in _ATTR.finditer(tag.group(0))}
        if "alternate" in (attrs.get("rel") or "").lower() and (attrs.get("type") or "").lower() in FEED_TYPES and attrs.get("href"):
            url = urljoin(base, attrs["href"])
            if url not in found:
                found.append(url)
    return found


def guesses(base: str) -> list[str]:
    """Addresses where sites usually keep their feed, tried when a page names none."""
    return [urljoin(base, p) for p in ("/feed", "/rss", "/feed.xml", "/rss.xml", "/atom.xml", "/index.xml")]


def interval_minutes(published: list[str], failures: int = 0, now: datetime | None = None) -> int:
    """How long to wait before the next fetch: half the usual gap between articles, between 15 minutes and a day.
    A feed that failed waits longer each time."""
    moments = sorted((datetime.fromisoformat(p) for p in published if p), reverse=True)[:12]
    gaps = [(a - b).total_seconds() / 60 for a, b in zip(moments, moments[1:]) if a > b]
    base = 360.0
    if gaps:
        gaps.sort()
        base = gaps[len(gaps) // 2] / 2
    elif now and moments:
        base = 720.0
    base *= 2 ** min(failures, 6)
    return int(min(max(base, 15), 1440))


def opml_read(data: bytes) -> list[dict[str, str]]:
    """The feeds in an OPML file: title, address and the folder (used as the keyword)."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise FeedError("This is not an OPML file") from exc
    out: list[dict[str, str]] = []

    def walk(node: ET.Element, folder: str) -> None:
        for outline in node:
            if _name(outline.tag) != "outline":
                continue
            url = outline.get("xmlUrl") or outline.get("xmlurl") or ""
            name = outline.get("title") or outline.get("text") or ""
            if url:
                out.append({"title": name, "url": url, "keyword": folder})
            else:
                walk(outline, name or folder)

    body = next((c for c in root if _name(c.tag) == "body"), root)
    walk(body, "")
    return out


def opml_write(sources: list[dict[str, str]]) -> bytes:
    root = ET.Element("opml", version="2.0")
    ET.SubElement(ET.SubElement(root, "head"), "title").text = "Curodesk feeds"
    body = ET.SubElement(root, "body")
    groups: dict[str, ET.Element] = {}
    for s in sources:
        parent = body
        if s.get("keyword"):
            parent = groups.setdefault(s["keyword"], ET.SubElement(body, "outline", text=s["keyword"], title=s["keyword"]))
        ET.SubElement(parent, "outline", type="rss", text=s["title"] or s["url"], title=s["title"] or s["url"], xmlUrl=s["url"], htmlUrl=s.get("site_url", ""))
    ET.indent(root)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")
