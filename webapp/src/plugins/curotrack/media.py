"""Media kinds, tracking statuses, progress and the custom rating math; no database access.

Feature document: docs/canon.md (7. Library, reader and Plack)
"""

from __future__ import annotations
from ... import i18n

import math
import re
from datetime import date
from dataclasses import dataclass, field, replace
from typing import Any


@dataclass(frozen=True)
class Kind:
    key: str
    name: str
    icon: str
    verb: str  # read, watch, play or listen
    unit: str  # pages, chapters, volumes, episodes or none
    uploads: bool = False
    link: bool = True
    screen: bool = False  # a film, series or anime: no editions, publisher or ISBN
    custom: bool = False
    types: tuple[str, ...] = field(default=())
    cited: bool = False  # no file behind the entry: its Kind reads Cited work, the rest is its type's


VERBS = {
    "read": ("To read", "Reading", "Read"),
    "watch": ("To watch", "Watching", "Watched"),
    "play": ("To play", "Playing", "Played"),
    "listen": ("To listen", "Listening", "Listened"),
}
UNITS = {"pages": "Pages", "chapters": "Chapters", "volumes": "Volumes", "issues": i18n.N_("Issues"), "episodes": "Episodes", "hours": i18n.N_("Hours"), "none": i18n.N_("None")}
ICONS = ("book-open", "book", "book-image", "film", "tv", "monitor", "gamepad-2", "music", "headphones", "mic", "newspaper", "star", "folder")

BUILTIN = {
    "book": Kind("book", "Book", "book-open", "read", "pages", uploads=True),
    "manga": Kind("manga", "Manga", "book", "read", "chapters", uploads=True),
    # Western comics (audit 2026-12-31): Comic Vine's series, counted in issues; a CBZ is read as manga's are.
    "comic": Kind("comic", "Comic", "book-image", "read", "issues", uploads=True),
    "article-journal": Kind("article-journal", "Article", "newspaper", "read", "pages"),
    "film": Kind("film", "Film", "film", "watch", "none", screen=True),
    "tv": Kind("tv", "TV series", "tv", "watch", "episodes", screen=True),
    "anime": Kind("anime", "Anime", "monitor", "watch", "episodes", screen=True),
    "game": Kind("game", "Game", "gamepad-2", "play", "hours", screen=True),
    # A show followed in Curocast (podcasts.py): Curocast keeps its episodes and counts the ones heard; no file, no editions.
    "podcast": Kind("podcast", "Podcast", "mic", "listen", "episodes"),
}
# Kinds whose one file is kept in Curo's own store, never in a Calibre library: an article's PDF (Curo 7, articles.py). They
# stay out of the Calibre checks and the book lookups, which `uploads` kinds go through.
OWN_FILES = frozenset({"article-journal"})
# The remaining citation types keep their old meaning: read, link only.
_READ_TYPES = {"chapter": "Book chapter", "webpage": "Web page", "thesis": "Thesis", "report": "Report",
               "conference-paper": "Conference paper", "other": "Other"}

STATUS_KEYS = ("planned", "current", "paused", "finished", "dropped")
NEUTRAL_STATUSES = [("planned", "Planned"), ("current", "In progress"), ("paused", "On hold"), ("finished", "Finished"), ("dropped", "Dropped"), ("none", "No status")]
CUSTOM_PREFIX = "custom:"

SCALES = {
    "stars5": ("5 stars", 5, 1.0),
    "stars5half": ("5 stars with halves", 5, 0.5),
    "points10": ("10 points", 10, 1.0),
    "points10dec": ("10 points with decimals", 10, 0.1),  # AniList's 7.5 kept as 7.5 (2026-12-30)
    "points100": ("100 points", 100, 1.0),
    "faces3": ("3 faces", 3, 1.0),  # sad, so-so, happy (audit 2026-12-31): the same 0 to 100 value, shown in thirds
}
DEFAULT_SCALE = "stars5"
FACE_WORDS = {1: "Sad", 2: "So-so", 3: "Happy"}


# The details an entry of each type has: only these are shown for it, in the Library table, the information pane and its window.
# `author` is the main person; the labels below name that person for each type.
FIELDS: dict[str, tuple[str, ...]] = {
    "book": ("author", "subtitle", "year", "publisher", "series", "volume", "language", "isbn", "file"),
    "manga": ("author", "year", "publisher", "series", "volume", "language", "isbn", "file"),
    "comic": ("author", "year", "publisher", "series", "volume", "language", "isbn", "url", "file"),
    "article-journal": ("author", "subtitle", "year", "container_title", "volume", "issue", "pages", "doi", "url"),
    "chapter": ("author", "subtitle", "year", "container_title", "editors", "pages", "publisher"),
    "film": ("author", "year", "url"), "tv": ("author", "year", "url"), "anime": ("author", "year", "url"), "game": ("author", "year", "url"),
    "webpage": ("author", "year", "container_title", "url", "accessed"),
    "thesis": ("author", "subtitle", "year", "institution", "degree", "file", "url"),
    "report": ("author", "subtitle", "year", "institution", "url"),
    "conference-paper": ("author", "year", "container_title", "editors", "pages", "url"),
    "other": ("author", "year", "publisher", "url"),
}
CUSTOM_FIELDS = ("author", "year", "url")
AUTHOR_LABELS = {"film": "Director", "tv": "Creator", "anime": "Studio", "game": "Developer"}
CONTAINER_LABELS = {"article-journal": "Journal", "chapter": "Book title", "webpage": "Website", "conference-paper": "Proceedings"}
DETAIL = {"book": "publisher", "manga": "publisher", "comic": "publisher", "chapter": "publisher", "other": "publisher", "article-journal": "container_title", "webpage": "container_title",
          "conference-paper": "container_title", "thesis": "institution", "report": "institution"}  # the one more detail the table shows
DETAIL_LABELS = {"publisher": "Publisher", "container_title": "Source", "institution": "Institution"}


def fields_of(type_key: str) -> tuple[str, ...]:
    return FIELDS.get(type_key, CUSTOM_FIELDS)


def author_label(type_key: str) -> str:
    return AUTHOR_LABELS.get(type_key, "Author")


def field_types(type_keys) -> dict[str, str]:
    """For each detail, the types that have it (space separated), for the window's rows that show and hide with the type."""
    out: dict[str, list[str]] = {}
    for t in type_keys:
        for f in fields_of(t):
            out.setdefault(f, []).append(t)
    return {f: " ".join(ts) for f, ts in out.items()}


def kind_for(type_key: str, custom_kinds: dict[str, dict[str, Any]] | None = None) -> Kind:
    """The kind of a citation type: a built-in one, a custom one (`custom:<uid>`) or a plain reading type."""
    if type_key in BUILTIN:
        return BUILTIN[type_key]
    if type_key.startswith(CUSTOM_PREFIX):
        row = (custom_kinds or {}).get(type_key.removeprefix(CUSTOM_PREFIX))
        if row:
            return Kind(type_key, row["name"], row.get("icon") or "folder", row.get("verb") or "read", row.get("unit") or "none", custom=True)
        return Kind(type_key, "Other", "folder", "read", "none", custom=True)
    return Kind(type_key or "other", _READ_TYPES.get(type_key, "Other"), "book-open", "read", "pages" if type_key in ("chapter", "thesis", "report") else "none")


def cited(kind: Kind) -> Kind:
    """The kind an entry with no file shows: Cited work, tracked and cited as its own type."""
    return replace(kind, name="Cited work", cited=True)


def status_label(status: str, verb: str = "read") -> str:
    planned, current, finished = VERBS.get(verb, VERBS["read"])
    return {"planned": planned, "current": current, "finished": finished, "paused": "On hold", "dropped": "Dropped"}.get(status, "No status")


def status_options(verb: str = "read") -> list[tuple[str, str]]:
    return [("", "No status"), *((k, status_label(k, verb)) for k in STATUS_KEYS)]


def normal_status(value: str) -> str:
    """A status Curo knows, or none. Stored old names (to_read, reading, read) were renamed by migration media_tracking."""
    return value if value in STATUS_KEYS else ""


def parse_count(value: Any) -> int:
    try:
        n = int(str(value).strip() or 0)
    except ValueError:
        return 0
    return max(0, min(n, 1_000_000))


def advance(row: dict[str, Any], step: int, today: str) -> dict[str, Any]:
    """The tracking fields after moving progress by `step`: starting marks it current, reaching the total finishes it."""
    total = row.get("progress_total") or 0
    progress = max(0, (row.get("progress") or 0) + step)
    if total:
        progress = min(progress, total)
    out = {"progress": progress, "status": row.get("status") or "", "started_on": row.get("started_on") or "", "finished_on": row.get("finished_on") or ""}
    if progress and out["status"] in ("", "planned", "paused"):
        out["status"] = "current"
    if progress and not out["started_on"]:
        out["started_on"] = today
    if total and progress >= total and out["status"] != "finished":
        out["status"] = "finished"
        out["finished_on"] = out["finished_on"] or today
    return out


DATE_FORMS = "a year (2024), a month (2024-05) or a day (2024-05-12)"


def track_date(value: Any) -> str:
    """A started or finished date as sure as the user is of it: 2024, 2024-05 or 2024-05-12 (István 2026-12-30). Raises ValueError."""
    text = str(value or "").strip()
    if not text:
        return ""
    m = re.fullmatch(r"(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?", text)
    if not m:
        raise ValueError(f"a date is {DATE_FORMS}")
    year, month, day = m.group(1), m.group(2), m.group(3)
    if not month:
        return year
    if not 1 <= int(month) <= 12:
        raise ValueError(f"{text} has no such month")
    if not day:
        return f"{year}-{int(month):02d}"
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        raise ValueError(f"{text} is not a day of the calendar") from None


def date_floor(column: str) -> str:
    """SQL for the first day a stored date can mean, so a year or a month compares against days: 2024 is 2024-01-01."""
    return f"(CASE length({column}) WHEN 4 THEN {column} || '-01-01' WHEN 7 THEN {column} || '-01' ELSE {column} END)"


def on_status_change(old: dict[str, Any], status: str, today: str) -> dict[str, Any]:
    """Dates and progress that follow a status picked by hand."""
    out: dict[str, Any] = {}
    if status == "current" and not old.get("started_on"):
        out["started_on"] = today
    if status == "finished":
        if not old.get("finished_on") or old.get("status") != "finished":
            out["finished_on"] = today
        if old.get("progress_total"):
            out["progress"] = old["progress_total"]
        if not old.get("started_on"):
            out["started_on"] = today
    return out


def percent(progress: int, total: int) -> int:
    return round(100 * min(progress, total) / total) if total else 0


def to_scale(value: float | None, scale: str) -> float | None:
    """A stored 0 to 100 value in the chosen scale, rounded to its step."""
    if value is None:
        return None
    _, top, step = SCALES.get(scale, SCALES[DEFAULT_SCALE])
    raw = value * top / 100
    return round(math.floor(raw / step + 0.5 + 1e-9) * step, 2)


_FACES = {":(": 1, ":|": 2, ":)": 3, "☹": 1, "😞": 1, "😐": 2, "🙂": 3, "😊": 3, "sad": 1, "so-so": 2, "happy": 3}
_OUT_OF = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(?:/|out of|din)\s*(\d+(?:[.,]\d+)?)\s*$", re.I)
_STARRED = re.compile(r"^\s*(\d+(?:[.,]\d+)?)?\s*(½)?\s*(★+|☆|\*|stars?|stele)?\s*(½)?\s*$", re.I)


def read_rating(value: Any) -> tuple[float, float | None] | None:
    """A rating as people write it, read the same in every scale (audit 2026-12-31): "8/10" or "8 out of 10", "85%", "4½★",
    "★★★★", "4.5 stars", a face (":)"). Answers (number, out of), out of None for a bare number in the user's own scale; None
    when it is none of these."""
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    if text.lower() in _FACES:
        return float(_FACES[text.lower()]), 3.0
    m = _OUT_OF.match(text)
    if m:
        return float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
    if text.endswith("%"):
        try:
            return float(text[:-1].replace(",", ".").strip()), 100.0
        except ValueError:
            return None
    m = _STARRED.match(text)
    if m and (m.group(1) or m.group(3)) and (m.group(3) or m.group(2) or m.group(4)):
        stars = m.group(3) or ""
        number = float(m.group(1).replace(",", ".")) if m.group(1) else float(len(stars)) if stars.startswith("★") else 0.0
        return number + (0.5 if (m.group(2) or m.group(4)) else 0.0), 5.0
    try:
        return float(text.replace(",", ".")), None
    except ValueError:
        return None


def from_scale(value: Any, scale: str, *, out_of: Any = None, strict: bool = False) -> float | None:
    """A value typed or picked in the chosen scale, stored as 0 to 100; blank or 0 is no rating. `out_of` reads the value on another
    scale instead (an AniList 8.5 out of 10 while Tracker shows 5 stars), and so does a value written with its own scale ("8/10",
    "85%", "4½★"; read_rating). `strict` refuses a value above the top with ValueError: an import must never cut 9.4 down to 5 stars
    without a word (audit 2026-12-31); the web's own pickers stay lenient."""
    read = read_rating(value) if isinstance(value, str) else None
    if read is not None and read[1] is not None:
        value, out_of = read
    try:
        number = float(str(value).replace(",", ".").strip())
    except (TypeError, ValueError):
        if strict and str(value or "").strip():
            raise ValueError(f"{value!r} is not a number") from None
        return None
    top = scale_top(scale, out_of)
    if number <= 0:
        return None
    if strict and number > top + 1e-9:
        raise ValueError(f"{number:g} is above {top:g}, the top of {'that scale' if out_of else 'the rating scale ' + SCALES.get(scale, SCALES[DEFAULT_SCALE])[0]}; give rating_out_of")
    return round(min(number, top) * 100 / top, 4)


def scale_top(scale: str, out_of: Any = None) -> float:
    """The top of the user's scale, or of `out_of` when given (5, 10, 100...)."""
    if out_of not in (None, ""):
        try:
            top = float(out_of)
        except (TypeError, ValueError):
            raise ValueError("rating_out_of must be a number such as 5, 10 or 100") from None
        if top <= 0:
            raise ValueError("rating_out_of must be above 0")
        return top
    return float(SCALES.get(scale, SCALES[DEFAULT_SCALE])[1])


def scale_info(scale: str) -> dict[str, Any]:
    """The rating scale as the connector tells it: key, name, top and step."""
    key = scale if scale in SCALES else DEFAULT_SCALE
    name, top, step = SCALES[key]
    return {"key": key, "name": name, "top": top, "step": step}


def scale_choices(scale: str) -> list[tuple[str, str]]:
    """The values a dropdown offers for one rating in the chosen scale, best first; 100 points is typed instead."""
    _, top, step = SCALES.get(scale, SCALES[DEFAULT_SCALE])
    if top > 10 or step < 0.5:
        return []
    values, v = [], top
    while v >= step - 1e-9:
        values.append(v)
        v -= step
    return [("", i18n.N_("None")), *((format_value(x), format_value(x)) for x in values)]


def format_value(value: float | None) -> str:
    if value is None:
        return ""
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


def overall(manual: float | None, criteria: list[dict[str, Any]], values: dict[str, float]) -> float | None:
    """The overall rating: the weighted mean of the criteria that have a value (two and three stars make two and a half), else the one set by hand."""
    total = weight = 0.0
    for c in criteria:
        v = values.get(c["uid"])
        if v is not None and c.get("weight", 1) > 0:
            total += v * c["weight"]
            weight += c["weight"]
    return round(total / weight, 4) if weight else manual


def criteria_for(criteria: list[dict[str, Any]], type_key: str) -> list[dict[str, Any]]:
    """The criteria that apply to a kind: those naming it, and those naming no kind at all."""
    return [c for c in criteria if not c.get("kinds") or type_key in c["kinds"]]


def stars(value: float | None, scale: str) -> str:
    """The overall rating as text for a row: stars for star scales, "7 / 10" for points."""
    shown = to_scale(value, scale)
    if shown is None:
        return ""
    _, top, _ = SCALES.get(scale, SCALES[DEFAULT_SCALE])
    if top == 3:
        return FACE_WORDS[max(1, min(3, int(shown)))]
    if top == 5:
        full = int(shown)
        return "★" * full + ("½" if shown - full >= 0.5 else "")
    return f"{format_value(shown)} / {top}"


_UNIT_WORDS = {"pages": ("p.", "pages"), "chapters": ("Ch.", "chapters"), "volumes": ("Vol.", "volumes"), "episodes": ("E", "episodes"), "hours": ("", "h")}


def progress_text(c: dict[str, Any], kind: Kind) -> str:
    """Progress as an orientative percent ("31%"), or for a film the day it was watched."""
    done, total = c.get("progress") or 0, c.get("progress_total") or 0
    if kind.unit == "none":
        finished = c.get("finished_on") or ""
        return f"{VERBS[kind.verb][2]} {finished}" if c.get("status") == "finished" and finished else ""
    if total:
        return f"{percent(done, total)}%"
    return f"{done}%" if done else ""


