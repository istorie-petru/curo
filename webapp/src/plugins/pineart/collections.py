"""Collections (István 2026-12-26, reworked 2026-12-30): the feed, the boards and the keyword graph seen through one collection.

A keyword belongs to collections through its group (art_categories, shown as "Group" on the page) and on its own: a group's
collections are every one of its keywords', and a keyword can add more (art_category_collections, art_keyword_collections). A
keyword in no group and no collection still shows under Everything.

Five collections are always there and cannot be deleted, only renamed: Art, Photos, Inspiration, Wallpaper and NSFW. Photos also
holds every photo with camera details that was not saved from the web; NSFW holds the sensitive pictures, which show nowhere
else (the keywords in it, directly or through their group, are the sensitive ones: art.SENSITIVE). The user adds the rest.
No group and no keyword is made for a new installation (István 2026-12-30: the user builds them).
"""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from ... import modules

BUILT_IN = (("art", "Art"), ("pictures", "Photos"), ("inspiration", "Inspiration"), ("wallpaper", "Wallpaper"), ("nsfw", "NSFW"))
PHOTOS = "pictures"  # holds the photos with camera details as well
NSFW = "nsfw"
MOST = 20  # more would not fit the sidebar


def _schema(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS art_collections (uid TEXT PRIMARY KEY, name TEXT NOT NULL, tag TEXT NOT NULL COLLATE NOCASE,
                    position INTEGER NOT NULL DEFAULT 0)""")
    if conn.execute("SELECT COUNT(*) FROM art_collections").fetchone()[0] == 0:
        conn.executemany("INSERT INTO art_collections (uid, name, tag, position) VALUES (?, ?, ?, ?)",
                         [("art", "Art", "Art", 0), ("pictures", "Pictures", "Pictures", 1), ("inspiration", "Inspiration", "Inspiration", 2)])


modules.migration("art", "005_collections", _schema)


def schema_groups(conn: sqlite3.Connection) -> None:
    """007 (declared in art.py, after the tables it reads): collections stop showing one tag; groups and keywords join them.
    A category's one collection, a keyword marked sensitive (now in NSFW) and a picture with a collection's old tag (that tag
    now in the collection) carry over; the old collection tags on no picture, and the graph rules, go."""
    conn.execute("CREATE TABLE IF NOT EXISTS art_category_collections (category TEXT NOT NULL COLLATE NOCASE, collection TEXT NOT NULL, "
                 "PRIMARY KEY (category, collection))")
    conn.execute("CREATE TABLE IF NOT EXISTS art_keyword_collections (keyword TEXT NOT NULL COLLATE NOCASE, collection TEXT NOT NULL, "
                 "PRIMARY KEY (keyword, collection))")
    conn.execute("INSERT OR IGNORE INTO art_category_collections (category, collection) SELECT name, collection FROM art_categories WHERE collection != ''")
    conn.execute("ALTER TABLE art_categories DROP COLUMN collection")
    conn.execute("INSERT OR IGNORE INTO art_keyword_collections (keyword, collection) SELECT name, 'nsfw' FROM art_tags WHERE sensitive = 1")
    conn.execute("ALTER TABLE art_tags DROP COLUMN sensitive")
    for r in conn.execute("SELECT uid, tag FROM art_collections").fetchall():
        if conn.execute("SELECT 1 FROM art_item_tags WHERE tag = ?", (r["tag"],)).fetchone():
            conn.execute("INSERT OR IGNORE INTO art_keyword_collections (keyword, collection) VALUES ((SELECT name FROM art_tags WHERE name = ?), ?)",
                         (r["tag"], r["uid"]))
        elif not conn.execute("SELECT 1 FROM art_board_tags WHERE tag = ?", (r["tag"],)).fetchone():
            conn.execute("DELETE FROM art_tags WHERE name = ? AND category = '' AND color = '' AND link_url = '' AND icon = ''", (r["tag"],))
    conn.execute("ALTER TABLE art_collections DROP COLUMN tag")
    conn.execute("UPDATE art_collections SET name = 'Photos' WHERE uid = 'pictures' AND name = 'Pictures'")
    for n, (uid, name) in enumerate(BUILT_IN):
        conn.execute("INSERT OR IGNORE INTO art_collections (uid, name, position) VALUES (?, ?, ?)", (uid, name, 100 + n))
    order = [r[0] for r in conn.execute("SELECT uid FROM art_collections ORDER BY position, name")]
    conn.executemany("UPDATE art_collections SET position = ? WHERE uid = ?", [(n, u) for n, u in enumerate(order)])
    conn.execute("DROP TABLE IF EXISTS art_rules")


def listed(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Each collection with the groups and the keywords of its own that put pictures in it."""
    groups: dict[str, list[str]] = {}
    for r in conn.execute("SELECT c.collection, g.name FROM art_category_collections c JOIN art_categories g ON g.name = c.category "
                          "ORDER BY g.position, g.name COLLATE NOCASE"):
        groups.setdefault(r[0], []).append(r[1])
    keywords: dict[str, list[str]] = {}
    for r in conn.execute("SELECT c.collection, t.name FROM art_keyword_collections c JOIN art_tags t ON t.name = c.keyword ORDER BY t.name COLLATE NOCASE"):
        keywords.setdefault(r[0], []).append(r[1])
    fixed = {uid for uid, _ in BUILT_IN}
    return [{"uid": r["uid"], "name": r["name"], "built_in": r["uid"] in fixed, "groups": groups.get(r["uid"], []), "keywords": keywords.get(r["uid"], [])}
            for r in conn.execute("SELECT uid, name FROM art_collections ORDER BY position, name COLLATE NOCASE")]


def known(conn: sqlite3.Connection, keys: list[str]) -> list[str]:
    """The collection uids asked for, each once; one that is not here is refused."""
    have = {r[0] for r in conn.execute("SELECT uid FROM art_collections")}
    out = list(dict.fromkeys(str(k).strip() for k in keys if str(k).strip()))
    if any(k not in have for k in out):
        raise ValueError("That collection is no longer here")
    return out


def _clean(value: Any) -> str:
    text = " ".join(str(value or "").split())[:100]
    if not text:
        raise ValueError("A collection needs a name")
    return text


def save(conn: sqlite3.Connection, uid: str, fields: dict[str, Any]) -> str:
    """Adds a collection (no uid) or changes one: its name, its place in the list, and with `groups` or `keywords` every group or
    keyword (of its own) that puts pictures in it."""
    if uid:
        if conn.execute("SELECT 1 FROM art_collections WHERE uid = ?", (uid,)).fetchone() is None:
            raise KeyError(uid)
        if fields.get("name") is not None:
            conn.execute("UPDATE art_collections SET name = ? WHERE uid = ?", (_clean(fields["name"]), uid))
    else:
        if conn.execute("SELECT COUNT(*) FROM art_collections").fetchone()[0] >= MOST:
            raise ValueError(f"Pineart keeps at most {MOST} collections")
        name, uid = _clean(fields.get("name")), str(uuid.uuid4())
        conn.execute("INSERT INTO art_collections (uid, name, position) VALUES (?, ?, (SELECT COALESCE(MAX(position), -1) + 1 FROM art_collections))", (uid, name))
    for key, table, column, source in (("groups", "art_category_collections", "category", "art_categories"),
                                       ("keywords", "art_keyword_collections", "keyword", "art_tags")):
        if fields.get(key) is None:
            continue
        names = []
        for given in dict.fromkeys(" ".join(str(n).split()) for n in fields[key] if str(n).strip()):
            row = conn.execute(f"SELECT name FROM {source} WHERE name = ?", (given,)).fetchone()  # noqa: S608 (the names are this function's own)
            if row is None:
                raise ValueError(f"There is no {'group' if key == 'groups' else 'keyword'} {given}")
            names.append(row["name"])
        conn.execute(f"DELETE FROM {table} WHERE collection = ?", (uid,))  # noqa: S608
        conn.executemany(f"INSERT OR IGNORE INTO {table} ({column}, collection) VALUES (?, ?)", [(n, uid) for n in names])  # noqa: S608
    if fields.get("position") is not None:
        order = [r["uid"] for r in conn.execute("SELECT uid FROM art_collections WHERE uid != ? ORDER BY position", (uid,))]
        order.insert(max(0, min(int(fields["position"]), len(order))), uid)
        conn.executemany("UPDATE art_collections SET position = ? WHERE uid = ?", [(n, u) for n, u in enumerate(order)])
    conn.commit()
    return uid


def set_for(conn: sqlite3.Connection, kind: str, name: str, keys: list[str]) -> None:
    """Every collection of one group (`kind` category) or one keyword; no commit, the caller's change commits."""
    table, column = ("art_category_collections", "category") if kind == "category" else ("art_keyword_collections", "keyword")
    keys = known(conn, keys)
    conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (name,))  # noqa: S608
    conn.executemany(f"INSERT OR IGNORE INTO {table} ({column}, collection) VALUES (?, ?)", [(name, k) for k in keys])  # noqa: S608


def of(conn: sqlite3.Connection, kind: str) -> dict[str, list[str]]:
    """The collections of each group (`kind` category) or keyword, by its name in lower case."""
    table, column = ("art_category_collections", "category") if kind == "category" else ("art_keyword_collections", "keyword")
    out: dict[str, list[str]] = {}
    for r in conn.execute(f"SELECT {column}, collection FROM {table} ORDER BY collection"):  # noqa: S608
        out.setdefault(r[0].casefold(), []).append(r[1])
    return out


def delete(conn: sqlite3.Connection, uid: str) -> None:
    """Forgets a collection of the user's own; its pictures, groups and keywords stay."""
    if uid in {u for u, _ in BUILT_IN} and conn.execute("SELECT 1 FROM art_collections WHERE uid = ?", (uid,)).fetchone():
        raise ValueError("This collection comes with Pineart; it can be renamed, not deleted")
    if conn.execute("DELETE FROM art_collections WHERE uid = ?", (uid,)).rowcount == 0:
        raise KeyError(uid)
    conn.execute("DELETE FROM art_category_collections WHERE collection = ?", (uid,))
    conn.execute("DELETE FROM art_keyword_collections WHERE collection = ?", (uid,))
    conn.commit()
