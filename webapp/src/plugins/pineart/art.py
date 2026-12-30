"""Art, part of the Library: a picture collection with tags and boards, moved in from Pineart
(docs/canon.md 9. Pineart).

The pictures live in `libraries/Art` next to the database, named by their content hash, so a picture sent twice is kept
once. Smaller copies are made on first use. Tags and boards are the module's own, apart from Curodav's tags.
"""

from __future__ import annotations

import hashlib
import io
import sqlite3
import uuid
from datetime import date, datetime, timezone
import os
from pathlib import Path
from typing import Any

from . import collections as art_collections, photos, places
from ... import images, modules, user_profile

MODULE_KEY = "pineart"  # its own module since István 2026-12-24 (it was part of the Library)
MAX_BYTES = 60 * 1024 * 1024
SIZES = (480, 1600)
FORMATS = {"JPEG": ("jpg", "image/jpeg"), "PNG": ("png", "image/png"), "WEBP": ("webp", "image/webp"), "GIF": ("gif", "image/gif"), "AVIF": ("avif", "image/avif")}


def _schema(conn) -> None:
    for sql in (
        """CREATE TABLE IF NOT EXISTS art_items (uid TEXT PRIMARY KEY, hash TEXT NOT NULL UNIQUE, file TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
           description TEXT NOT NULL DEFAULT '', source_url TEXT NOT NULL DEFAULT '', width INTEGER NOT NULL DEFAULT 0, height INTEGER NOT NULL DEFAULT 0,
           filesize INTEGER NOT NULL DEFAULT 0, mime TEXT NOT NULL DEFAULT '', color TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL,
           updated_at TEXT NOT NULL, deleted_at TEXT NOT NULL DEFAULT '', version_of TEXT NOT NULL DEFAULT '', canonical TEXT NOT NULL DEFAULT '',
           parent TEXT NOT NULL DEFAULT '', variant_label TEXT NOT NULL DEFAULT '', crop_target TEXT NOT NULL DEFAULT '')""",
        """CREATE TABLE IF NOT EXISTS art_tags (name TEXT PRIMARY KEY COLLATE NOCASE, color TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '',
           sensitive INTEGER NOT NULL DEFAULT 0, link_url TEXT NOT NULL DEFAULT '', icon TEXT NOT NULL DEFAULT '')""",
        "CREATE TABLE IF NOT EXISTS art_item_tags (item TEXT NOT NULL, tag TEXT NOT NULL COLLATE NOCASE, PRIMARY KEY (item, tag))",
        """CREATE TABLE IF NOT EXISTS art_boards (uid TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', dynamic INTEGER NOT NULL DEFAULT 0,
           match_mode TEXT NOT NULL DEFAULT 'any', cover TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '')""",
        "CREATE TABLE IF NOT EXISTS art_board_items (board TEXT NOT NULL, item TEXT NOT NULL, position INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (board, item))",
        """CREATE TABLE IF NOT EXISTS art_board_tags (board TEXT NOT NULL, tag TEXT NOT NULL COLLATE NOCASE, kind TEXT NOT NULL DEFAULT 'query',
           active INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (board, tag, kind))""",
        # What the web page for Art will need later (tag categories, graph rules, links, settings), kept as it was.
        "CREATE TABLE IF NOT EXISTS art_kept (kind TEXT NOT NULL, key TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (kind, key))",
    ):
        conn.execute(sql)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_art_item_tags_tag ON art_item_tags(tag)")


modules.migration("art", "001_art", _schema)


def _schema_pineart(conn) -> None:
    """What Pineart has beyond pictures and boards: keyword categories, graph rules, links, the profile, and what the last
    import saw, so a later one can tell a change made in Pineart from one made here."""
    for sql in (
        """CREATE TABLE IF NOT EXISTS art_categories (name TEXT PRIMARY KEY COLLATE NOCASE, color TEXT NOT NULL DEFAULT '', icon TEXT NOT NULL DEFAULT '',
           links_enabled INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS art_rules (uid TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', from_category TEXT NOT NULL, to_category TEXT NOT NULL,
           via_category TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS art_links (uid TEXT PRIMARY KEY, title TEXT NOT NULL, url TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
           group_name TEXT NOT NULL DEFAULT '', icon TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL DEFAULT 0, cover TEXT NOT NULL DEFAULT '')""",
        "CREATE TABLE IF NOT EXISTS art_profile (key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS art_seen (kind TEXT NOT NULL, key TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (kind, key))",
    ):
        conn.execute(sql)


modules.migration("art", "002_pineart", _schema_pineart)


def _fix_orientation(conn) -> None:
    """Width and height of pictures kept before 5.4: those of rotated phone photos were stored swapped."""
    from PIL import Image, ImageOps

    rows = conn.execute("SELECT uid, file, width, height FROM art_items").fetchall()
    root = folder().resolve() if rows else None
    for r in rows:
        path = (root / r["file"]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            continue
        try:
            with Image.open(path) as img:
                width, height = ImageOps.exif_transpose(img).size
        except Exception:
            continue
        if (width, height) != (r["width"], r["height"]):
            conn.execute("UPDATE art_items SET width = ?, height = ? WHERE uid = ?", (width, height, r["uid"]))


modules.migration("art", "003_orientation", _fix_orientation)
def _schema_photos(conn) -> None:
    """Photos (2026-12-26): when, with what and where a picture was taken, its look for near-copies, and the JPEG shown for a
    file a browser cannot show (HEIC, RAW). `look` NULL means not read yet; pictures kept before are read by care.py."""
    have = {r[1] for r in conn.execute("PRAGMA table_info(art_items)")}
    for column, kind in (("taken_at", "TEXT NOT NULL DEFAULT ''"), ("camera", "TEXT NOT NULL DEFAULT ''"), ("lat", "REAL"), ("lon", "REAL"),
                         ("place", "TEXT NOT NULL DEFAULT ''"), ("look", "TEXT"), ("preview", "TEXT NOT NULL DEFAULT ''")):
        if column not in have:
            conn.execute(f"ALTER TABLE art_items ADD COLUMN {column} {kind}")  # noqa: S608 (the names are this function's own)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_art_items_look ON art_items(look)")


modules.migration("art", "004_photos", _schema_photos)


def _schema_category_collection(conn) -> None:
    """A tag category sorts its pictures into a collection (István 2026-12-27): the uid of one in art_collections, '' for none, so
    every category kept before sorts nothing until one is picked."""
    if "collection" not in {r[1] for r in conn.execute("PRAGMA table_info(art_categories)")}:
        conn.execute("ALTER TABLE art_categories ADD COLUMN collection TEXT NOT NULL DEFAULT ''")


modules.migration("art", "006_category_collection", _schema_category_collection)
modules.migration("art", "007_groups_collections", art_collections.schema_groups)

# The sensitive keywords: those in the NSFW collection, on their own or through their group (collections.py).
SENSITIVE = ("SELECT keyword FROM art_keyword_collections WHERE collection = 'nsfw' UNION "
             "SELECT t.name FROM art_tags t JOIN art_category_collections c ON c.category = t.category WHERE c.collection = 'nsfw'")
NEAR = 6  # bits of 64 that may differ for two pictures to count as near-copies (Captures used the same)


def folder() -> Path:
    """`libraries/Art` next to the database, made on first use."""
    from ... import config

    path = Path(os.environ.get("CC_DB_PATH") or config.default_db_path()).parent / "libraries" / "Art"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


UNREADABLE = "Only JPEG, PNG, WebP, GIF, AVIF, HEIC and camera RAW pictures can be kept"


def inspect(data: bytes, name: str = "") -> dict[str, Any]:
    """What Pineart keeps about a picture: extension, media type, size, dominant colour, look, the photo details, and `preview`,
    the JPEG to show when browsers cannot show the file itself (HEIC, RAW). ValueError when it is not a picture Pineart reads.
    `name` is the file's name, which is how a RAW file is told apart (each camera's format is a TIFF or its own container)."""
    from PIL import Image, ImageOps

    raw = photos.raw_kind(name)
    shown = photos.raw_preview(data) if raw else data
    if raw and not shown:
        raise ValueError("That RAW file has no picture inside Art can show")
    try:
        with Image.open(io.BytesIO(shown)) as img:
            fmt = img.format or ""
            if raw:
                ext, mime = raw, photos.RAW[raw]
            elif fmt in photos.HEIC:
                ext, mime = photos.HEIC[fmt]
            else:
                ext, mime = FORMATS[fmt]
            upright = ImageOps.exif_transpose(img)  # a phone photo lying on its side is stored as standing
            width, height = upright.size
            facts = photos.details(img)
            small = upright.convert("RGB")
            small.thumbnail((256, 256))
            colour = max(small.copy().quantize(5).convert("RGB").getcolors(4096), key=lambda c: c[0])[1]
            look = photos.look(small)
            preview = b""
            if raw or fmt in photos.HEIC:
                if raw:
                    preview = shown  # the camera's own JPEG, as it is
                else:
                    out = io.BytesIO()
                    upright.convert("RGB").save(out, format="JPEG", quality=90)
                    preview = out.getvalue()
    except KeyError:
        raise ValueError(UNREADABLE) from None
    except ValueError:
        raise
    except Exception:
        raise ValueError("That file is not a picture Curodesk can read") from None
    if raw:  # the RAW's own EXIF (TIFF-based formats) beats the preview's, where Pillow reads it
        try:
            with Image.open(io.BytesIO(data)) as own:
                facts = {k: v or facts[k] for k, v in photos.details(own).items()}
        except Exception:  # noqa: BLE001
            pass
    return {"ext": ext, "mime": mime, "width": width, "height": height, "color": "#%02x%02x%02x" % colour, "look": look,
            "preview": preview, **facts, "place": places.nearest(facts["lat"], facts["lon"])}


def add(conn: sqlite3.Connection, data: bytes, *, title: str = "", description: str = "", source_url: str = "", tags: list[str] | None = None,
        board: str = "", name: str = "") -> tuple[str, bool]:
    """Keeps a picture; returns (uid, whether it is new). One already kept gains the tags and board, and comes out of the bin.
    A new photo with camera details, not saved from a web page, gets the Pictures collection's tag; it comes off like any tag."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError("The picture is empty or too large")
    if board and conn.execute("SELECT 1 FROM art_boards WHERE uid = ? AND dynamic = 0", (board,)).fetchone() is None:
        raise ValueError("Pictures can only be put on a board that is filled by hand")
    digest = hashlib.sha256(data).hexdigest()
    row = conn.execute("SELECT uid, deleted_at FROM art_items WHERE hash = ?", (digest,)).fetchone()
    if row:
        uid, new = row["uid"], False
        if row["deleted_at"]:
            conn.execute("UPDATE art_items SET deleted_at = '', updated_at = ? WHERE uid = ?", (_now(), uid))
    else:
        found = inspect(data, name)
        stored = f"{digest[:2]}/{digest}.{found['ext']}"
        _write(folder() / stored, data)
        preview = ""
        if found["preview"]:
            preview = f"{digest[:2]}/{digest}.shown.jpg"
            _write(folder() / preview, found["preview"])
        uid, new = str(uuid.uuid4()), True
        conn.execute("INSERT INTO art_items (uid, hash, file, title, description, source_url, width, height, filesize, mime, color, added_at, updated_at, "
                     "taken_at, camera, lat, lon, place, look, preview) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (uid, digest, stored, title.strip()[:300], description.strip()[:5000], source_url.strip()[:2000], found["width"], found["height"],
                      len(data), found["mime"], found["color"], _now(), _now(), found["taken_at"], found["camera"], found["lat"], found["lon"],
                      found["place"], found["look"], preview))
    for tag in dict.fromkeys(t.strip()[:100] for t in tags or [] if t.strip()):
        conn.execute("INSERT OR IGNORE INTO art_tags (name) VALUES (?)", (tag,))
        conn.execute("INSERT OR IGNORE INTO art_item_tags (item, tag) VALUES (?, (SELECT name FROM art_tags WHERE name = ?))", (uid, tag))
    if board:
        position = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM art_board_items WHERE board = ?", (board,)).fetchone()[0]
        conn.execute("INSERT OR IGNORE INTO art_board_items (board, item, position) VALUES (?, ?, ?)", (board, uid, position))
    conn.commit()
    return uid, new


def _write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    part.write_bytes(data)
    part.replace(target)


def similar(conn: sqlite3.Connection, uid: str) -> list[str]:
    """Pictures still kept that look like this one (a burst, the same shot twice, a copy saved again): the closest first."""
    row = conn.execute("SELECT look FROM art_items WHERE uid = ?", (uid,)).fetchone()
    if not row or not row["look"]:
        return []
    found = []
    for r in conn.execute("SELECT uid, look FROM art_items WHERE uid != ? AND deleted_at = '' AND version_of = '' AND crop_target = '' "
                          "AND look IS NOT NULL AND look != ''", (uid,)):
        bits = photos.near(row["look"], r["look"])
        if bits <= NEAR:
            found.append((bits, r["uid"]))
    return [u for _, u in sorted(found)]


def read_details(conn: sqlite3.Connection, limit: int = 200) -> int:
    """Reads the look and photo details of pictures kept before photos came (or imported from Curodav), a few at a time; answers
    how many are still waiting. A file that cannot be read gets an empty look, so it is not tried again."""
    rows = conn.execute("SELECT uid, file FROM art_items WHERE look IS NULL LIMIT ?", (limit,)).fetchall()
    for r in rows:
        path = (folder() / r["file"]).resolve()
        found: dict[str, Any] = {}
        if path.is_relative_to(folder().resolve()) and path.is_file():
            try:
                found = inspect(path.read_bytes(), path.name)
            except ValueError:
                found = {}
        conn.execute("UPDATE art_items SET look = ?, taken_at = CASE WHEN taken_at = '' THEN ? ELSE taken_at END, "
                     "camera = CASE WHEN camera = '' THEN ? ELSE camera END, lat = COALESCE(lat, ?), lon = COALESCE(lon, ?), "
                     "place = CASE WHEN place = '' THEN ? ELSE place END WHERE uid = ?",
                     (found.get("look", ""), found.get("taken_at", ""), found.get("camera", ""), found.get("lat"), found.get("lon"),
                      found.get("place", ""), r["uid"]))
    conn.commit()
    return conn.execute("SELECT COUNT(*) FROM art_items WHERE look IS NULL").fetchone()[0]


def _item(conn: sqlite3.Connection, uid: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM art_items WHERE uid = ? AND deleted_at = ''", (uid,)).fetchone()
    if row is None:
        raise KeyError(uid)
    return row


def file_of(conn: sqlite3.Connection, uid: str) -> tuple[Path, str]:
    """The picture's own file; a picture with a chosen version shows that version. A binned one still has its file, which
    the bin shows."""
    row = conn.execute("SELECT * FROM art_items WHERE uid = ?", (uid,)).fetchone()
    if row is None:
        raise KeyError(uid)
    if row["canonical"]:
        chosen = conn.execute("SELECT * FROM art_items WHERE uid = ? AND deleted_at = '' AND version_of = ?", (row["canonical"], uid)).fetchone()
        row = chosen or row
    if row["preview"]:  # HEIC or RAW: the JPEG made from it; Download (own_file) gives the original
        shown = (folder() / row["preview"]).resolve()
        if shown.is_relative_to(folder().resolve()) and shown.is_file():
            return shown, "image/jpeg"
    path = (folder() / row["file"]).resolve()
    if not path.is_relative_to(folder().resolve()) or not path.is_file():
        raise KeyError(uid)
    return path, row["mime"]


def own_file(conn: sqlite3.Connection, uid: str) -> tuple[Path, str]:
    """A picture's own file, whichever version of it is shown."""
    row = conn.execute("SELECT file, mime FROM art_items WHERE uid = ?", (uid,)).fetchone()
    path = (folder() / row["file"]).resolve() if row else None
    if path is None or not path.is_relative_to(folder().resolve()) or not path.is_file():
        raise KeyError(uid)
    return path, row["mime"]


def thumbnail(conn: sqlite3.Connection, uid: str, size: int) -> Path:
    """A WebP no wider than one of `SIZES`, made once (at most two at a time, images.scaled_copy); the first one asked for
    after a start makes the wall's copies of every picture in the background (warm_thumbnails)."""
    path = file_of(conn, uid)[0]
    size = SIZES[0] if size <= SIZES[0] else SIZES[-1]
    warm_thumbnails(conn)
    return images.scaled_copy(path, size, folder() / ".thumbs" / f"{path.stem}_{size}.webp", "webp", 84, tall=4) or path


def warm_thumbnails(conn: sqlite3.Connection) -> None:
    """The wall's copy (the smaller of SIZES) of every picture, made ahead once a start of the app, lowest priority
    (István 2026-12-30: pictures loaded slowly on a first look)."""
    if images.warmed("art-thumbnails"):
        return
    try:
        rows = [(r[0] or r[1]) for r in conn.execute("SELECT preview, file FROM art_items WHERE deleted_at = '' ORDER BY added_at DESC")]
    except sqlite3.Error:
        return
    root = folder()

    def work():
        for name in rows:
            path = root / name
            yield lambda path=path: path.is_file() and images.scaled_copy(path, SIZES[0], root / ".thumbs" / f"{path.stem}_{SIZES[0]}.webp", "webp", 84, tall=4)

    images.warm("art-thumbnails", work)


def sensitive_tag_names(conn: sqlite3.Connection) -> list[str]:
    """Every sensitive keyword (in the NSFW collection); none on a server without the picture library."""
    try:
        return [r[0] for r in conn.execute(SENSITIVE)]
    except sqlite3.OperationalError:
        return []


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    """How many pictures and tags Pineart holds, how many tags are on no picture, and what is in its bin."""
    def count(sql: str) -> int:
        return conn.execute(sql).fetchone()[0]

    return {"pictures": count("SELECT COUNT(*) FROM art_items WHERE deleted_at = '' AND version_of = '' AND crop_target = ''"),
            "tags": count("SELECT COUNT(*) FROM art_tags"),
            "unused": count("SELECT COUNT(*) FROM art_tags t WHERE NOT EXISTS (SELECT 1 FROM art_item_tags it WHERE it.tag = t.name)"),
            "binned": count("SELECT COUNT(*) FROM art_items WHERE deleted_at != '' AND version_of = '' AND crop_target = ''")}


def link_cover_path(conn: sqlite3.Connection, link_uid: str, size: int = 0) -> Path:
    """The file of a saved link's cover (a picture of the collection); KeyError when the link has none."""
    from ..curocast import feeds

    cover = feeds.link_cover(conn, link_uid)  # Curocast's link, asked of Curocast (MG-3)
    if not cover:
        raise KeyError(link_uid)
    return thumbnail(conn, cover, size) if size else file_of(conn, cover)[0]


def items(conn: sqlite3.Connection, sensitive: bool = False) -> list[dict[str, Any]]:
    """Every picture that is shown on its own (versions of another are not), newest first, with its tags."""
    tags: dict[str, list[str]] = {}
    for r in conn.execute("SELECT item, tag FROM art_item_tags ORDER BY tag"):
        tags.setdefault(r["item"], []).append(r["tag"])
    hidden = set() if sensitive else {r[0].casefold() for r in conn.execute(SENSITIVE)}
    files = {r["uid"]: r for r in conn.execute("SELECT uid, width, height, hash, filesize, mime, variant_label, version_of, deleted_at FROM art_items ORDER BY added_at, uid")}
    versions: dict[str, list[str]] = {}
    for uid, r in files.items():
        if r["version_of"] and not r["deleted_at"]:
            versions.setdefault(r["version_of"], []).append(uid)

    def version(uid: str) -> dict[str, Any]:
        r = files[uid]
        return {"uid": uid, "width": r["width"], "height": r["height"], "filesize": r["filesize"], "label": r["variant_label"], "version": r["hash"][:12]}

    out = []
    for r in conn.execute("SELECT * FROM art_items WHERE deleted_at = '' AND version_of = '' AND crop_target = '' ORDER BY added_at DESC, uid"):
        mine = tags.get(r["uid"], [])
        if any(t.casefold() in hidden for t in mine):
            continue
        shown = files[r["canonical"] if r["canonical"] in versions.get(r["uid"], []) else r["uid"]]
        out.append({"uid": r["uid"], "title": r["title"], "description": r["description"], "source_url": r["source_url"], "width": shown["width"],
                    "height": shown["height"], "color": r["color"], "added_at": r["added_at"], "version": shown["hash"][:12], "tags": mine,
                    "filesize": shown["filesize"], "shown": shown["uid"], "taken_at": r["taken_at"], "camera": r["camera"], "place": r["place"],
                    "versions": [version(u) for u in [r["uid"], *versions[r["uid"]]]] if r["uid"] in versions else []})
    return out


def boards(conn: sqlite3.Connection, shown: list[dict[str, Any]], today: date | None = None) -> list[dict[str, Any]]:
    """The user's boards, then boards made for them: pictures added on this day in earlier years, and one per busy tag."""
    today = today or date.today()
    order = [i["uid"] for i in shown]
    visible = set(order)
    crops = {r["uid"] for r in conn.execute("SELECT uid FROM art_items WHERE crop_target = 'board_cover' AND deleted_at = ''")}
    out = []
    for b in conn.execute("SELECT * FROM art_boards ORDER BY position, name COLLATE NOCASE"):
        if b["dynamic"]:
            wanted = {r["tag"].casefold() for r in conn.execute("SELECT tag FROM art_board_tags WHERE board = ? AND kind = 'query'", (b["uid"],))}
            every = b["match_mode"] == "all"
            picked = [i["uid"] for i in shown if wanted and (wanted <= {t.casefold() for t in i["tags"]} if every else wanted & {t.casefold() for t in i["tags"]})]
        else:
            picked = [r["item"] for r in conn.execute("SELECT item FROM art_board_items WHERE board = ? ORDER BY position", (b["uid"],)) if r["item"] in visible]
        subs = [r["tag"] for r in conn.execute("SELECT tag FROM art_board_tags WHERE board = ? AND kind = 'sub' AND active = 1 ORDER BY tag", (b["uid"],))]
        cover = b["cover"] if b["cover"] in visible or b["cover"] in crops else (picked[0] if picked else "")
        query = [r["tag"] for r in conn.execute("SELECT tag FROM art_board_tags WHERE board = ? AND kind = 'query' ORDER BY tag", (b["uid"],))]
        out.append({"uid": b["uid"], "name": b["name"], "description": b["description"], "automatic": False, "by_hand": not b["dynamic"], "cover": cover,
                    "sub_tags": subs, "items": picked, "query": query, "match_mode": b["match_mode"]})

    def auto(uid: str, name: str, picked: list[str]) -> None:
        if picked:
            out.append({"uid": uid, "name": name, "description": "", "automatic": True, "by_hand": False, "cover": picked[0], "sub_tags": [], "items": picked})

    day = today.isoformat()[5:]
    auto("auto:on-this-day", "On this day", [i["uid"] for i in shown if i["added_at"][5:10] == day and i["added_at"][:4] != str(today.year)])
    by_tag: dict[str, list[str]] = {}
    for i in shown:
        for t in i["tags"]:
            by_tag.setdefault(t, []).append(i["uid"])
    for tag, picked in sorted(by_tag.items(), key=lambda kv: (-len(kv[1]), kv[0].casefold()))[:12]:
        if len(picked) >= 5:
            auto(f"auto:tag:{tag}", tag, picked)
    return out


def library(conn: sqlite3.Connection, sensitive: bool = True) -> dict[str, Any]:
    """Everything around the pictures: keywords, their groups (categories) and collections, links, the profile and the bin.
    `sensitive=False` leaves out the NSFW links, for a phone whose NSFW mode is off."""
    def rows(sql: str) -> list[dict[str, Any]]:
        return [dict(r) for r in conn.execute(sql)]

    last = conn.execute("SELECT data FROM art_kept WHERE kind = 'sync' AND key = 'last'").fetchone()
    hidden = {r[0].casefold() for r in conn.execute(SENSITIVE)}
    own, by_group = art_collections.of(conn, "keyword"), art_collections.of(conn, "category")
    return {
        "synced": last["data"] if last else "",
        "keywords": [r | {"sensitive": r["name"].casefold() in hidden, "collections": own.get(r["name"].casefold(), [])}
                     for r in rows("SELECT name, color, category, link_url, icon FROM art_tags ORDER BY name COLLATE NOCASE")],
        "categories": [r | {"links_enabled": bool(r["links_enabled"]), "collections": by_group.get(r["name"].casefold(), [])}
                       for r in rows("SELECT name, color, icon, links_enabled FROM art_categories ORDER BY position, name COLLATE NOCASE")],
        "links": [],  # Pineart's links are Curocast's (D8)
        "collections": art_collections.listed(conn),
        **user_profile.for_art(conn),
        "trash": rows("SELECT uid, title, deleted_at, substr(hash, 1, 12) AS version, width, height, color FROM art_items "
                      "WHERE deleted_at != '' AND version_of = '' AND crop_target = '' ORDER BY deleted_at DESC, uid"),
    }


def related(shown: list[dict[str, Any]], uid: str, limit: int = 12) -> list[str]:
    """Pictures sharing the most tags, topped up with the closest in colour."""
    me = next((i for i in shown if i["uid"] == uid), None)
    if me is None:
        raise KeyError(uid)
    mine = {t.casefold() for t in me["tags"]}

    def distance(colour: str) -> int:
        if len(colour) != 7 or len(me["color"]) != 7:
            return 10**9
        return sum((int(colour[i:i + 2], 16) - int(me["color"][i:i + 2], 16)) ** 2 for i in (1, 3, 5))

    others = [i for i in shown if i["uid"] != uid]
    others.sort(key=lambda i: (-len(mine & {t.casefold() for t in i["tags"]}), distance(i["color"])))
    return [i["uid"] for i in others[:limit]]
