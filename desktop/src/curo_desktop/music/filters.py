"""Sound's Filters, as on the web (static/sound/filters.js): the songs every page draws from (genre, decade, liked, and
country or language where the server gave them) and each list's own order. Plain functions over track rows, so the window
only draws what they hand back."""

from __future__ import annotations

from typing import Any, Iterable

ORDERS: dict[str, list[tuple[str, str]]] = {
    "songs": [("album", "Album"), ("title", "Title"), ("artist", "Artist"), ("added", "Newest Added"), ("plays", "Most Played")],
    "albums": [("artist", "Artist"), ("name", "Name"), ("year", "Year"), ("added", "Newest Added")],
    "artists": [("name", "Name"), ("plays", "Most Played")],
    "genres": [("name", "Name"), ("songs", "Most Songs")],
}
DEFAULT_ORDER = {kind: choices[0][0] for kind, choices in ORDERS.items()}
FIELDS = ("genre", "decade", "country", "language", "liked")


def who(t: dict[str, Any]) -> str:
    return t.get("albumartist") or t.get("artist") or ""


def genres_of(t: dict[str, Any]) -> list[str]:
    """A song may hold up to three genres ("a; b; c")."""
    return sorted({x.strip() for x in (t.get("genre") or "").replace(",", ";").split(";") if x.strip()}, key=str.casefold)


def decade(t: dict[str, Any]) -> str:
    y = str(t.get("year") or "")[:4]
    return f"{int(y) // 10 * 10}" if y.isdigit() and int(y) > 0 else ""


def keep(t: dict[str, Any], f: dict[str, str]) -> bool:
    return ((not f.get("genre") or f["genre"] in genres_of(t)) and (not f.get("decade") or decade(t) == f["decade"])
            and (not f.get("country") or t.get("country") == f["country"]) and (not f.get("language") or t.get("language") == f["language"])
            and (not f.get("liked") or bool(t.get("favourite"))))


def pick(tracks: Iterable[dict[str, Any]], f: dict[str, str]) -> list[dict[str, Any]]:
    return [t for t in tracks if keep(t, f)] if any(f.get(k) for k in FIELDS) else list(tracks)


def active(f: dict[str, str]) -> int:
    return sum(1 for k in FIELDS if f.get(k))


def choices(tracks: list[dict[str, Any]]) -> dict[str, list[tuple[str, str]]]:
    """What each filter can be set to, from the songs there are: (value, label), in a sensible order."""
    genres = sorted({g for t in tracks for g in genres_of(t)}, key=str.casefold)
    decades = sorted({d for t in tracks if (d := decade(t))}, reverse=True)
    countries = sorted({t["country"] for t in tracks if t.get("country")}, key=str.casefold)
    languages = sorted({t["language"] for t in tracks if t.get("language")}, key=str.casefold)
    return {"genre": [(g, g) for g in genres], "decade": [(d, d + "s") for d in decades],
            "country": [(c, c) for c in countries], "language": [(x, x) for x in languages]}


def _plays(rows: Iterable[dict[str, Any]]) -> int:
    return sum(int(t.get("plays") or 0) for t in rows)


def order_songs(tracks: list[dict[str, Any]], how: str) -> list[dict[str, Any]]:
    if how == "title":
        return sorted(tracks, key=lambda t: (t.get("title") or "").casefold())
    if how == "artist":
        return sorted(tracks, key=lambda t: ((t.get("artist") or "").casefold(), (t.get("title") or "").casefold()))
    if how == "added":
        return sorted(tracks, key=lambda t: (str(t.get("added") or ""), t.get("mtime") or 0), reverse=True)
    if how == "plays":
        return sorted(tracks, key=lambda t: -int(t.get("plays") or 0))
    return sorted(tracks, key=lambda t: (who(t).casefold(), (t.get("album") or "").casefold(), t.get("disc") or 0, t.get("track") or 0,
                                         (t.get("title") or "").casefold()))


def albums(tracks: list[dict[str, Any]], how: str = "artist") -> list[dict[str, Any]]:
    """The albums of these songs, shaped as Library.albums() rows, plus year and when added for the orders."""
    by: dict[tuple[str, str], dict[str, Any]] = {}
    for t in tracks:
        if not t.get("album"):
            continue
        a = by.setdefault((who(t), t["album"]), {"artist": who(t), "album": t["album"], "tracks": 0, "here": 0, "path": "",
                                                 "year": "", "added": "", "mtime": 0})
        a["tracks"] += 1
        if t.get("path"):
            a["here"] += 1
            a["path"] = min(a["path"], t["path"]) if a["path"] else t["path"]
        a["year"] = min(a["year"], str(t.get("year") or "")) if a["year"] and t.get("year") else (a["year"] or str(t.get("year") or ""))
        a["added"] = max(a["added"], str(t.get("added") or ""))
        a["mtime"] = max(a["mtime"], t.get("mtime") or 0)
    rows = list(by.values())
    name = lambda a: (a["album"].casefold(), a["artist"].casefold())  # noqa: E731
    if how == "name":
        return sorted(rows, key=name)
    if how == "year":
        return sorted(rows, key=lambda a: (-(int(a["year"][:4]) if a["year"][:4].isdigit() else 0), name(a)))
    if how == "added":
        return sorted(rows, key=lambda a: (a["added"], a["mtime"]), reverse=True)
    return sorted(rows, key=lambda a: (a["artist"].casefold(), a["album"].casefold()))


def artists(tracks: list[dict[str, Any]], how: str = "name") -> list[dict[str, Any]]:
    """The artists of these songs, shaped as Library.artists() rows."""
    by: dict[str, dict[str, Any]] = {}
    for t in tracks:
        name = who(t)
        if not name:
            continue
        a = by.setdefault(name, {"artist": name, "tracks": 0, "albums": set(), "path": "", "paths": [], "plays": 0})
        a["tracks"] += 1
        a["plays"] += int(t.get("plays") or 0)
        if t.get("album"):
            a["albums"].add(t["album"])
        if t.get("path"):
            a["paths"].append(t["path"])
    rows = []
    for a in by.values():
        paths = sorted(a["paths"])
        rows.append({**a, "albums": len(a["albums"]), "path": paths[0] if paths else "", "paths": "\n".join(paths)})
    if how == "plays":
        return sorted(rows, key=lambda a: (-a["plays"], a["artist"].casefold()))
    return sorted(rows, key=lambda a: a["artist"].casefold())


def genres(tracks: list[dict[str, Any]], how: str = "name") -> list[dict[str, Any]]:
    """The genres of these songs, shaped as Library.genres() rows."""
    counts: dict[str, int] = {}
    first: dict[str, dict[str, Any]] = {}
    for t in sorted(tracks, key=lambda t: (not t.get("album"), t.get("path") or "")):
        for g in genres_of(t):
            counts[g] = counts.get(g, 0) + 1
            first.setdefault(g, t)
    rows = [{"genre": g, "tracks": n, "first": first[g]} for g, n in counts.items()]
    if how == "songs":
        return sorted(rows, key=lambda g: (-g["tracks"], g["genre"].casefold()))
    return sorted(rows, key=lambda g: g["genre"].casefold())
