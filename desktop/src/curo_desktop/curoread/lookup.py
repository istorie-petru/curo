"""Looking a selection up, as Foliate does: a word's meanings from Wiktionary, a name's summary from Wikipedia. Only the
selected words are sent, only when the reader asks, and answers are kept for the session."""

from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from functools import lru_cache
from typing import Any

AGENT = "CuroDesktop/6 (book reader lookup)"
LANGS = {"ro": "ro", "rum": "ro", "ron": "ro", "romanian": "ro", "română": "ro", "en": "en", "eng": "en", "english": "en",
         "fr": "fr", "fre": "fr", "fra": "fr", "french": "fr", "de": "de", "ger": "de", "deu": "de", "german": "de",
         "it": "it", "ita": "it", "italian": "it", "es": "es", "spa": "es", "spanish": "es", "la": "la", "lat": "la", "latin": "la"}
NAMES = {"ro": "Romanian", "en": "English", "fr": "French", "de": "German", "it": "Italian", "es": "Spanish", "la": "Latin"}


class LookupFailed(Exception):
    """Not reached, or nothing there."""


def language(item: dict[str, Any]) -> str:
    """The book's language as a two-letter code (en when it says nothing)."""
    raw = item.get("language") or item.get("lang") or ""
    if isinstance(raw, list):
        raw = raw[0] if raw else ""
    return LANGS.get(str(raw).strip().lower()[:12], LANGS.get(str(raw).strip().lower()[:2], "en"))


def plain(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", text or "")).split())


def _get(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise LookupFailed("Nothing found") from None
        raise LookupFailed(f"Not reached ({exc.code})") from None
    except (OSError, ValueError) as exc:
        raise LookupFailed("Not reached") from exc


@lru_cache(maxsize=256)
def define(word: str, lang: str = "en") -> list[dict[str, Any]]:
    """[{language, part, meanings: [..]}], the book's language first; Wiktionary in English (it explains words of every
    language)."""
    word = word.strip().strip(".,;:!?«»\"'()[]").strip()
    if not word or len(word) > 60:
        raise LookupFailed("Select one word")
    got: dict[str, Any] = {}
    for w in dict.fromkeys([word, word.lower()]):
        try:
            got = _get("https://en.wiktionary.org/api/rest_v1/page/definition/" + urllib.parse.quote(w.replace(" ", "_")))
            break
        except LookupFailed:
            continue
    if not got:
        raise LookupFailed(f"No entry for “{word}”")
    first = NAMES.get(lang, "")
    out = []
    for entries in got.values():
        for e in entries or []:
            meanings = [plain(d.get("definition") or "") for d in e.get("definitions") or []]
            meanings = [m for m in meanings if m][:6]
            if meanings:
                out.append({"language": e.get("language") or "", "part": e.get("partOfSpeech") or "", "meanings": meanings})
    out.sort(key=lambda e: (e["language"] != first, e["language"] != "English"))
    if not out:
        raise LookupFailed(f"No entry for “{word}”")
    return out[:8]


@lru_cache(maxsize=128)
def wikipedia(term: str, lang: str = "en") -> dict[str, str]:
    """{title, text, url}: the article's summary, in the book's language when it has one, else in English."""
    term = " ".join(term.split())[:120]
    if not term:
        raise LookupFailed("Select a name or a term")
    for code in dict.fromkeys([lang, "en"]):
        try:
            d = _get(f"https://{code}.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(term.replace(" ", "_")))
        except LookupFailed:
            continue
        if d.get("extract"):
            return {"title": d.get("title") or term, "text": d["extract"],
                    "url": ((d.get("content_urls") or {}).get("desktop") or {}).get("page") or ""}
    raise LookupFailed(f"No article for “{term}”")
