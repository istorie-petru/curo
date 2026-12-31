"""Automatic details and covers for library entries from public services: Open Library and Google Books, Crossref, AniList,
TVmaze, and TMDB (with a key) or the iTunes search for films.

Only these fixed hosts are ever asked, and covers are only downloaded from their image hosts.
Feature document: docs/canon.md (7. Library, reader and Plack)
"""

from __future__ import annotations

import html
import io
import itertools
import json
import re
import time
import urllib.parse
import urllib.request
from typing import Any, Callable

from ... import outside
from ...log import get_logger

log = get_logger("media")

TIMEOUT = 8
MAX_COVER_BYTES = 6 * 1024 * 1024
COVER_HOSTS = ("covers.openlibrary.org", "books.google.com", "s4.anilist.co", "static.tvmaze.com", "image.tmdb.org", "commons.wikimedia.org",
               "upload.wikimedia.org", "comicvine.gamespot.com")
COVER_HOST_SUFFIXES = (".mzstatic.com", ".steamstatic.com")
USER_AGENT = "Curodesk library (self-hosted)"
PROVIDERS = {"openlibrary": "Open Library", "googlebooks": "Google Books", "crossref": "Crossref", "anilist": "AniList", "tvmaze": "TVmaze", "tmdb": "TMDB", "itunes": "iTunes", "musicbrainz": "MusicBrainz", "acoustid": "AcoustID", "mangadex": "MangaDex", "steam": "Steam", "wikidata": "Wikidata", "comicvine": "Comic Vine"}
# The sources Settings lists: what each one is used for and whether it asks for a key.
SOURCES = {
    "openlibrary": {"used_for": "Books and web pages", "keyed": False},
    "googlebooks": {"used_for": "Books", "keyed": False, "optional_key": True},
    "crossref": {"used_for": "Articles and DOIs", "keyed": False},
    "anilist": {"used_for": "Anime and manga", "keyed": False},
    "tvmaze": {"used_for": "TV series", "keyed": False},
    "tmdb": {"used_for": "Films", "keyed": True},
    "itunes": {"used_for": "Films", "keyed": False},
    "musicbrainz": {"used_for": "Music albums, with the Cover Art Archive for covers", "keyed": False},  # music_brainz.py
    "acoustid": {"used_for": "Songs recognised by their sound, in Music's Edit song", "keyed": True},  # music_acoustid.py
    "mangadex": {"used_for": "Which volume holds each chapter of a manga added from a folder", "keyed": False},  # manga_folder.py
    "steam": {"used_for": "Games: title, year, studio and cover from the Steam store", "keyed": False},
    "wikidata": {"used_for": "Film posters from Wikimedia Commons, found by the TMDB id", "keyed": False},
    "comicvine": {"used_for": "Comics: details and covers, when AniList has no match", "keyed": True},
}
# Which app's settings page lists each source (Settings > Plugins, István 2026-12-27); Curotrack's lists them all.
SOURCE_APPS = {"curoread": ("openlibrary", "googlebooks", "comicvine", "anilist", "mangadex"), "curofinn": ("anilist", "tvmaze", "tmdb", "itunes", "wikidata")}  # Curotrack's lists them all, Steam (games) among them


class LookupError_(Exception):
    """A service could not be reached or answered something unreadable."""

    def __init__(self, message: str, status: int | None = None, retry_after: float = 0) -> None:
        super().__init__(message)
        self.status, self.retry_after = status, retry_after

    @property
    def passing(self) -> bool:
        """Worth asking again: no answer at all, too many requests, or the service's own trouble."""
        return self.status is None or self.status == 429 or self.status >= 500


def _fetch(url: str, data: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = TIMEOUT) -> bytes:
    request = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https hosts only)
            body = response.read(MAX_COVER_BYTES + 1)
        outside.record(url, True)
        return body
    except Exception as exc:  # network, TLS, HTTP status: all mean "not reachable now"
        status = getattr(exc, "code", None)
        if outside.counts_as_down(status if isinstance(status, int) else None):
            outside.record(url, False, str(exc))
        wait = str((getattr(exc, "headers", None) or {}).get("Retry-After") or "")
        raise LookupError_(str(exc), status if isinstance(status, int) else None, float(wait) if wait.isdigit() else 0) from exc


def patiently(ask: Callable[[], Any], within: float, pause: float = 1.0) -> Any:
    """ask(), repeated with growing pauses (never shorter than the service asks) while the trouble may pass and `within` seconds last."""
    until = time.monotonic() + within
    while True:
        try:
            return ask()
        except LookupError_ as exc:
            wait = max(pause, exc.retry_after)
            if not exc.passing or time.monotonic() + wait >= until:
                raise
            time.sleep(wait)
            pause *= 2


def _json(url: str, data: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = TIMEOUT) -> Any:
    try:
        extra = {} if timeout == TIMEOUT else {"timeout": timeout}
        return json.loads(_fetch(url, data, headers, **extra))
    except ValueError as exc:
        raise LookupError_("unreadable answer") from exc


def _text(value: Any) -> str:
    text = re.sub(r"<br\s*/?>", "\n", str(value or ""))
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def split_name(name: str) -> dict[str, str]:
    """"Ursula K. Le Guin" into family "Le Guin" and given "Ursula K."; a "Family, Given" name keeps its order."""
    name = " ".join((name or "").split())
    if "," in name:
        family, _, given = name.partition(",")
        return {"family": family.strip(), "given": given.strip()}
    parts = name.split(" ")
    if len(parts) == 1:
        return {"family": name, "given": ""}
    cut = len(parts) - 1
    while cut > 1 and parts[cut - 1].lower() in ("le", "la", "de", "da", "van", "von", "der", "del", "di", "du"):
        cut -= 1
    return {"family": " ".join(parts[cut:]), "given": " ".join(parts[:cut])}


def _candidate(**fields: Any) -> dict[str, Any]:
    base = {"provider": "", "id": "", "title": "", "subtitle": "", "authors": [], "year": "", "publisher": "", "isbn": "", "doi": "",
            "container_title": "", "volume": "", "issue": "", "pages": "", "url": "", "total": 0, "summary": "", "cover_url": "", "type": ""}
    base.update({k: v for k, v in fields.items() if v not in (None, "")})
    return base


def _openlibrary(q: str, isbn: str = "") -> list[dict[str, Any]]:
    params = {"limit": "8", "fields": "key,title,subtitle,author_name,first_publish_year,isbn,publisher,number_of_pages_median,cover_i"}
    params["isbn" if isbn else "q"] = isbn or q
    data = _json("https://openlibrary.org/search.json?" + urllib.parse.urlencode(params))
    out = []
    for d in data.get("docs", [])[:8]:
        out.append(_candidate(provider="openlibrary", id=d.get("key", ""), type="book", title=d.get("title", ""), subtitle=d.get("subtitle", ""),
                              authors=[split_name(a) for a in d.get("author_name", [])[:4]], year=str(d.get("first_publish_year") or ""),
                              publisher=(d.get("publisher") or [""])[0], isbn=isbn or next((i for i in d.get("isbn", []) if len(i) == 13), ""),
                              total=d.get("number_of_pages_median") or 0,
                              cover_url=f"https://covers.openlibrary.org/b/id/{d['cover_i']}-L.jpg" if d.get("cover_i") else ""))
    return out


def _crossref_item(d: dict[str, Any]) -> dict[str, Any]:
    parts = ((d.get("issued") or {}).get("date-parts") or [[None]])[0]
    return _candidate(provider="crossref", id=d.get("DOI", ""), type="article-journal", title=(d.get("title") or [""])[0],
                      authors=[{"family": a.get("family", ""), "given": a.get("given", "")} for a in d.get("author", [])[:8] if a.get("family") or a.get("given")],
                      year=str(parts[0] or "") if parts else "", container_title=(d.get("container-title") or [""])[0], volume=d.get("volume", ""),
                      issue=d.get("issue", ""), pages=d.get("page", ""), doi=d.get("DOI", ""), url=d.get("URL", ""), publisher=d.get("publisher", ""),
                      summary=_text(d.get("abstract", "")))


def _crossref(q: str, doi: str = "") -> list[dict[str, Any]]:
    if doi:
        data = _json("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/"))
        return [_crossref_item(data.get("message") or {})]
    data = _json("https://api.crossref.org/works?" + urllib.parse.urlencode({"query.bibliographic": q, "rows": "8"}))
    return [_crossref_item(d) for d in (data.get("message") or {}).get("items", [])[:8]]


def _googlebooks(q: str, isbn: str = "", key: str = "") -> list[dict[str, Any]]:
    params = {"q": f"isbn:{isbn}" if isbn else q, "maxResults": "8", "printType": "books"}
    if key:
        params["key"] = key
    data = _json("https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(params))
    out = []
    for item in (data.get("items") or [])[:8] if isinstance(data, dict) else []:
        v = item.get("volumeInfo") or {}
        ids = {i.get("type"): i.get("identifier", "") for i in v.get("industryIdentifiers") or []}
        image = (v.get("imageLinks") or {}).get("thumbnail", "")
        out.append(_candidate(provider="googlebooks", id=item.get("id", ""), type="book", title=v.get("title", ""), subtitle=v.get("subtitle", ""),
                              authors=[split_name(a) for a in v.get("authors", [])[:4]], year=str(v.get("publishedDate", ""))[:4],
                              publisher=v.get("publisher", ""), isbn=ids.get("ISBN_13") or ids.get("ISBN_10") or isbn, total=v.get("pageCount") or 0,
                              summary=_text(v.get("description")), url=v.get("canonicalVolumeLink", ""),
                              cover_url=image.replace("http://", "https://").replace("&edge=curl", "")))
    return out


def _books(q: str, isbn: str, off: frozenset[str], google_key: str) -> list[dict[str, Any]]:
    """Open Library and Google Books side by side, their answers taken in turn; one source being down leaves the other."""
    asks = []
    if "openlibrary" not in off:
        asks.append(lambda: _openlibrary(q, isbn))
    if "googlebooks" not in off:
        asks.append(lambda: _googlebooks(q, isbn, google_key))
    lists, failed = [], None
    for ask in asks:
        try:
            lists.append(ask())
        except LookupError_ as exc:
            failed = exc
    if failed and not lists:  # an empty answer from a source that works is an answer
        raise failed
    return [found for turn in itertools.zip_longest(*lists) for found in turn if found]


_ANILIST_FIELDS = """id siteUrl format title { romaji english } startDate { year } episodes chapters volumes description(asHtml: false)
  coverImage { extraLarge large } genres tags { name rank }
  staff(perPage: 6, sort: RELEVANCE) { edges { role node { name { full } } } } studios(isMain: true) { nodes { name } }"""
_ANILIST_QUERY = "query ($q: String, $type: MediaType) { Page(perPage: 8) { media(search: $q, type: $type) { " + _ANILIST_FIELDS + " } } }"
_ANILIST_BY_ID = "query ($id: Int) { Media(id: $id) { " + _ANILIST_FIELDS + " } }"
_ANILIST_URL = re.compile(r"^https?://(?:www\.)?anilist\.co/(anime|manga)/(\d+)", re.I)
_ANILIST_PAUSE = 2.1  # AniList answers about 30 asks a minute (its degraded limit) before it says 429: one ask per 2.1 s, shared
_anilist_lock = __import__("threading").Lock()
_anilist_last = [0.0]


def _anilist_ask(body: bytes) -> Any:
    """One AniList ask, spaced from the last one (care runs ask from several threads), and asked again after a 429 as long as the
    service's Retry-After says (up to two minutes), so a long run is slowed, not cut short (2026-12-30)."""
    def once() -> Any:
        with _anilist_lock:
            wait = _anilist_last[0] + _ANILIST_PAUSE - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _anilist_last[0] = time.monotonic()
        return _json("https://graphql.anilist.co", body, {"Content-Type": "application/json"})

    return patiently(once, within=120, pause=5)


def _anilist_item(m: dict[str, Any], kind: str) -> dict[str, Any]:
    title = m.get("title") or {}
    reads = kind != "anime"  # manga, and a light novel kept as a book: the people are its writers
    people = [e["node"]["name"]["full"] for e in (m.get("staff") or {}).get("edges", []) if reads and "Story" in (e.get("role") or "")]
    studio = [n["name"] for n in (m.get("studios") or {}).get("nodes", [])]
    cover = m.get("coverImage") or {}
    tags = [t["name"] for t in m.get("tags") or [] if isinstance(t, dict) and t.get("name") and (t.get("rank") or 0) >= 60]
    return _candidate(provider="anilist", id=str(m.get("id", "")), type=kind, title=title.get("english") or title.get("romaji") or "",
                      subtitle=title.get("romaji") if title.get("english") and title.get("romaji") != title.get("english") else "",
                      authors=[split_name(p) for p in dict.fromkeys(people)], publisher=", ".join(studio) if kind == "anime" else "",
                      year=str((m.get("startDate") or {}).get("year") or ""),
                      total=(m.get("chapters") if reads else m.get("episodes")) or 0, url=m.get("siteUrl", ""),
                      summary=_text(m.get("description")), cover_url=cover.get("extraLarge") or cover.get("large") or "",
                      genres=list(m.get("genres") or []) + tags)


def _anilist(q: str, kind: str) -> list[dict[str, Any]]:
    body = json.dumps({"query": _ANILIST_QUERY, "variables": {"q": q, "type": "MANGA" if kind == "manga" else "ANIME"}}).encode()
    data = _anilist_ask(body)
    return [_anilist_item(m, kind) for m in ((data.get("data") or {}).get("Page") or {}).get("media", [])]


def anilist_id(url: str, external: dict[str, Any] | None = None) -> tuple[str, int] | None:
    """("anime" or "manga", id) of an entry that names its AniList page (its url, or the id kept when it was added from AniList)."""
    m = _ANILIST_URL.match((url or "").strip())
    if m:
        return m.group(1).lower(), int(m.group(2))
    got = str((external or {}).get("anilist") or "")
    return ("", int(got)) if got.isdigit() else None


_ANILIST_LINKS = ("query ($ids: [Int]) { Page(perPage: 50) { media(id_in: $ids, type: ANIME) { id "
                  "relations { edges { relationType node { id type } } } } } }")


def anilist_links(ids: list[int]) -> dict[int, list[tuple[int, str]]]:
    """Each AniList anime's links to other anime (SEQUEL, PREQUEL, SIDE_STORY, PARENT...), up to 50 asked at once: what tells a show's
    later seasons and films from works that only share the start of a title (audit 2026-12-31: Lost is not Lost in Space). An id
    AniList does not answer gets an empty list."""
    out: dict[int, list[tuple[int, str]]] = {}
    for at in range(0, len(ids), 50):
        part = [int(i) for i in ids[at:at + 50]]
        data = _anilist_ask(json.dumps({"query": _ANILIST_LINKS, "variables": {"ids": part}}).encode())
        found = ((data.get("data") or {}).get("Page") or {}).get("media") or [] if isinstance(data, dict) else []
        for i in part:
            out[i] = []
        for m in found:
            edges = ((m.get("relations") or {}).get("edges")) or []
            out[int(m["id"])] = [(int(e["node"]["id"]), str(e.get("relationType") or "")) for e in edges
                                 if (e.get("node") or {}).get("type") == "ANIME" and (e.get("node") or {}).get("id")]
    return out


def by_anilist_id(ident: int, kind: str) -> dict[str, Any] | None:
    """The one AniList work with this id, as a candidate of the entry's own kind (a light novel stays a book); None when AniList has none."""
    try:
        data = _anilist_ask(json.dumps({"query": _ANILIST_BY_ID, "variables": {"id": int(ident)}}).encode())
    except LookupError_ as exc:
        if exc.status == 404:  # AniList answers an id it does not have with 404
            return None
        raise
    m = (data.get("data") or {}).get("Media") if isinstance(data, dict) else None
    return _anilist_item(m, kind) if m else None


def _tvmaze(q: str) -> list[dict[str, Any]]:
    data = _json("https://api.tvmaze.com/search/shows?" + urllib.parse.urlencode({"q": q}))
    out = []
    for hit in (data if isinstance(data, list) else [])[:8]:
        s = hit.get("show") or {}
        network = (s.get("network") or s.get("webChannel") or {}).get("name", "")
        out.append(_candidate(provider="tvmaze", id=str(s.get("id", "")), type="tv", title=s.get("name", ""), year=(s.get("premiered") or "")[:4],
                              publisher=network, url=s.get("url", ""), summary=_text(s.get("summary")),
                              cover_url=(s.get("image") or {}).get("original") or (s.get("image") or {}).get("medium") or ""))
    return out


def tvmaze_episode_count(show_id: str) -> int:
    try:
        return len(_json(f"https://api.tvmaze.com/shows/{int(show_id)}/episodes"))
    except (LookupError_, ValueError, TypeError):
        return 0


def tmdb_get(path: str, key: str, params: dict[str, str] | None = None) -> Any:
    """One TMDB v3 ask. Either credential from TMDB's API settings works: the short API Key goes in the address, the long API Read
    Access Token (it starts "eyJ") as a Bearer header (2026-12-30)."""
    key = key.strip()
    token = key.startswith("eyJ") and key.count(".") == 2
    query = urllib.parse.urlencode({**(params or {}), **({} if token else {"api_key": key})})
    return _json(f"https://api.themoviedb.org/3/{path}" + (f"?{query}" if query else ""), headers={"Authorization": f"Bearer {key}"} if token else None)


def _tmdb(q: str, key: str) -> list[dict[str, Any]]:
    data = tmdb_get("search/movie", key, {"query": q})
    return [_candidate(provider="tmdb", id=str(m.get("id", "")), type="film", title=m.get("title", ""),
                       subtitle=m.get("original_title") if m.get("original_title") != m.get("title") else "", year=(m.get("release_date") or "")[:4],
                       summary=m.get("overview", ""), url=f"https://www.themoviedb.org/movie/{m.get('id')}",
                       cover_url=f"https://image.tmdb.org/t/p/original{m['poster_path']}" if m.get("poster_path") else "")  # the full poster: kept up to 1200x1800
            for m in data.get("results", [])[:8]]


_ITUNES_PAUSE = 3.1  # Apple's search answers about 20 asks a minute, then 403 or 429: one ask per 3.1 s, shared by the care threads
_itunes_lock = __import__("threading").Lock()
_itunes_last = [0.0]


def _itunes_ask(url: str) -> Any:
    """One iTunes search, spaced from the last one and asked again while Apple says it is asked too often (2026-12-30: a film
    lookup of 29 failed every one)."""
    def once() -> Any:
        with _itunes_lock:
            wait = _itunes_last[0] + _ITUNES_PAUSE - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _itunes_last[0] = time.monotonic()
        try:
            return _json(url)
        except LookupError_ as exc:
            if exc.status == 403:  # Apple's "too many requests" is often a bare 403
                raise LookupError_(str(exc), 429, max(exc.retry_after, 20)) from exc
            raise

    return patiently(once, within=90, pause=10)


def _itunes(q: str) -> list[dict[str, Any]]:
    data = _itunes_ask("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": q, "media": "movie", "entity": "movie", "limit": "8"}))
    return [_candidate(provider="itunes", id=str(m.get("trackId", "")), type="film", title=m.get("trackName", ""),
                       authors=[split_name(m["artistName"])] if m.get("artistName") else [], year=(m.get("releaseDate") or "")[:4],
                       summary=m.get("longDescription", ""), url=m.get("trackViewUrl", ""),
                       cover_url=(m.get("artworkUrl100") or "").replace("100x100bb", "1200x1200bb"))
            for m in data.get("results", [])[:8]]


_ISBN = re.compile(r"^(97[89])?\d{9}[\dXx]$")
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")


_STEAM = "https://store.steampowered.com/api/"
_STEAM_EXTRA = re.compile(r"\b(soundtrack|OST|demo|artbook|art book)\b", re.I)  # the store lists these as apps too; they are not games


def _steam(q: str) -> list[dict[str, Any]]:
    """Games from the Steam store: its search, then the details (year, studio, summary) of the first few."""
    data = _json(_STEAM + "storesearch/?" + urllib.parse.urlencode({"term": q, "l": "english", "cc": "US"}))
    out = []
    games = [g for g in (data.get("items") or []) if g.get("type") == "app" and not _STEAM_EXTRA.search(g.get("name") or "")] if isinstance(data, dict) else []
    for i, g in enumerate(games[:8]):
        app_id = str(g.get("id", ""))
        found = {"year": "", "publisher": "", "summary": ""}
        if i < 4:
            try:
                d = ((_json(_STEAM + "appdetails?" + urllib.parse.urlencode({"appids": app_id, "l": "english"})) or {}).get(app_id) or {}).get("data") or {}
                found = {"year": (re.findall(r"\d{4}", (d.get("release_date") or {}).get("date", "")) or [""])[0],
                         "publisher": ", ".join(d.get("developers") or d.get("publishers") or []), "summary": _text(d.get("short_description"))}
            except (LookupError_, AttributeError):
                pass
        out.append(_candidate(provider="steam", id=app_id, type="game", title=g.get("name", ""), url=f"https://store.steampowered.com/app/{app_id}",
                              cover_url=f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{app_id}/library_600x900.jpg", **found))
    return out


def _comicvine(q: str, key: str) -> list[dict[str, Any]]:
    """Comic series (volumes) from Comic Vine, which needs a free key and a User-Agent of its own."""
    data = _json("https://comicvine.gamespot.com/api/search/?" + urllib.parse.urlencode(
        {"api_key": key, "format": "json", "resources": "volume", "query": q, "limit": "8",
         "field_list": "id,name,start_year,publisher,image,deck,description,site_detail_url,count_of_issues"}))
    out = []
    for v in (data.get("results") or [])[:8] if isinstance(data, dict) else []:
        image = v.get("image") or {}
        out.append(_candidate(provider="comicvine", id=str(v.get("id", "")), type="comic", title=v.get("name", ""), year=str(v.get("start_year") or ""),
                              publisher=(v.get("publisher") or {}).get("name", ""), summary=_text(v.get("deck") or v.get("description")),
                              url=v.get("site_detail_url", ""), total=v.get("count_of_issues") or 0,
                              cover_url=image.get("original_url") or image.get("super_url") or ""))
    return out


def comics(q: str, key: str, off: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """Comic Vine's answer for a comic AniList did not know; [] without a key or with the source off."""
    return [] if not key or "comicvine" in off else _comicvine(" ".join((q or "").split())[:200], key)


def ol_isbn_cover(isbn: str) -> str:
    """Open Library's cover for an ISBN; the address answers 404 when it has none (default=false), so it is only a candidate."""
    bare = re.sub(r"[^0-9Xx]", "", isbn or "")
    return f"https://covers.openlibrary.org/b/isbn/{bare}-L.jpg?default=false" if _ISBN.match(bare) else ""


_WIKIDATA = "https://www.wikidata.org/w/api.php?"
_COVER_CLAIMS = ("P3383", "P18")  # film poster, then image (a book's cover or title page)


def wikidata_cover(tmdb_id: str = "") -> str:
    """A poster on Wikimedia Commons for the film Wikidata knows by its TMDB id (P4947); "" when none. Only an id is used: a
    title alone is too loose to pick a picture by, and Wikidata keeps ISBNs hyphenated in many ways, so books go by Open Library."""
    asks = [f"haswbstatement:P4947={int(tmdb_id)}"] if str(tmdb_id or "").isdigit() else []
    for ask in asks:
        found = _json(_WIKIDATA + urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": ask, "srlimit": "1", "format": "json"}))
        hits = ((found or {}).get("query") or {}).get("search") or []
        if not hits:
            continue
        claims = (_json(_WIKIDATA + urllib.parse.urlencode({"action": "wbgetclaims", "entity": hits[0]["title"], "format": "json"})) or {}).get("claims") or {}
        for prop in _COVER_CLAIMS:
            for claim in claims.get(prop) or []:
                name = (((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value"))
                if isinstance(name, str) and name:
                    return "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(name.replace(" ", "_")) + "?width=1200"
    return ""


def best_cover(urls: list[str], enough: int = 1200) -> bytes | None:
    """The largest picture among the candidates, as WebP (2026-12-30: covers looked blurry): each is downloaded in turn until one is
    at least `enough` pixels tall; a missing or broken one is passed over."""
    from PIL import Image

    best, height = None, 0
    for url in dict.fromkeys(u for u in urls if u):
        data = download_cover(url)
        if not data:
            continue
        try:
            with Image.open(io.BytesIO(data)) as img:
                h = img.size[1]
        except Exception:  # noqa: BLE001
            continue
        if h > height:
            best, height = data, h
        if height >= enough:
            break
    return best


def search(kind: str, q: str, tmdb_key: str = "", off: frozenset[str] = frozenset(), google_key: str = "", comic_key: str = "") -> list[dict[str, Any]]:
    """Candidates for an entry of `kind` matching `q` (a title, an ISBN or a DOI). Raises LookupError_ when the service fails."""
    q = " ".join((q or "").split())[:200]
    if not q:
        return []
    if kind == "game":
        return [] if "steam" in off else _steam(q)
    bare = q.replace("-", "").replace(" ", "")
    if _DOI.match(q.removeprefix("https://doi.org/")):
        return [] if "crossref" in off else _crossref("", q.removeprefix("https://doi.org/"))
    provider = provider_for(kind, tmdb_key, off, comic_key)
    if provider == "comicvine":
        return _comicvine(q, comic_key)
    if provider == "openlibrary":
        return _books(q, bare if _ISBN.match(bare) else "", off, google_key)
    if provider in ("", *off):
        return []
    if kind in ("manga", "anime"):
        return _anilist(q, kind)
    if kind == "tv":
        return _tvmaze(q)
    if kind == "film":
        if provider_for(kind, tmdb_key, off) != "tmdb":
            return _itunes(q)
        try:
            return _tmdb(q, tmdb_key)
        except LookupError_ as exc:
            if exc.status not in (401, 403) or "itunes" in off:
                raise
            log.warning("TMDB refused the key (%s); films are looked up with iTunes", exc.status)
            return _itunes(q)  # a key TMDB refuses: Settings shows it; the lookup still answers
    if kind in ("article-journal", "conference-paper", "report"):
        return _crossref(q)
    return []


def film_lookup_needs(tmdb_key: str = "", off: frozenset[str] = frozenset()) -> str:
    """What film lookups use and need, in words, for the connector and a failed lookup's reason."""
    if tmdb_key and "tmdb" not in off:
        return "Films are looked up with TMDB, using the key in Tracker's settings (Online sources); if TMDB refuses the key, with iTunes."
    if "itunes" in off:
        return ("Films have no source: iTunes is switched off and no TMDB key is set. Switch iTunes on, or add a free TMDB key "
                "(themoviedb.org, Settings > API) in Tracker's settings, Online sources.")
    return ("Films are looked up with Apple's iTunes search (no key; about 20 lookups a minute, which Tracker spaces out). "
            "A free TMDB key (themoviedb.org, Settings > API) in Tracker's settings, Online sources, gives better film matches.")


def provider_for(kind: str, tmdb_key: str = "", off: frozenset[str] = frozenset(), comic_key: str = "") -> str:
    """The source that answers for a kind; "" when its source is switched off. Comics ask Comic Vine with its key, else Open Library."""
    if kind == "comic" and comic_key and "comicvine" not in off:
        return "comicvine"
    if kind == "game":
        return "" if "steam" in off else "steam"
    if kind in ("manga", "anime"):
        return "anilist"
    if kind == "tv":
        return "tvmaze"
    if kind == "film":
        return "tmdb" if tmdb_key and "tmdb" not in off else ("itunes" if "itunes" not in off else "")
    if kind in ("article-journal", "conference-paper", "report"):
        return "crossref"
    return "openlibrary"


def cover_allowed(url: str) -> bool:
    parts = urllib.parse.urlsplit(url or "")
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host in COVER_HOSTS or host.endswith(COVER_HOST_SUFFIXES))


def to_webp(data: bytes, max_width: int = 1200, max_height: int = 1800, quality: int = 92) -> bytes | None:
    """Any image Pillow reads, shrunk to fit and saved as WebP; None for bytes that are not an image."""
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            img = img.convert("RGBA") if img.mode in ("P", "LA") else img
            img = img.convert("RGB") if img.mode not in ("RGB", "RGBA") else img
            img.thumbnail((max_width, max_height))
            out = io.BytesIO()
            img.save(out, "WEBP", quality=quality, method=5)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return None


def download_cover(url: str, thumbnail: bool = False) -> bytes | None:
    """The cover at `url` as WebP, or None when the host is not a known image host, the download fails or it is no image."""
    if not cover_allowed(url):
        return None
    try:
        data = _fetch(url, headers={"Accept": "image/*"})
    except LookupError_ as exc:
        log.warning("Cover download from %s failed: %s", urllib.parse.urlsplit(url).hostname, exc)
        return None
    if len(data) > MAX_COVER_BYTES:
        return None
    return to_webp(data, 240, 360, 85) if thumbnail else to_webp(data)


FILLABLE = ("title", "subtitle", "year", "container_title", "volume", "issue", "pages", "summary", "url")


def merge(current: dict[str, Any], found: dict[str, Any], replace: bool = False) -> dict[str, Any]:
    """The fields to write from a chosen candidate: only blank ones unless `replace`."""
    out: dict[str, Any] = {}
    for key in FILLABLE:
        if found.get(key) and (replace or not current.get(key)):
            out[key] = str(found[key]).strip()
    if found.get("authors") and (replace or not current.get("authors")):
        out["authors"] = found["authors"]
    if found.get("total") and (replace or not current.get("progress_total")):
        out["progress_total"] = int(found["total"])
    return out
