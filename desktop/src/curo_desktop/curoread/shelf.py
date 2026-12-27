"""What Curoread holds, as the web's Curoread pages hold it (webapp static/plack/players.js; decisions D20, D21, 2026-12-26).

- Browse holds only what has a file on the server: books, articles, comics and manga (articles joined in Curo 6, István
  2026-12-27: "Library (Books, Article, Comics, Manga, reading them, organizing)"). Each kind has its place too.
- Reading fills itself: what was set In progress, or opened and not finished. A downloaded book gets no status, so nothing is
  "planned" by being on the server.
- A series (two or more of one kind sharing the series name; manga and comics count as one kind) is one cover, opened like an
  album in Curosound: a compact head, Read Next, then numbered rows with how far each got.
- Collections are Curoread's own (part "read"), hand-picked or by rules; the server works out what a rule matches.

Everything comes from GET /api/v1/media/library, kept on this computer, so the shelves read the same offline (DESIGN.md 30).
Size guard (DESIGN.md 31): a list that comes back with far fewer entries than the kept one (thousands gone at once) is not taken:
the kept list stays until the person accepts the new one.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any, Callable

from .. import config
from ..curodemic import library as lib

PARTS = {"home": "Home", "reading": "Reading", "collections": "Collections", "figures": "Figures", "offline": "Keep Offline",
         "highlights": "Highlights", "series": "Series as One Cover"}
KINDS = ("book", "article", "comic", "manga")
PLACES = (("book", "Books"), ("article", "Articles"), ("comic", "Comics"), ("manga", "Manga"))
ARTICLES = {"article-journal", "conference-paper", "report", "thesis", "webpage", "article"}
KNOWN = {"book", "manga", "comic", "article", "tv", "anime", "film", "game"}
COMIC_FORMATS = ("cbz", "zip", "cbr", "pdf")
BOOK_FORMATS = ("epub", "pdf", "fb2", "mobi", "azw3", "txt", "md", "html", "docx", "odt")
KEPT = "curoread/library.json"
HELD = "curoread/held.json"


def on(part: str) -> bool:
    return config.load().curoread.get(part, True)


def type_of(t: str) -> str:
    t = str(t or "")
    return "article" if t in ARTICLES else t if t in KNOWN else "book"


def family(item: dict[str, Any]) -> str:
    k = type_of(item.get("type"))
    return "comic" if k in ("manga", "comic") else k


def is_comic(item: dict[str, Any]) -> bool:
    return family(item) == "comic"


def ours(item: dict[str, Any]) -> bool:
    return type_of(item.get("type")) in KINDS


def has_file(item: dict[str, Any]) -> bool:
    return bool(item.get("files"))


def fraction(item: dict[str, Any]) -> float:
    try:
        return max(0.0, min(1.0, float(item.get("read_fraction") or 0)))
    except (TypeError, ValueError):
        return 0.0


def done(item: dict[str, Any]) -> bool:
    return item.get("status") == "finished" or fraction(item) >= 0.995


def started(item: dict[str, Any]) -> bool:
    return fraction(item) > 0


def in_hand(item: dict[str, Any]) -> bool:
    """Reading: given In progress, or opened and not finished; never what was only planned or downloaded."""
    s = item.get("status")
    return s not in ("dropped", "finished") and (s == "current" or (started(item) and not done(item)))


def fold(text: Any) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(text or "")) if unicodedata.category(c) != "Mn").lower()


def volume_of(item: dict[str, Any]) -> float:
    m = re.search(r"\d+(?:\.\d+)?", str(item.get("volume") or ""))
    return float(m.group(0)) if m else 0.0


def by_volume(item: dict[str, Any]) -> tuple:
    return (volume_of(item), str(item.get("year") or ""), fold(item.get("title")))


def series_key(item: dict[str, Any]) -> str:
    name = str(item.get("series") or "").strip()
    if family(item) == "article":  # an article's series is its journal: never folded into one cover
        return ""
    return f"{family(item)}|{fold(name)}" if name else ""


def units(items: list[dict[str, Any]], group: bool = True) -> list[dict[str, Any]]:
    """Items as shown: {"item": …} for one alone, {"series": name, "items": [...by volume]} for a series of two or more,
    in the order of the first of each."""
    groups: dict[str, list[dict[str, Any]]] = {}
    if group:
        for i in items:
            key = series_key(i)
            if key:
                groups.setdefault(key, []).append(i)
    out, seen = [], set()
    for i in items:
        key = series_key(i) if group else ""
        if key and len(groups[key]) > 1:
            if key in seen:
                continue
            seen.add(key)
            out.append({"series": str(i.get("series")).strip(), "items": sorted(groups[key], key=by_volume), "key": key})
        else:
            out.append({"item": i})
    return out


def lead(unit: dict[str, Any]) -> dict[str, Any]:
    """The entry whose cover stands for a unit: a series' first volume with a cover."""
    if "item" in unit:
        return unit["item"]
    return next((i for i in unit["items"] if i.get("cover")), unit["items"][0])


def series_progress(items: list[dict[str, Any]]) -> tuple[float, str]:
    finished = sum(1 for i in items if done(i))
    if finished:
        return finished / len(items), f"{finished} of {len(items)} finished"
    return 0.0, counted(items)


def counted(items: list[dict[str, Any]]) -> str:
    n = len(items)
    return f"{n} volume" if n == 1 else f"{n} volumes"


def next_up(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The volume Read Next opens: the first started and not finished, else the first not finished."""
    for i in items:
        if started(i) and not done(i):
            return i
    return next((i for i in items if not done(i)), None)


def progress_text(item: dict[str, Any]) -> str:
    if done(item):
        return "Finished"
    f = fraction(item)
    return f"{round(f * 100)}%" if f > 0 else ""


def order(items: list[dict[str, Any]], how: str = "added") -> list[dict[str, Any]]:
    if how == "title":
        return sorted(items, key=lambda i: fold(i.get("title")))
    if how == "year":
        return sorted(items, key=lambda i: (str(i.get("year") or ""), fold(i.get("title"))), reverse=True)
    if how == "recent":
        return sorted(items, key=lambda i: str(i.get("read_at") or ""), reverse=True)
    return sorted(items, key=lambda i: str(i.get("added_at") or ""), reverse=True)


def matches(item: dict[str, Any], query: str) -> bool:
    words = fold(query).split()
    hay = fold(" ".join([str(item.get("title") or ""), " ".join(map(str, item.get("authors") or [])), str(item.get("series") or ""),
                         str(item.get("year") or ""), " ".join(map(str, item.get("tags") or []))]))
    return all(w in hay for w in words)


def kind_name(item: dict[str, Any]) -> str:
    return {"book": "Book", "article": "Article", "manga": "Manga", "comic": "Comic"}.get(type_of(item.get("type")), "Book")


def facts(item: dict[str, Any]) -> str:
    return " · ".join(x for x in (kind_name(item), str(item.get("year") or ""), ", ".join(list(map(str, item.get("authors") or []))[:2])) if x)


def best_format(item: dict[str, Any]) -> str:
    """The file Curoread opens: a comic's archive, else a book's EPUB, else what there is."""
    have = [str(f.get("format") or "").lower() for f in item.get("files") or []]
    prefer = COMIC_FORMATS if is_comic(item) else BOOK_FORMATS
    return next((f for f in prefer if f in have), have[0] if have else "")


class Shelf:
    """The library as Curoread shows it, from the server when it answers, else from what was kept."""

    def __init__(self, library: lib.Library | None = None):
        self.library = library or lib.Library()
        self.items: list[dict[str, Any]] = []
        self.collections: list[dict[str, Any]] = []
        self.fresh = False
        self.held = 0  # entries the server's answer lost at once, past the urgency numbers: not taken yet

    def load(self, call: Callable[[Any], Any] | None = None) -> "Shelf":
        """Asks the server for the library (the kept one when offline). Raises library.Offline / NotConnected when there is
        neither."""
        get = call or (lambda api: api.t.request("GET", "/api/v1/media/library", {}))
        kept = lib._read(KEPT)
        try:
            got, fresh = self.library._online(get, KEPT + ".new")
        except lib.Offline:
            if kept is None:
                raise
            got, fresh = kept, False
        if fresh and isinstance(kept, dict) and self._too_many_gone(kept, got) and not self._accepted(got):
            self.held = len(self._uids(kept) - self._uids(got))
            got, fresh = kept, False
        else:
            self.held = 0
            lib._keep(KEPT, got)
        self.fresh = fresh
        self.take(got)
        return self

    def take(self, got: dict[str, Any]) -> None:
        self.items = [i for i in (got or {}).get("items") or [] if ours(i)]
        self.collections = [c for c in (got or {}).get("collections") or [] if (c.get("part") or "") == "read"]

    @staticmethod
    def _uids(got: dict[str, Any]) -> set[str]:
        return {str(i.get("uid")) for i in (got or {}).get("items") or []}

    @staticmethod
    def _too_many_gone(before: dict[str, Any], after: dict[str, Any]) -> bool:
        from ..curodemic.store import too_many

        old = Shelf._uids(before)
        gone = len(old - Shelf._uids(after))
        return gone >= 20 and too_many(gone, len(old))

    @staticmethod
    def _accepted(got: dict[str, Any]) -> bool:
        mark = lib._read(HELD) or {}
        return mark.get("count") == len((got or {}).get("items") or [])

    def accept(self) -> None:
        """The person says the server's shorter list is right: take it."""
        got = lib._read(KEPT + ".new")
        if isinstance(got, dict):
            lib._keep(HELD, {"count": len(got.get("items") or [])})
            lib._keep(KEPT, got)
            self.take(got)
        self.held = 0

    # The pages -------------------------------------------------------------------------------------------------------

    def here(self) -> list[dict[str, Any]]:
        """Browse: what has a file on the server."""
        return [i for i in self.items if has_file(i)]

    def of_kind(self, kind: str) -> list[dict[str, Any]]:
        """Books, Articles, Comics or Manga: what has a file, of that kind."""
        return [i for i in self.here() if type_of(i.get("type")) == kind]

    def reading(self) -> list[dict[str, Any]]:
        return order([i for i in self.items if in_hand(i)], "recent")

    def continuing(self, n: int = 3) -> list[dict[str, Any]]:
        """Home's first cards: what was read last and not finished."""
        return [i for i in self.reading() if has_file(i)][:n]

    def recently_added(self) -> list[dict[str, Any]]:
        return order(self.here(), "added")

    def series(self, name: str) -> list[dict[str, Any]]:
        key = fold(name.strip())
        mine = [i for i in self.items if fold(str(i.get("series") or "").strip()) == key]
        return sorted(mine, key=by_volume)

    def collection(self, uid: str) -> dict[str, Any] | None:
        return next((c for c in self.collections if c.get("uid") == uid), None)

    def in_collection(self, uid: str) -> list[dict[str, Any]]:
        c = self.collection(uid) or {}
        by = {i.get("uid"): i for i in self.items}
        return [by[u] for u in c.get("entries") or [] if u in by]

    def get(self, uid: str) -> dict[str, Any] | None:
        return next((i for i in self.items if i.get("uid") == uid), None)

    def figures(self) -> list[tuple[int, str]]:
        year = str(date.today().year)
        here = self.here()
        fin = [i for i in here if done(i)]
        out = [(len(here), "On the server"), (len(self.reading()), "Reading"), (len(fin), "Finished"),
               (sum(1 for i in fin if str(i.get("finished_on") or "").startswith(year)), "Finished this year")]
        return [f for n, f in enumerate(out) if n == 0 or f[0] > 0]

    def search(self, query: str) -> list[dict[str, Any]]:
        return [i for i in self.here() if matches(i, query)] if query.strip() else self.here()
