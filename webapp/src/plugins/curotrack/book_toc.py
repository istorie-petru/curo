"""A book's own table of contents (book_search.contents): the titles and nesting its maker wrote, from an EPUB's nav.xhtml (or
toc.ncx) and a PDF's outline, instead of file names ("index_split_002") or one entry per page. Each entry names the section
book_search indexed (the EPUB's spine file, the PDF's page) and how far into it the entry starts.
canon: 6. Library"""

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from html.parser import HTMLParser
from os.path import dirname, join, normpath
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree

from . import book_text

TOOL_SECONDS = 30
MAX_ENTRIES = 2000


class _Nav(HTMLParser):
    """The entries of an EPUB 3 nav document's table of contents: (title, href, level), level 1 at the top."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.entries: list[tuple[str, str, int]] = []
        self.in_toc = 0  # depth of <nav> elements once inside the toc one
        self.depth = 0  # <ol> depth inside it
        self.href: str | None = None
        self.title = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "nav":
            kind = (a.get("epub:type") or a.get("role") or "").lower()
            if self.in_toc:
                self.in_toc += 1
            elif "toc" in kind or not self.entries and not kind:
                self.in_toc = 1
        elif self.in_toc and tag == "ol":
            self.depth += 1
        elif self.in_toc and tag == "a":
            self.href, self.title = a.get("href") or "", ""

    def handle_endtag(self, tag):
        if tag == "nav" and self.in_toc:
            self.in_toc -= 1
        elif self.in_toc and tag == "ol":
            self.depth -= 1
        elif self.in_toc and tag == "a" and self.href is not None:
            title = " ".join(self.title.split())
            if title:
                self.entries.append((title, self.href, max(self.depth, 1)))
            self.href = None

    def handle_data(self, data):
        if self.href is not None:
            self.title += data


def _ncx(xml: bytes) -> list[tuple[str, str, int]]:
    root = ElementTree.fromstring(xml)
    out: list[tuple[str, str, int]] = []

    def walk(node, level: int) -> None:
        for point in node:
            if not point.tag.endswith("navPoint"):
                continue
            label = next((" ".join("".join(t.itertext()).split()) for t in point.iter() if t.tag.endswith("text")), "")
            src = next((c.get("src") or "" for c in point if c.tag.endswith("content")), "")
            if label and src:
                out.append((label, src, level))
            walk(point, level + 1)

    nav_map = next((e for e in root.iter() if e.tag.endswith("navMap")), None)
    if nav_map is not None:
        walk(nav_map, 1)
    return out


def _fraction(markup: str, fragment: str) -> float:
    """How far into the section's text the element with this id starts (0 at the top)."""
    if not fragment:
        return 0.0
    found = re.search(r"""\b(?:id|name)\s*=\s*["']""" + re.escape(fragment) + """["']""", markup)
    if not found:
        return 0.0
    start = markup.rfind("<", 0, found.start())
    total = len(book_text._html_section(markup)[1])
    before = len(book_text._html_section(markup[: max(start, 0)])[1])
    return round(min(1.0, before / total), 4) if total else 0.0


def _epub(path: Path) -> list[dict[str, Any]]:
    with zipfile.ZipFile(path) as z:
        container = ElementTree.fromstring(z.read("META-INF/container.xml"))
        rootfile = next(e.get("full-path") for e in container.iter() if e.tag.endswith("rootfile"))
        opf = ElementTree.fromstring(z.read(rootfile))
        base = dirname(rootfile)
        items = [e for e in opf.iter() if e.tag.endswith("}item") or e.tag == "item"]
        manifest = {e.get("id"): e.get("href") for e in items}
        spine_el = next((e for e in opf.iter() if e.tag.endswith("spine")), None)
        # the sections as book_text made them: spine files with enough text, numbered in order
        sections: dict[str, tuple[int, str]] = {}
        for ref in [e.get("idref") for e in opf.iter() if e.tag.endswith("itemref")]:
            href = manifest.get(ref)
            if not href:
                continue
            name = normpath(join(base, unquote(href.split("#")[0])))
            try:
                markup = book_text._decode(z.read(name))
            except KeyError:
                continue
            if len(book_text._html_section(markup)[1]) >= 20:
                sections[name] = (len(sections), markup)
        nav = next((e.get("href") for e in items if "nav" in (e.get("properties") or "").split()), None)
        ncx = manifest.get(spine_el.get("toc")) if spine_el is not None and spine_el.get("toc") else None
        ncx = ncx or next((e.get("href") for e in items if (e.get("media-type") or "") == "application/x-dtbncx+xml"), None)
        raw: list[tuple[str, str, int]] = []
        where = base
        if nav:
            parser = _Nav()
            parser.feed(book_text._decode(z.read(normpath(join(base, unquote(nav))))))
            raw, where = parser.entries, dirname(normpath(join(base, unquote(nav))))
        if not raw and ncx:
            raw, where = _ncx(z.read(normpath(join(base, unquote(ncx))))), dirname(normpath(join(base, unquote(ncx))))
    out = []
    for title, href, level in raw[:MAX_ENTRIES]:
        file, _, fragment = href.partition("#")
        name = normpath(join(where, unquote(file)))
        if name not in sections:
            continue
        idx, markup = sections[name]
        out.append({"title": title, "level": level, "section": idx, "fraction_in_section": _fraction(markup, unquote(fragment))})
    return out


class _Outline(HTMLParser):
    """pdftohtml -xml's <outline>: nested lists of <item page="N">Title</item>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.entries: list[tuple[str, int, int]] = []
        self.depth = 0
        self.page: int | None = None
        self.title = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "outline":
            self.depth += 1
        elif tag == "item" and self.depth:
            self.page, self.title = int(a["page"]) if (a.get("page") or "").isdigit() else 0, ""

    def handle_endtag(self, tag):
        if tag == "outline":
            self.depth -= 1
        elif tag == "item" and self.page is not None:
            title = " ".join(self.title.split())
            if title and self.page:
                self.entries.append((title, self.page, self.depth))
            self.page = None

    def handle_data(self, data):
        if self.page is not None:
            self.title += data


def _pdf(path: Path) -> list[dict[str, Any]]:
    tool = shutil.which("pdftohtml")
    if not tool:
        return []
    try:
        run = subprocess.run([tool, "-xml", "-stdout", "-i", "-q", "-nodrm", "-f", "1", "-l", "1", str(path)],
                             capture_output=True, timeout=TOOL_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        return []
    text = run.stdout.decode("utf-8", "replace")
    start = text.find("<outline")
    if run.returncode != 0 or start < 0:
        return []
    parser = _Outline()
    parser.feed(text[start: text.rfind("</outline>") + len("</outline>")])
    return [{"title": t, "level": level, "section": page - 1, "fraction_in_section": 0.0} for t, page, level in parser.entries[:MAX_ENTRIES]]


def toc(path: Path, fmt: str) -> list[dict[str, Any]]:
    """The book's own contents as {title, level, section, fraction_in_section}, [] when it has none (or it cannot be read)."""
    try:
        if fmt.lower() == "epub":
            return _epub(path)
        if fmt.lower() == "pdf":
            return _pdf(path)
    except (zipfile.BadZipFile, KeyError, StopIteration, ElementTree.ParseError, OSError, ValueError):
        return []
    return []
