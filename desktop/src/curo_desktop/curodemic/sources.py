"""The notes folder's sources.bib (canon 6.4): what notes cite, by handle. Curodemic reads it, and when a passage of a book is sent
to a note it finds that book's source (by its Plack entry, else title and year) or adds one, written the way the server writes
entries, so the server reads it back as any outside edit. Nothing is ever removed here."""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path
from typing import Any

from . import sources_bib as sb

FILE = "sources.bib"


def path(root: Path) -> Path:
    return Path(root) / FILE


def load(root: Path) -> dict[str, dict[str, Any]]:
    """{handle: source}, empty when there is no file or it can't be read."""
    try:
        text = path(root).read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        items = sb.parse(text)
    except ValueError:
        return {}
    out: dict[str, dict[str, Any]] = {}
    for item in items:
        try:
            s = sb.to_source(item)
        except Exception:  # noqa: BLE001  an odd entry written by hand: left out, never changed
            continue
        if s.get("handle"):
            out[s["handle"]] = s
    return out


def _ascii(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower())


def people(authors: Any) -> list[dict[str, str]]:
    """Authors as the API gives them (names or dicts) in the source shape: family and given."""
    out = []
    for a in authors or []:
        if isinstance(a, dict):
            out.append({"family": a.get("family") or "", "given": a.get("given") or ""})
            continue
        name = str(a).strip()
        if "," in name:
            family, _, given = name.partition(",")
        else:
            given, _, family = name.rpartition(" ")
        if family.strip() or given.strip():
            out.append({"family": family.strip(), "given": given.strip()})
    return out


def propose(taken: set[str], rec: dict[str, Any]) -> str:
    """The server's rule: first author's family name without diacritics plus the year, else the title's first word; the next free
    letter when taken (giurescu1966, giurescu1966b)."""
    family = next((_ascii(a.get("family") or a.get("given") or "") for a in rec.get("authors") or [] if a.get("family") or a.get("given")), "")
    word = family or next((w for w in (_ascii(x) for x in (rec.get("title") or "").split()) if w), "") or "source"
    if word[0].isdigit():
        word = "s" + word
    base = word[:40] + re.sub(r"[^0-9]", "", str(rec.get("year") or ""))[:4]
    low = {t.lower() for t in taken}
    candidate, n = base, 1
    while candidate.lower() in low:
        n += 1
        candidate = base + (chr(ord("a") + n - 1) if n <= 26 else str(n))
    return candidate


def for_item(root: Path, item: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """(handle, source) of a library item: the one sources.bib already has, or a new entry added at its end."""
    known = load(root)
    uid = str(item.get("uid") or "")
    for handle, s in known.items():
        if uid and s.get("plack_uid") == uid:
            return handle, s
    title, year = (item.get("title") or "").strip().casefold(), str(item.get("year") or "")[:4]
    for handle, s in known.items():
        if title and (s.get("title") or "").strip().casefold() == title and (not year or str(s.get("year") or "")[:4] == year):
            return handle, s
    kind = item.get("type") or "book"
    source = {"type": kind if kind in sb.TYPES else "book", "title": item.get("title") or "Untitled", "authors": people(item.get("authors")),
              "year": str(item.get("year") or ""), "publisher": item.get("publisher") or "", "place": item.get("place") or "",
              "plack_uid": uid}
    handle = propose(set(known), source)
    p = path(root)
    try:
        before = p.read_text(encoding="utf-8")
    except OSError:
        before = sb.HEADER
    text = before.rstrip("\n") + "\n\n" + sb.entry(handle, source) + "\n"
    tmp = p.with_name(f".goutputstream-{FILE}.{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, p)
    return handle, {**source, "handle": handle}


def _words(*parts: Any) -> str:
    """Lower case, accents gone, words kept apart (for searching, unlike _ascii, which makes handles)."""
    text = unicodedata.normalize("NFKD", " ".join(str(p or "") for p in parts)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9@]+", " ", text)


def label(source: dict[str, Any]) -> str:
    """"Title · Author, Author · 2020", as the citation picker lists a source or a Library entry."""
    who = source.get("authors") or []
    names = [a.get("family") or a.get("literal") or a.get("given") or "" for a in who] if who and isinstance(who[0], dict) else [str(a) for a in who]
    return " · ".join(x for x in (source.get("title") or "Untitled", ", ".join(n for n in names[:2] if n), str(source.get("year") or "")[:4]) if x)


def find(known: dict[str, dict[str, Any]], items: list[dict[str, Any]], query: str, limit: int = 40) -> list[tuple[str, Any, str]]:
    """What the citation picker offers for a query: ("source", handle, label) for what sources.bib has, then ("item", entry,
    label) for Library entries it does not have yet (picking one adds it). Every word of the query is in the title, the
    authors, the year or the handle; accents and case do not matter."""
    words = _words(query).split()

    def hit(*parts: Any) -> bool:
        text = _words(*parts)
        return all(w in text for w in words)

    out: list[tuple[str, Any, str]] = []
    cited = {str(s.get("plack_uid") or "") for s in known.values()} - {""}
    # the same book written in sources.bib by hand, without its Library id: matched by title and year, as for_item does
    titled = {((s.get("title") or "").strip().casefold(), str(s.get("year") or "")[:4]) for s in known.values()}
    for handle, s in sorted(known.items(), key=lambda kv: kv[0].casefold()):
        if hit(handle, label(s)):
            out.append(("source", handle, f"{label(s)} · @{handle}"))
    seen: set[str] = set()
    for i in items:
        uid = str(i.get("uid") or "")
        if not uid or uid in cited or uid in seen or ((i.get("title") or "").strip().casefold(), str(i.get("year") or "")[:4]) in titled:
            continue
        seen.add(uid)
        if hit(label(i)):
            out.append(("item", i, label(i)))
    return out[:limit]


def citation(handle: str, page: str = "") -> str:
    """The canon form: [@handle, page] (an endnote when the note is read or built)."""
    return f"[@{handle}, {page}]" if page else f"[@{handle}]"


def quote(text: str, handle: str, page: str = "") -> str:
    """A passage sent to a note: a quote with its citation after it."""
    lines = [" ".join(line.split()) for line in text.strip().splitlines()]
    body = "\n".join("> " + line for line in lines if line)
    return f"{body} {citation(handle, page)}"
