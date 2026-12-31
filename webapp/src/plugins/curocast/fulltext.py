"""The text of an article, safe to show: a feed's own markup, or the page fetched when the feed sends only an excerpt (István 2026-12-31).

`clean` reads markup into a small tree the page builds element by element (never as HTML): a node is a string, or
[tag, {attributes}, [children]]. Only reading tags stay (paragraphs, headings, quotes, lists, code, emphasis, links, tables, pictures);
anything else gives up its text and keeps nothing of itself, and scripts, styles, frames and forms go whole. A link keeps only an
http(s) address; a picture keeps only its number in the item's own list of pictures, which come through Curo (comics.picture), so the
site never sees the browser.

`extract` finds the article in a whole page: the block whose paragraphs hold the most text (an <article> or <main> when it holds most of
it), so menus, sidebars and footers stay out.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse

Node = Any  # str | list (tag, attrs, children)

KEEP = {"p", "h2", "h3", "h4", "blockquote", "ul", "ol", "li", "pre", "code", "em", "strong", "a", "br", "hr", "figure", "figcaption",
        "img", "sup", "sub", "s", "table", "thead", "tbody", "tr", "td", "th", "dl", "dt", "dd"}
RENAME = {"h1": "h2", "h5": "h4", "h6": "h4", "b": "strong", "i": "em", "del": "s", "strike": "s", "cite": "em", "tt": "code", "kbd": "code"}
DROP = {"script", "style", "iframe", "object", "embed", "form", "input", "button", "select", "textarea", "noscript", "svg", "template",
        "canvas", "video", "audio", "map", "head", "title", "meta", "link", "dialog"}
PAGE_DROP = DROP | {"nav", "header", "footer", "aside", "menu"}  # a whole page's furniture
VOID = {"br", "hr", "img", "input", "meta", "link", "source", "wbr", "area", "base", "col", "embed", "param", "track"}
BLOCKS = {"p", "h2", "h3", "h4", "blockquote", "ul", "ol", "li", "pre", "figure", "table", "dl", "hr", "div", "section", "article"}
MOST_TEXT = 120_000  # characters kept of one article: a long essay fits, a whole book page does not
_SPACE = re.compile(r"\s+")
_JUNK_CLASS = re.compile(r"(?:share|social|comment|related|newsletter|subscribe|promo|advert|sidebar|footer|byline-tools|cookie)", re.IGNORECASE)


class _Element:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict[str, str], parent: "_Element | None"):
        self.tag, self.attrs, self.children, self.parent = tag, attrs, [], parent


class _Reader(HTMLParser):
    """Markup into a loose tree of _Element and text; tags left open close with their parent, as browsers do."""

    def __init__(self, drop: set[str], page: bool = False):
        super().__init__(convert_charrefs=True)
        self.root = _Element("root", {}, None)
        self.here = self.root
        self.drop, self.page, self.skipping = drop, page, 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if self.skipping:
            if tag not in VOID:
                self.skipping += 1
            return
        if tag in self.drop or (self.page and tag in ("div", "section", "ul", "span", "p") and _JUNK_CLASS.search(dict(attrs).get("class") or "")):
            if tag not in VOID:
                self.skipping = 1
            return
        el = _Element(tag, {k.lower(): (v or "") for k, v in attrs}, self.here)
        self.here.children.append(el)
        if tag not in VOID:
            self.here = el

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID and not self.skipping and self.here.tag == tag.lower():
            self.here = self.here.parent or self.root

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.skipping:
            if tag not in VOID:
                self.skipping -= 1
            return
        node = self.here
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self.here = node.parent

    def handle_data(self, data):
        if not self.skipping:
            self.here.children.append(data)


def _read(markup: str, drop: set[str], page: bool = False) -> _Element:
    reader = _Reader(drop, page)
    try:
        reader.feed(markup or "")
        reader.close()
    except (AssertionError, ValueError):  # broken markup: keep what was read
        pass
    return reader.root


def _text_of(el: Any) -> str:
    if isinstance(el, str):
        return el
    return "".join(_text_of(c) for c in el.children)


class _Cleaner:
    def __init__(self, base: str, pictures: list[str], keep_pictures: bool):
        self.base, self.pictures, self.keep_pictures, self.length = base, pictures, keep_pictures, 0

    def picture(self, el: _Element) -> Node | None:
        if not self.keep_pictures:
            return None
        src = (el.attrs.get("data-src") or el.attrs.get("src") or "").strip()
        if not src or src.startswith("data:") or el.attrs.get("width") in ("0", "1") or el.attrs.get("height") in ("0", "1"):
            return None
        url = urljoin(self.base, html.unescape(src))
        if not url.startswith(("http://", "https://")):
            return None
        if url not in self.pictures:
            if len(self.pictures) >= 300:
                return None
            self.pictures.append(url)
        out: dict[str, Any] = {"n": self.pictures.index(url)}
        if el.attrs.get("alt"):
            out["alt"] = el.attrs["alt"][:300]
        return ["img", out, []]

    def nodes(self, el: _Element, pre: bool = False) -> list[Node]:
        out: list[Node] = []
        for child in el.children:
            if self.length > MOST_TEXT:
                break
            if isinstance(child, str):
                text = child if pre else _SPACE.sub(" ", child)
                if text:
                    self.length += len(text)
                    out.append(text)
                continue
            tag = RENAME.get(child.tag, child.tag)
            if tag == "img":
                node = self.picture(child)
                if node:
                    out.append(node)
                continue
            inner = self.nodes(child, pre or tag == "pre")
            if tag not in KEEP:
                if child.tag in BLOCKS or child.tag in ("div", "section", "article", "main", "center"):
                    out += _blocks(inner)
                else:
                    out += inner
                continue
            attrs: dict[str, Any] = {}
            if tag == "a":
                href = urljoin(self.base, (child.attrs.get("href") or "").strip())
                if not href.startswith(("http://", "https://")):
                    out += inner
                    continue
                attrs["href"] = href
            if tag in ("br", "hr"):
                out.append([tag, {}, []])
                continue
            if tag in ("td", "th") and child.attrs.get("colspan", "").isdigit():
                attrs["colspan"] = min(int(child.attrs["colspan"]), 12)
            if not inner and tag not in ("td", "th"):
                continue
            if tag in ("p", "li", "h2", "h3", "h4", "figcaption") and not _has_content(inner):
                continue
            out.append([tag, attrs, inner])
        return _joined(out)


def _joined(nodes: list[Node]) -> list[Node]:
    """Neighbouring pieces of text as one."""
    out: list[Node] = []
    for n in nodes:
        if isinstance(n, str) and out and isinstance(out[-1], str):
            out[-1] += n
        else:
            out.append(n)
    return out


def _has_content(nodes: list[Node]) -> bool:
    for n in nodes:
        if isinstance(n, str):
            if n.strip():
                return True
        elif n[0] == "img" or (n[0] not in ("br", "hr") and _has_content(n[2])):
            return True
    return False


def _blocks(nodes: list[Node]) -> list[Node]:
    """What a div held: loose text and inline parts become paragraphs, blocks stay as they are."""
    out: list[Node] = []
    run: list[Node] = []

    def flush():
        if _has_content(run):
            out.append(["p", {}, _trim(list(run))])
        run.clear()

    for n in nodes:
        if isinstance(n, list) and n[0] in BLOCKS:
            flush()
            out.append(n)
        elif isinstance(n, list) and n[0] == "br" and run and isinstance(run[-1], list) and run[-1][0] == "br":
            run.pop()
            flush()
        else:
            run.append(n)
    flush()
    return out


def _trim(nodes: list[Node]) -> list[Node]:
    while nodes and isinstance(nodes[0], str) and not nodes[0].strip():
        nodes = nodes[1:]
    while nodes and (isinstance(nodes[-1], str) and not nodes[-1].strip() or isinstance(nodes[-1], list) and nodes[-1][0] == "br"):
        nodes = nodes[:-1]
    if nodes and isinstance(nodes[0], str):
        nodes = [nodes[0].lstrip()] + nodes[1:]
    if nodes and isinstance(nodes[-1], str):
        nodes = nodes[:-1] + [nodes[-1].rstrip()]
    return nodes


def clean(markup: str, base: str, pictures: list[str], keep_pictures: bool = True) -> list[Node]:
    """The markup as a safe tree; `pictures` (the item's list) gains every picture it shows that it does not hold yet."""
    root = _read(markup, DROP)
    return _blocks(_Cleaner(base, pictures, keep_pictures).nodes(root))


def text_length(tree: list[Node]) -> int:
    total = 0
    for n in tree:
        total += len(n.strip()) if isinstance(n, str) else text_length(n[2])
    return total


def picture_count(tree: list[Node]) -> int:
    return sum((1 if n[0] == "img" else picture_count(n[2])) for n in tree if isinstance(n, list))


# ---- the article in a whole page ----

def _score(el: _Element, scores: dict[int, tuple[float, _Element]]) -> int:
    """Each element's own paragraph text; its parent gains it too, halved, so the block that holds the article wins."""
    total = 0
    own = 0
    for child in el.children:
        if isinstance(child, str):
            continue
        inner = _score(child, scores)
        total += inner
        if child.tag in ("p", "pre", "blockquote", "li") or child.tag.startswith("h"):
            text = _SPACE.sub(" ", _text_of(child)).strip()
            own += len(text) if len(text) >= 25 or child.tag.startswith("h") else 0
    links = sum(len(_text_of(a)) for a in _all(el, "a"))
    whole = len(_SPACE.sub(" ", _text_of(el)))
    density = 1 - (links / whole) if whole else 0
    score = (own + total * 0.25) * max(density, 0.1)
    scores[id(el)] = (score, el)
    return own


def _all(el: _Element, tag: str):
    for child in el.children:
        if isinstance(child, _Element):
            if child.tag == tag:
                yield child
            yield from _all(child, tag)


def extract(page: str, base: str, pictures: list[str]) -> tuple[str, list[Node]]:
    """(the page's title, its article as a safe tree); an empty tree when no article was found."""
    root = _read(page, PAGE_DROP - {"head", "title", "meta"}, page=True)
    title = ""
    for t in _all(root, "title"):
        title = _SPACE.sub(" ", _text_of(t)).strip()
        break
    for meta in _all(root, "meta"):
        if meta.attrs.get("property") == "og:title" and meta.attrs.get("content"):
            title = meta.attrs["content"].strip()
            break
    _strip_head(root)
    scores: dict[int, tuple[float, _Element]] = {}
    _score(root, scores)
    ranked = sorted(scores.values(), key=lambda s: s[0], reverse=True)
    if not ranked or ranked[0][0] < 200:
        return title, []
    best = ranked[0][1]
    for tag in ("article", "main"):
        for el in _all(root, tag):
            mine = scores.get(id(el), (0, el))[0]
            if mine >= ranked[0][0] * 0.6 and len(_text_of(el)) < len(_text_of(best)) * 3:
                best = el
                break
    cleaner = _Cleaner(base, pictures, True)
    tree = _blocks(cleaner.nodes(best))
    if tree and title and isinstance(tree[0], list) and tree[0][0] == "h2" and _SPACE.sub(" ", _flat(tree[0][2])).strip() == title:
        tree = tree[1:]  # the reader shows the title already
    return title, tree


def _strip_head(root: _Element) -> None:
    root.children = [c for c in root.children if not (isinstance(c, _Element) and c.tag == "head")]
    for el in list(_all(root, "head")):
        if el.parent is not None:
            el.parent.children = [c for c in el.parent.children if c is not el]


def _flat(nodes: list[Node]) -> str:
    return "".join(n if isinstance(n, str) else (" " if n[0] in ("br", "img") else "") + _flat(n[2]) + (" " if n[0] in BLOCKS or n[0] in ("li", "td", "th", "h2", "h3", "h4") else "")
                   for n in nodes)


flat = _flat


def host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()
