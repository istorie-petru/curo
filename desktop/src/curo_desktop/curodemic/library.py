"""Books and articles from the Library (Plack), read here, with their highlights.

Everything read is kept in the cache (the list, a book's contents, each section read, its highlights), so what was opened
once reads the same offline. A highlight made here gets its own uid at once and is sent straight away when the server answers,
else it waits in the desktop's outbox (the service sends it, sending twice makes one). The server gathers a book's highlights
into the note "Highlights: <title>", which arrives with the synced Notes folder.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Callable

from .. import paths

BOOK_TYPES = {"book", "chapter", "thesis", "report"}
ARTICLE_PREFIXES = ("article", "paper-conference", "webpage", "post", "entry")
MORE_CALLS = 15
READABLE = {"epub", "pdf", "txt", "md", "html", "fb2", "mobi", "azw3", "docx", "odt"}


def _dir() -> Path:
    d = paths.cache_dir() / "curodemic"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read(name: str) -> Any:
    try:
        return json.loads((_dir() / name).read_text())
    except (OSError, ValueError):
        return None


def _keep(name: str, value: Any) -> None:
    p = _dir() / name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False))
    tmp.replace(p)


def kind_of(item: dict[str, Any]) -> str:
    t = str(item.get("type") or "")
    if t in BOOK_TYPES:
        return "books"
    if t.startswith(ARTICLE_PREFIXES):
        return "articles"
    return ""


def readable(item: dict[str, Any]) -> bool:
    return any(str(f.get("format") or "").lower() in READABLE for f in item.get("files") or [])


class Offline(Exception):
    """The server could not be reached and nothing is kept here for this."""


class NotConnected(Exception):
    """This computer is not connected to a Curo server."""


class ConnectAgain(Exception):
    """This computer was paired before it was allowed this (a 403): connecting it again from Curo's Settings gives it."""


class Library:
    def __init__(self, api_factory: Callable[[], Any] | None = None):
        self._factory = api_factory

    def api(self):
        if self._factory:
            return self._factory()
        from .. import config, tokens
        from ..api import connect

        cfg = config.load()
        if not cfg.server or not tokens.load():
            raise NotConnected()
        return connect(timeout=12)

    def _online(self, call: Callable[[Any], Any], kept: str, fresh: Callable[[Any], Any] = lambda x: x) -> tuple[Any, bool]:
        """(answer, from the server) — the server's when it answers, else what is kept, else Offline."""
        from ..api import ApiError, AuthError, Unreachable

        try:
            answer = fresh(call(self.api()))
        except NotConnected:
            raise
        except (Unreachable, OSError) as exc:
            have = _read(kept)
            if have is None:
                raise Offline(str(exc)) from None
            return have, False
        except (AuthError, ApiError) as exc:
            if exc.status == 403:
                raise ConnectAgain(str(exc)) from None
            have = _read(kept)
            if have is None:
                if isinstance(exc, ApiError) and exc.status == 422:
                    raise LookupError(str(exc)) from None
                raise Offline(str(exc)) from None
            return have, False
        _keep(kept, answer)
        return answer, True

    # The list --------------------------------------------------------------------------------------------------------

    def items(self, kind: str) -> tuple[list[dict[str, Any]], bool]:
        """Books or articles that have a file to read, newest first, and whether the list is fresh from the server."""
        def get(api) -> list[dict[str, Any]]:
            out = list(api.media_items().get("items") or [])
            return [{k: i.get(k) for k in ("uid", "title", "authors", "type", "year", "files", "added_at", "read_fraction", "publisher",
                                           "place", "edition", "container_title", "pages", "has_cover")} for i in out]

        everything, fresh = self._online(get, "items.json")
        picked = [i for i in everything if kind_of(i) == kind and readable(i)]
        return sorted(picked, key=lambda i: str(i.get("added_at") or ""), reverse=True), fresh

    def cover(self, uid: str, size: int = 300) -> bytes | None:
        """A book's cover, kept on this computer once fetched; None when it has none or the server isn't reached."""
        kept = _dir() / "covers" / f"{uid}-{size}"
        try:
            return kept.read_bytes() or None
        except OSError:
            pass
        try:
            got = self.api().media_cover(uid, size=size)
        except Exception:  # noqa: BLE001  no cover, offline: a plain tile is drawn
            return None
        if not isinstance(got, (bytes, bytearray)):
            return None
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(bytes(got))
        return bytes(got)

    def style(self, uid: str) -> str:
        """The citation style the server is set to (asked through one entry's citation forms), kept for offline."""
        try:
            got = self.api().media_citation(uid)
            style = str((got or {}).get("style") or "")
            if style:
                _keep("style.json", style)
                return style
        except Exception:  # noqa: BLE001
            pass
        return _read("style.json") or "chicago"

    def organisation(self) -> dict[str, Any]:
        """Curo's spaces (icon, colour) and tags (space, icon, colour), kept for offline; empty lists when never asked."""
        def get(api) -> dict[str, Any]:
            spaces = api.t.request("GET", "/api/v1/spaces", {}).get("items") or []
            tags = [t for t in api.t.request("GET", "/api/v1/tags", {}).get("items") or [] if not t.get("archived")]
            return {"spaces": [{k: x.get(k) or "" for k in ("name", "icon", "color")} for x in spaces],
                    "tags": [{k: x.get(k) or "" for k in ("name", "space", "icon", "color")} for x in tags]}
        try:
            got, _fresh = self._online(get, "organisation.json")
        except Exception:  # noqa: BLE001  not connected and nothing kept
            got = _read("organisation.json")
        return got if isinstance(got, dict) else {"spaces": [], "tags": []}

    def kept_organisation(self) -> dict[str, Any]:
        got = _read("organisation.json")
        return got if isinstance(got, dict) else {"spaces": [], "tags": []}

    def links(self) -> tuple[list[dict[str, Any]], bool]:
        """Pineart's saved links (title, url), newest first."""
        def get(api) -> list[dict[str, Any]]:
            return [{k: i.get(k) for k in ("uid", "title", "url", "site", "created_at")} for i in api.list_links().get("items") or []]

        return self._online(get, "links.json")

    def item(self, uid: str) -> dict[str, Any] | None:
        for i in _read("items.json") or []:
            if i.get("uid") == uid:
                return i
        return None

    # Reading ---------------------------------------------------------------------------------------------------------

    def contents(self, uid: str) -> dict[str, Any]:
        return self._online(lambda api: api.book_contents(uid), f"books/{uid}/contents.json")[0]

    def section(self, uid: str, n: int) -> str:
        """The text of one section (a chapter, or a page of a PDF), kept once read."""
        def get(api) -> dict[str, Any]:
            passages = next((s.get("passages") for s in (self.contents(uid).get("items") or []) if s.get("section") == n), 0)
            answer = api.read_book(uid, section=n)
            parts, start = [answer.get("text") or ""], answer.get("first_hit", 0)
            end = start + max(int(passages or 0), 1) - 1
            for _ in range(MORE_CALLS):  # a long chapter comes in a few reads (the server gives 6000 characters a call)
                nxt = answer.get("next_hit")
                if not passages or nxt is None or nxt > end:
                    break
                answer = api.read_book(uid, hit=nxt, before=0, after=5)
                parts.append(answer.get("text") or "")
            return {"text": "\n\n".join(p for p in parts if p)}

        return self._online(get, f"books/{uid}/section-{n}.json")[0].get("text", "")

    def reading(self, uid: str) -> dict[str, Any]:
        """Highlights, bookmarks and the place, with the highlights made here that still wait added in."""
        try:
            have = self._online(lambda api: api.media_reading(uid), f"books/{uid}/reading.json")[0]
        except Offline:
            have = {"highlights": [], "bookmarks": []}
        known = {h.get("uid") for h in have.get("highlights") or []}
        waiting = [h for h in _read(f"books/{uid}/waiting.json") or [] if h.get("uid") not in known]
        out = {**have, "highlights": list(have.get("highlights") or []) + waiting}
        mine = _read(f"books/{uid}/place.json")  # a place read here that the server hasn't had yet
        if mine and mine.get("waiting"):
            theirs = have.get("position") or {}
            if str(mine.get("at") or "") >= str(theirs.get("updated_at") or ""):
                out["position"] = {"cfi": "", "fraction": mine.get("fraction") or 0, "updated_at": mine.get("at")}
            self.place(uid, float(mine.get("fraction") or 0), str(mine.get("at") or ""))
        return out

    def place(self, uid: str, fraction: float, at: str = "") -> bool:
        """The place read, shared with Plack on the web and the phone (canon: one place per book). A desktop chapter has no
        EPUB CFI, so it sends the fraction alone, which the other readers go to. Kept here when the server isn't reached and
        sent the next time; an older place never replaces a newer one (the server checks `at`)."""
        from datetime import datetime, timezone

        at = at or datetime.now(timezone.utc).isoformat()
        fraction = max(0.0, min(1.0, fraction))
        try:
            self.api().media_position(uid, body={"cfi": "", "fraction": round(fraction, 5), "at": at})
            _keep(f"books/{uid}/place.json", {"fraction": fraction, "at": at, "waiting": False})
            return True
        except Exception:  # noqa: BLE001  offline or not connected: kept, sent later
            _keep(f"books/{uid}/place.json", {"fraction": fraction, "at": at, "waiting": True})
            return False

    def highlight(self, uid: str, quote: str, section: int | None = None, note: str = "", color: str = "yellow") -> dict[str, Any]:
        """Keeps a highlight: sent now if the server answers, else waiting in the outbox. Answers it (with its own uid)."""
        from ..api import ApiError, AuthError, Unreachable

        body = {"uid": uuid.uuid4().hex, "quote": quote.strip(), "section": section, "note": note, "color": color}
        waiting = _read(f"books/{uid}/waiting.json") or []
        try:
            self.api().media_add_highlight(uid, body=body)
            kept = _read(f"books/{uid}/reading.json") or {"highlights": []}
            kept.setdefault("highlights", []).append(body)
            _keep(f"books/{uid}/reading.json", kept)
        except (Unreachable, AuthError, OSError, NotConnected):
            waiting.append(body)
            _keep(f"books/{uid}/waiting.json", waiting)
            from ..cache import Cache

            Cache().queue("highlights", "create", uid, body)
        except ApiError as exc:
            raise LookupError(str(exc)) from None
        return body

    def search(self, uid: str, query: str) -> list[dict[str, Any]]:
        """Places in the book where the words are: {hit, snippet, section, title}. Online only."""
        from ..api import ApiError, AuthError, Unreachable

        try:
            return list((self.api().search_book(uid, q=query, limit=100) or {}).get("hits") or [])
        except (Unreachable, AuthError, OSError) as exc:
            raise Offline(str(exc)) from None
        except ApiError as exc:
            raise LookupError(str(exc)) from None

    def bookmark(self, uid: str, section: int, fraction: float, label: str) -> dict[str, Any]:
        """A bookmark kept on the server (made here with its own uid, so sending twice makes one). Online only."""
        from ..api import ApiError, AuthError, Unreachable

        body = {"uid": uuid.uuid4().hex, "section": section, "fraction": round(fraction, 4), "label": label[:120]}
        try:
            self.api().media_add_bookmark(uid, body=body)
        except (Unreachable, AuthError, OSError) as exc:
            raise Offline(str(exc)) from None
        except ApiError as exc:
            raise LookupError(str(exc)) from None
        kept = _read(f"books/{uid}/reading.json") or {}
        kept.setdefault("bookmarks", []).append(body)
        _keep(f"books/{uid}/reading.json", kept)
        return body

    def unbookmark(self, uid: str, bookmark: str) -> None:
        from ..api import ApiError, AuthError, Unreachable

        try:
            self.api().media_remove_bookmark(uid, bookmark)
        except (Unreachable, AuthError, OSError) as exc:
            raise Offline(str(exc)) from None
        except ApiError as exc:
            if exc.status != 404:
                raise LookupError(str(exc)) from None
        kept = _read(f"books/{uid}/reading.json") or {}
        kept["bookmarks"] = [b for b in kept.get("bookmarks") or [] if b.get("uid") != bookmark]
        _keep(f"books/{uid}/reading.json", kept)

    def waiting(self) -> int:
        """Highlights made here that the server has not had yet (all books)."""
        from ..cache import Cache

        return sum(1 for e in Cache().outbox() if e["kind"] == "highlights")


def sent(book_uid: str, highlight_uid: str) -> None:
    """The service sent a waiting highlight: it leaves the waiting list and joins the kept reading."""
    waiting = _read(f"books/{book_uid}/waiting.json") or []
    gone = [h for h in waiting if h.get("uid") == highlight_uid]
    _keep(f"books/{book_uid}/waiting.json", [h for h in waiting if h.get("uid") != highlight_uid])
    if gone:
        kept = _read(f"books/{book_uid}/reading.json") or {"highlights": []}
        kept.setdefault("highlights", []).append(gone[0])
        _keep(f"books/{book_uid}/reading.json", kept)
