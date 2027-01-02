"""Curotrack's collections (István 2026-12-17), in the sidebar where Series were, like Calibre's shelves and Sound's playlists.

A collection is hand-picked (its entries in the order they were put there) or smart: rules pick from the library each time
it is shown, so it never needs looking after. An entry can be in many collections; deleting a collection leaves its entries.
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from typing import Any

from ... import db

MOST = 5000
VIEWS = {"books": lambda t: t not in ("manga", "comic", "film", "tv", "anime", "game", "podcast"), "comics": lambda t: t in ("manga", "comic"),
         "shows": lambda t: t in ("film", "tv", "anime")}
STATUSES = ("planned", "current", "finished", "paused", "dropped", "none")
ORDERS = ("added", "title", "year", "rating", "recent")
PARTS = ("", "read", "finn")  # Curotrack's own (""), or one player's (István 2026-12-26)
# Curogame's collections are Curotrack's since Curogame went (István 2026-12-27, D35); the stored "game" is read as Curotrack's.
GONE_PARTS = ("game",)
RULES = ("view", "kinds", "genre", "tag", "status", "author", "year_from", "year_to", "score_from", "order", "limit")
# The kinds a rule can name (István 2026-12-26: "a collection that combines Manga and Anime"), as Curotrack's page names them:
# journal articles, web pages, theses and reports are articles; any other type it does not know is a book.
KINDS = ("book", "comic", "manga", "article", "anime", "film", "tv", "game", "podcast")
ARTICLES = {"article-journal", "conference-paper", "report", "thesis", "webpage", "article"}


def kind_of(type_: str) -> str:
    return "article" if type_ in ARTICLES else type_ if type_ in KINDS else "book"


def _rules(value: Any) -> str:
    """Rules as stored: only known keys with sensible values; "" when nothing is left (then the collection is hand-picked)."""
    if not value:
        return ""
    if not isinstance(value, dict):
        raise ValueError("Rules are a set of named values")
    out: dict[str, Any] = {}
    for key, v in value.items():
        if key not in RULES:
            raise ValueError(f"Unknown rule {key}")
        if v in (None, "", 0, []):
            continue
        if key == "kinds":
            if not isinstance(v, list) or any(k not in KINDS for k in v):
                raise ValueError("Unknown kind")
            out[key] = sorted(set(v), key=KINDS.index)
            continue
        if key == "view" and v not in VIEWS:
            raise ValueError("Pick Books, Comics or Shows")
        if key == "status" and v not in STATUSES:
            raise ValueError("Unknown status")
        if key == "order" and v not in ORDERS:
            raise ValueError("Unknown order")
        if key in ("year_from", "year_to", "limit", "score_from"):
            try:
                v = int(v)
            except (TypeError, ValueError):
                raise ValueError(f"{key} must be a number") from None
            if v < 0 or (key == "score_from" and v > 100):
                raise ValueError(f"{key} must be a number")
        else:
            v = " ".join(str(v).split())[:200]
        out[key] = v
    return json.dumps(out, ensure_ascii=False, sort_keys=True) if out else ""


# Curotrack's built-in collections, one per kind (István 2026-12-26, "like AniList"): not stored rows, made from the kind.
# What can change is kept in app_meta: hidden ones, pinned ones (shown while empty), their order, and how each collection shows.
# How a collection shows (DL-5, Curo 7): its view (list, table or grid), its sort, grouped by status or not, and the table's columns,
# each kept for one collection, a kind ("book") or one of yours ("c:<uid>"), or for every collection ("*"). A collection without
# its own choice follows "*", and one without that its built-in default (plack.js).
LISTS_KEY = "plack_lists"
LAYOUTS = ("list", "table", "grid")
ORDERS = ("recent", "added", "title", "author", "year", "rating", "started", "finished", "manual")
GROUPS = ("status", "off")
COLUMNS = ("author", "kind", "year", "progress", "rating", "started", "finished", "status")
VIEW_FIELDS = {"views": LAYOUTS, "orders": ORDERS, "groups": GROUPS}
_COLLECTION = re.compile(r"c:[A-Za-z0-9_-]{1,64}")


def _is_category(key: Any) -> bool:
    return isinstance(key, str) and (key in KINDS or key == "*" or bool(_COLLECTION.fullmatch(key)))


def _columns(value: Any) -> list[str] | None:
    if not isinstance(value, list) or any(c not in COLUMNS for c in value):
        return None
    return [c for c in COLUMNS if c in value]


def list_prefs(conn: sqlite3.Connection) -> dict[str, Any]:
    try:
        kept = json.loads(db.get_app_meta(conn, LISTS_KEY) or "{}")
    except ValueError:
        kept = {}
    kinds = lambda v: [k for k in v if k in KINDS] if isinstance(v, list) else []
    order = kinds(kept.get("order"))
    out: dict[str, Any] = {"hidden": kinds(kept.get("hidden")), "pinned": kinds(kept.get("pinned")),
                           "order": order + [k for k in KINDS if k not in order]}
    for field, allowed in VIEW_FIELDS.items():
        got = kept.get(field) if isinstance(kept.get(field), dict) else {}
        out[field] = {k: v for k, v in got.items() if _is_category(k) and v in allowed}
    got = kept.get("columns") if isinstance(kept.get("columns"), dict) else {}
    out["columns"] = {k: _columns(v) for k, v in got.items() if _is_category(k) and _columns(v) is not None}
    return out


def save_list_prefs(conn: sqlite3.Connection, body: dict[str, Any]) -> dict[str, Any]:
    """Any of {"hidden", "pinned", "order"} as lists of kinds, and {"views", "orders", "groups", "columns"} as
    {collection: value}, where a collection is a kind, "c:<uid>" or "*" and null drops its own choice; the rest stays."""
    if not isinstance(body, dict):
        raise ValueError("The built-in collections take a set of named values")
    now = list_prefs(conn)
    for key in ("hidden", "pinned", "order"):
        if key in body:
            if not isinstance(body[key], list) or any(k not in KINDS for k in body[key]):
                raise ValueError("Unknown kind")
            now[key] = list(dict.fromkeys(body[key]))
    for field in (*VIEW_FIELDS, "columns"):
        if field not in body:
            continue
        if not isinstance(body[field], dict) or not all(_is_category(k) for k in body[field]):
            raise ValueError("Unknown collection")
        for k, v in body[field].items():
            if v is None:
                now[field].pop(k, None)
            elif field == "columns":
                if _columns(v) is None:
                    raise ValueError("Unknown column")
                now[field][k] = _columns(v)
            elif v not in VIEW_FIELDS[field]:
                raise ValueError({"views": "Pick list, table or grid", "orders": "Unknown sort", "groups": "Pick status or off"}[field])
            else:
                now[field][k] = v
    db.set_app_meta(conn, LISTS_KEY, json.dumps(now, sort_keys=True))
    return list_prefs(conn)


def forget_views(conn: sqlite3.Connection, uid: str) -> None:
    """A deleted collection takes how it showed with it."""
    key = "c:" + uid
    if any(key in v for k, v in list_prefs(conn).items() if isinstance(v, dict)):
        save_list_prefs(conn, {field: {key: None} for field in (*VIEW_FIELDS, "columns")})


def _year(item: dict[str, Any]) -> int:
    text = str(item.get("year") or "")[:4]
    return int(text) if text.isdigit() else 0


def _folded(items: list[dict[str, Any]]) -> dict[int, tuple[set[str], set[str]]]:
    """Each item's genres, and its tags with its genres, casefolded once for all the smart collections of one listing."""
    fold = str.casefold
    out = {}
    for i in items:
        genres = {fold(g) for g in i.get("genres") or []}
        out[id(i)] = (genres, genres | {fold(t) for t in i.get("tags") or []})
    return out


def matching(items: list[dict[str, Any]], rules: dict[str, Any], folded: dict[int, tuple[set[str], set[str]]] | None = None) -> list[str]:
    """The uids a smart collection's rules pick from the library items (plack_web.library), in its order."""
    fold = str.casefold
    if folded is None and (rules.get("genre") or rules.get("tag")):
        folded = _folded(items)
    found = []
    for i in items:
        if rules.get("view") and not VIEWS[rules["view"]](i.get("type") or ""):
            continue
        if rules.get("kinds") and kind_of(i.get("type") or "") not in rules["kinds"]:
            continue
        if rules.get("genre") and fold(rules["genre"]) not in folded[id(i)][0]:
            continue
        if rules.get("tag") and fold(rules["tag"]) not in folded[id(i)][1]:
            continue
        if rules.get("score_from") and (i.get("score") is None or i["score"] < rules["score_from"]):
            continue
        status = i.get("status") or "none"
        if rules.get("status") and status != rules["status"]:
            continue
        if rules.get("author") and not any(fold(rules["author"]) in fold(a) for a in i.get("authors") or []):
            continue
        year = _year(i)
        if (rules.get("year_from") and year < rules["year_from"]) or (rules.get("year_to") and (not year or year > rules["year_to"])):
            continue
        found.append(i)
    order = rules.get("order") or "added"
    keys = {"added": lambda i: i.get("added_at") or "", "title": lambda i: fold(i.get("title") or ""), "year": _year,
            "rating": lambda i: i.get("score") or 0, "recent": lambda i: i.get("read_at") or i.get("updated_at") or ""}
    found.sort(key=keys[order], reverse=order in ("added", "rating", "recent"))
    limit = rules.get("limit") or MOST
    return [i["uid"] for i in found[:limit]]


def listing(conn: sqlite3.Connection, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every collection with its entries' uids, worked out now for smart ones; uids no longer in the library left out."""
    known = {i["uid"] for i in items}
    folded = None
    out = []
    for c in db.plack_collections(conn):
        rules = json.loads(c["rules_json"]) if c["rules_json"] else None
        if rules and folded is None:
            folded = _folded(items)
        entries = matching(items, rules, folded) if rules else [u for u in c["entries"] if u in known]
        out.append({"uid": c["uid"], "name": c["name"], "description": c["description"], "icon": c.get("icon") or "", "part": "" if c.get("part") in GONE_PARTS else c.get("part") or "", "rules": rules, "entries": entries,
                    "created_at": c.get("created_at") or "",  # the sidebar shows the five newest
                    "picture": f"/api/v1/media/collections/{c['uid']}/picture?v={c['picture_at']}" if c["has_picture"] else ""})
    return out


def _live(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    c = db.plack_collection(conn, uid)
    if c is None:
        raise KeyError(uid)
    return c


def save(conn: sqlite3.Connection, body: dict[str, Any], uid: str = "") -> dict[str, Any]:
    """Makes a collection (no uid) or changes the fields given: name, description, rules ({} or null: hand-picked again),
    entries (a hand-picked one's whole list, in order). `part`, only when it is made: the player it belongs to, else Curotrack."""
    unknown = [k for k in body if k not in ("name", "description", "icon", "rules", "entries", "part")]
    if unknown:
        raise ValueError(f"A collection has no {', '.join(unknown)}")
    if "part" in body and uid:
        raise ValueError("A collection stays where it was made")
    smart_now = bool(_live(conn, uid)["rules_json"]) if uid else False
    fields: dict[str, Any] = {}
    if "name" in body or not uid:
        name = " ".join(str(body.get("name") or "").split())[:200]
        if not name:
            raise ValueError("A collection needs a name")
        fields["name"] = name
    if body.get("part"):
        if body["part"] not in PARTS:
            raise ValueError("Unknown player")
        fields["part"] = body["part"]
    if "description" in body:
        fields["description"] = str(body["description"] or "").strip()[:2000]
    if "icon" in body:
        icon = str(body["icon"] or "").strip()
        if icon and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", icon[:60]):
            raise ValueError("Pick an icon from the list")
        fields["icon"] = icon[:60]
    if "rules" in body:
        fields["rules_json"] = _rules(body["rules"])
    entries = None
    if "entries" in body:  # checked before anything is written, so a refused list leaves no half-made collection
        if (fields["rules_json"] if "rules" in body else smart_now):
            raise ValueError("A collection that fills itself takes no entries by hand")
        entries = _entries(conn, body["entries"])
    uid = uid or str(uuid.uuid4())
    db.save_plack_collection(conn, uid, fields)
    if entries is not None:
        db.set_plack_collection_entries(conn, uid, entries)
    return {"uid": uid}


def _entries(conn: sqlite3.Connection, uids: Any) -> list[str]:
    out = list(dict.fromkeys(str(u) for u in uids or []))[:MOST]
    for u in out:
        if db.get_citation_raw(conn, u) is None:
            raise KeyError(u)
    return out


def add(conn: sqlite3.Connection, uid: str, entries: list[str]) -> dict[str, Any]:
    """Puts entries at the end of a hand-picked collection; ones already there stay where they are."""
    c = _live(conn, uid)
    if c["rules_json"]:
        raise ValueError("A collection that fills itself takes no entries by hand")
    new = [e for e in _entries(conn, entries) if e not in c["entries"]]
    db.set_plack_collection_entries(conn, uid, (c["entries"] + new)[:MOST])
    return {"uid": uid, "added": len(new)}


def remove(conn: sqlite3.Connection, uid: str, entries: list[str]) -> dict[str, Any]:
    c = _live(conn, uid)
    gone = set(entries or [])
    db.set_plack_collection_entries(conn, uid, [e for e in c["entries"] if e not in gone])
    return {"uid": uid}


def delete(conn: sqlite3.Connection, uid: str) -> dict[str, Any]:
    """The collection goes; its entries stay in the library."""
    _live(conn, uid)
    db.delete_plack_collection(conn, uid)
    forget_views(conn, uid)
    return {"uid": uid}


def set_picture(conn: sqlite3.Connection, uid: str, data: bytes | None) -> dict[str, Any]:
    """A picture of the user's (square, from the crop editor), or none: then the page shows its first covers."""
    from ... import uploads

    _live(conn, uid)
    if data and len(data) > 10 * 1024 * 1024:
        raise ValueError(uploads.too_large())
    if data and picture_type(data) is None:
        raise ValueError("The cover must be a PNG, JPEG, WebP or GIF picture")
    db.set_plack_collection_picture(conn, uid, data or None)
    return {"uid": uid}


def picture(conn: sqlite3.Connection, uid: str) -> bytes:
    data = db.plack_collection_picture(conn, uid)
    if not data:
        raise KeyError(uid)
    return data


def picture_type(data: bytes) -> str | None:
    """The picture's type by its first bytes; None for anything else (it is never served as a picture then)."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return None
