"""A note as it reads (Ctrl+E): the Markdown marks gone, links as links, and each citation `[@handle, page]` a superscript number
with its endnote at the end, written in the chosen citation style (Chicago or Academia Română, canon 6.4). Ibid. and op. cit. are
worked out from their place, never stored. The result is a list of runs (text, tags, link) a text view lays out."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any

from . import cite_words, citation_formats as cf
from . import markdown as md

INLINE = re.compile(
    r"(?P<cite>\[(?:(?P<pre>cf\.|apud)\s+)?@(?P<h>[\w:.\-]+)(?:,\s*(?P<page>[^\]]*))?\])"
    r"|(?P<wl>(?<!!)\[\[(?P<wt>[^\[\]|#\n]+)(?:#[^\[\]|\n]*)?(?:\|(?P<wa>[^\[\]\n]*))?\]\])"
    r"|(?P<ml>(?<![!\[])\[(?P<mt>[^\[\]\n]+)\]\((?P<mu>[^)\n]+)\))"
    r"|(?P<b>(?P<bd>\*\*|__)(?=\S)(?P<bt>.+?)(?<=\S)(?P=bd))"
    r"|(?P<i>(?<![*\w])(?P<id>\*|_)(?=[^\s*_])(?P<it>.+?)(?<=[^\s*_])(?P=id)(?![*\w]))"
    r"|(?P<c>`(?P<ct>[^`\n]+)`)"
    r"|(?P<s>~~(?P<st>.+?)~~)"
)


@dataclass
class Run:
    text: str
    tags: tuple[str, ...] = ()
    link: str = ""  # a note title, or an address


@dataclass
class Reading:
    runs: list[Run] = field(default_factory=list)
    endnotes: list[str] = field(default_factory=list)  # HTML with <i> only, numbered from 1


def plain(markup: str) -> str:
    return html.unescape(re.sub(r"</?i>", "", markup))


def render(body: str, sources: dict[str, dict[str, Any]], style: str = cf.DEFAULT_STYLE) -> Reading:
    cite_words.LANG["value"] = "ro" if style == "romanian" else "en"
    out = Reading()
    last, seen = [None], set()

    def note(m: re.Match) -> str:
        handle, page, pre = m.group("h"), (m.group("page") or "").strip(), m.group("pre")
        src = sources.get(handle)
        if src is None:
            text = f"@{html.escape(handle)}{', ' + html.escape(page) if page else ''}."
        elif pre == "cf.":
            text = cf.repeated("confer", src, style, page)
        elif last[0] == handle:
            text = cf.repeated("ibidem", src, style, page)
        elif handle in seen:
            text = cf.repeated("opere_citato", src, style, page)
        else:
            text = cf.footnote(src, style, page)
        last[0] = handle
        seen.add(handle)
        out.endnotes.append(text)
        return str(len(out.endnotes))

    def inline(text: str, base: tuple[str, ...]) -> None:
        at = 0
        for m in INLINE.finditer(text):
            if m.start() > at:
                out.runs.append(Run(text[at:m.start()], base))
            if m.group("cite"):
                if out.runs and out.runs[-1].text.endswith(" "):  # the number sits on the word: "veniam¹", not "veniam ¹"
                    out.runs[-1].text = out.runs[-1].text.rstrip(" ")
                out.runs.append(Run(note(m), base + ("sup",)))
            elif m.group("wl"):
                target = m.group("wt").strip()
                out.runs.append(Run((m.group("wa") or target).strip(), base + ("link",), target))
            elif m.group("ml"):
                out.runs.append(Run(m.group("mt"), base + ("link",), m.group("mu")))
            elif m.group("b"):
                inline(m.group("bt"), base + ("bold",))
            elif m.group("i"):
                inline(m.group("it"), base + ("italic",))
            elif m.group("c"):
                out.runs.append(Run(m.group("ct"), base + ("code",)))
            elif m.group("s"):
                out.runs.append(Run(m.group("st"), base + ("strike",)))
            at = m.end()
        if at < len(text):
            out.runs.append(Run(text[at:], base))

    fence = False
    for line in md.split(body)[1].splitlines():
        if line.strip().startswith("```"):
            fence = not fence
            continue
        if fence:
            out.runs.append(Run(line + "\n", ("code",)))
            continue
        h = re.match(r"^(#{1,6})[ \t]+(.*)$", line)
        q = re.match(r"^>[ \t]?(.*)$", line)
        if h:
            inline(h.group(2), (f"h{len(h.group(1))}",))
        elif q:
            inline(q.group(1), ("quote",))
        elif re.match(r"^\s*[-*+][ \t]+", line):
            out.runs.append(Run("•  "))
            inline(re.sub(r"^\s*[-*+][ \t]+", "", line), ())
        else:
            inline(line, ())
        out.runs.append(Run("\n"))
    return out
