"""The music library on this computer: every audio file in the chosen folders (and ~/Curo/Music when it syncs), read with
mutagen into a small SQLite index. The server's Sound tracks are merged in: a server track whose file is here (same path
under the synced Music folder, or same artist, album and title) plays from here; the rest stream."""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from .. import paths

AUDIO = {".mp3", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".wav", ".wma", ".aiff", ".alac", ".ape", ".wv"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
  key TEXT PRIMARY KEY,          -- 'file:<absolute path>' or 'server:<id>'
  path TEXT NOT NULL DEFAULT '',  -- the local file, when there is one
  server_id INTEGER,              -- the Sound track id, when the server has it
  server_path TEXT NOT NULL DEFAULT '',
  title TEXT NOT NULL DEFAULT '', artist TEXT NOT NULL DEFAULT '', album TEXT NOT NULL DEFAULT '', albumartist TEXT NOT NULL DEFAULT '',
  track INTEGER NOT NULL DEFAULT 0, disc INTEGER NOT NULL DEFAULT 0, year TEXT NOT NULL DEFAULT '', genre TEXT NOT NULL DEFAULT '',
  duration REAL NOT NULL DEFAULT 0, mtime REAL NOT NULL DEFAULT 0, favourite INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS tracks_album ON tracks (albumartist, album, disc, track);
"""


NAMES = ("title", "artist", "album", "albumartist")


def _first(tags: Any, key: str) -> str:
    try:
        value = tags.get(key)
    except Exception:  # noqa: BLE001 - mutagen tag types differ
        return ""
    if isinstance(value, list):
        value = value[0] if value else ""
    return str(value or "").strip()


def _num(text: str) -> int:
    try:
        return int(str(text).split("/")[0] or 0)
    except ValueError:
        return 0


def read_tags(path: Path) -> dict[str, Any]:
    """Title, artist, album... from the file's tags; what's missing comes from its name and folders (`from_name`)."""
    out: dict[str, Any] = {"title": "", "artist": "", "album": "", "albumartist": "", "track": 0, "disc": 0, "year": "", "genre": "", "duration": 0.0}
    try:
        import mutagen

        audio = mutagen.File(path, easy=True)
    except Exception:  # noqa: BLE001 - a broken file is still listed by name
        audio = None
    if audio is not None:
        tags = audio.tags or {}
        out.update(title=_first(tags, "title"), artist=_first(tags, "artist"), album=_first(tags, "album"),
                   albumartist=_first(tags, "albumartist"), track=_num(_first(tags, "tracknumber")), disc=_num(_first(tags, "discnumber")),
                   year=_first(tags, "date")[:4], genre=_first(tags, "genre"), duration=float(getattr(audio.info, "length", 0) or 0))
    return from_name(path, out)


NAMED = re.compile(r"^\s*(?:(\d{1,3})\s*[-._)]\s*)?(?:(.+?)\s+-\s+)?(.+?)\s*$")


def from_name(path: Path, out: dict[str, Any]) -> dict[str, Any]:
    """A file without tags is read from its name and folders, only for showing (the file is never changed):
    "01 - Artist - Title.flac" in "Artist/Album/" gives the track, the artist, the title and the album."""
    if out.get("title") and out.get("artist"):
        return out
    m = NAMED.match(path.stem)
    number, artist, title = (m.group(1), m.group(2), m.group(3)) if m else (None, None, path.stem)
    folders_ = [f.casefold() for f in (path.parent.name, path.parent.parent.name) if f]
    if artist and not number and not any(artist.casefold() in f or f in artist.casefold() for f in folders_):
        artist, title = None, path.stem  # "Song - Mono Version": a dash in the title, not an artist
    if not out.get("title") or out["title"] == path.stem:
        out["title"] = (title or path.stem).strip()
    if not out.get("artist") and artist:
        out["artist"] = artist.strip()
    if not out.get("track") and number:
        out["track"] = int(number)
    parent = path.parent
    if not out.get("album") and parent.name and not parent.name.startswith("."):
        out["album"] = re.sub(r"\s*[\(\[]\d{4}[\)\]]\s*$", "", parent.name)
    if not out.get("artist") and parent.parent.name:
        out["artist"] = parent.parent.name
    return out


def _match_key(artist: str, album: str, title: str) -> tuple[str, str, str]:
    return (artist.casefold().strip(), album.casefold().strip(), title.casefold().strip())


class Library:
    def __init__(self, path: Path | None = None):
        self.path = path or paths.data_dir() / "music.sqlite"
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        if self.conn.execute("PRAGMA user_version").fetchone()[0] < 2:  # names of untagged files read better now: read them again
            with self.conn:
                self.conn.execute("UPDATE tracks SET mtime = 0")
                self.conn.execute("PRAGMA user_version = 2")
        if self.conn.execute("PRAGMA user_version").fetchone()[0] < 3:
            # A file that went (the music folder moved, 2026-12-30: every song showed twice, the old ones greyed) used to keep
            # its row with an empty path: those rows go. The server's songs are folded in again from its kept answer.
            with self.conn:
                self.conn.execute("DELETE FROM tracks WHERE key LIKE 'file:%' AND path = ''")
                self.conn.execute("PRAGMA user_version = 3")
        self.gen = 0  # goes up whenever the songs change: lists and pages made from an older one are made again
        self._memo: dict[Any, tuple[int, Any]] = {}
        for column, kind in (("plays", "INTEGER NOT NULL DEFAULT 0"), ("gain", "REAL"), ("added", "TEXT NOT NULL DEFAULT ''"),
                             *((f"o_{n}", "TEXT") for n in NAMES)):  # o_*: the file's own names while a Latin reading shows
            try:  # a library made before these came
                self.conn.execute(f"ALTER TABLE tracks ADD COLUMN {column} {kind}")
            except sqlite3.OperationalError:
                pass

    def scan(self, folders: Iterable[Path], progress=None) -> dict[str, int]:
        """Adds new and changed files, drops files that are gone. Unchanged files (same mtime) are not read again."""
        known = {r["path"]: r["mtime"] for r in self.conn.execute("SELECT path, mtime FROM tracks WHERE path != ''")}
        seen: set[str] = set()
        added = changed = 0
        try:  # a big library is read gently: this thread at low priority, a breath every 200 files
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 15)
        except (AttributeError, OSError):
            pass
        for folder in folders:
            folder = Path(folder).expanduser()
            if not folder.is_dir():
                continue
            for root, dirs, files in os.walk(folder):
                dirs[:] = [d for d in dirs if not d.startswith(".")]  # .stversions, .stfolder, hidden folders
                for name in files:
                    p = Path(root) / name
                    if p.suffix.lower() not in AUDIO:
                        continue
                    key = str(p)
                    seen.add(key)
                    try:
                        mtime = p.stat().st_mtime
                    except OSError:
                        continue
                    if known.get(key) == mtime:
                        continue
                    if (added + changed) % 200 == 199:
                        time.sleep(0.05)
                    tags = read_tags(p)
                    with self._lock, self.conn:
                        self.conn.execute(
                            "INSERT INTO tracks (key, path, title, artist, album, albumartist, track, disc, year, genre, duration, mtime) "
                            "VALUES (:key, :path, :title, :artist, :album, :albumartist, :track, :disc, :year, :genre, :duration, :mtime) "
                            "ON CONFLICT(key) DO UPDATE SET title=:title, artist=:artist, album=:album, albumartist=:albumartist, "
                            "track=:track, disc=:disc, year=:year, genre=:genre, duration=:duration, mtime=:mtime, "
                            "o_title=NULL, o_artist=NULL, o_album=NULL, o_albumartist=NULL",
                            {"key": "file:" + key, "path": key, "mtime": mtime, **tags})
                    added += key not in known
                    changed += key in known
                    if progress:
                        progress(added + changed)
        gone = [p for p in known if p not in seen]
        with self._lock, self.conn:
            for p in gone:  # the file's row goes; a song the server still has comes back from it (merge_server), as a stream
                self.conn.execute("DELETE FROM tracks WHERE key = ?", ("file:" + p,))
                self.conn.execute("UPDATE tracks SET path = '' WHERE path = ?", (p,))
        if added or changed or gone:
            self.bump()
        return {"added": added, "changed": changed, "removed": len(gone)}

    def signature(self) -> str:
        """A short digest of everything the pages show of the songs: unchanged, nothing needs drawing again."""
        import hashlib

        h = hashlib.sha1()
        with self._lock:
            for row in self.conn.execute("SELECT key, path, server_id, server_path, title, artist, album, albumartist, track, disc, "
                                         "year, genre, duration, favourite, plays, added FROM tracks ORDER BY key"):
                h.update(repr(tuple(row)).encode())
        return h.hexdigest()

    def bump(self) -> None:
        self.gen += 1
        self._memo.clear()

    def _kept(self, key: Any, make) -> Any:
        """The answer made for this generation of the library, or made now and kept (lists of thousands of songs are asked
        for on every page)."""
        hit = self._memo.get(key)
        if hit is not None and hit[0] == self.gen:
            return hit[1]
        value = make()
        if len(self._memo) > 200:
            self._memo.clear()
        self._memo[key] = (self.gen, value)
        return value

    def merge_server(self, items: list[dict[str, Any]], music_root: Path | None) -> dict[str, int]:
        """Folds the server's Sound tracks in. A server track that is also here becomes one row with both."""
        with self._lock:
            local = {r["path"]: r for r in self.conn.execute("SELECT * FROM tracks WHERE path != ''")}
        by_tags = {_match_key(r["artist"], r["album"], r["title"]): p for p, r in local.items()}
        both = only_server = 0
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM tracks WHERE key LIKE 'server:%'")
            self.conn.execute("UPDATE tracks SET server_id = NULL, server_path = ''")
            for t in items:
                here = str(music_root / t["path"]) if music_root and t.get("path") else ""
                if here not in local:
                    here = by_tags.get(_match_key(t.get("artist", ""), t.get("album", ""), t.get("title", "")), "")
                if here and here in local:
                    self.conn.execute("UPDATE tracks SET server_id = ?, server_path = ?, favourite = ? WHERE path = ?",
                                      (t["id"], t.get("path", ""), int(bool(t.get("favourite"))), here))
                    both += 1
                else:
                    self.conn.execute(
                        "INSERT OR REPLACE INTO tracks (key, server_id, server_path, title, artist, album, albumartist, track, disc, year, genre, duration, favourite) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        ("server:%s" % t["id"], t["id"], t.get("path", ""), t.get("title") or Path(t.get("path", "")).stem, t.get("artist", ""),
                         t.get("album", ""), t.get("albumartist", ""), t.get("track") or 0, t.get("disc") or 0, (t.get("date") or "")[:4],
                         t.get("genre", ""), t.get("duration") or 0, int(bool(t.get("favourite")))))
                    only_server += 1
        return {"here_and_server": both, "server_only": only_server}

    def tracks(self, query: str = "", only_local: bool = False, limit: int = 100000) -> list[dict[str, Any]]:
        return self._kept(("tracks", query, only_local, limit), lambda: self._tracks(query, only_local, limit))

    def _tracks(self, query: str, only_local: bool, limit: int) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM tracks", []
        where = []
        if query:
            where.append("(title LIKE ? OR artist LIKE ? OR album LIKE ? OR albumartist LIKE ? "
                         "OR o_title LIKE ? OR o_artist LIKE ? OR o_album LIKE ? OR o_albumartist LIKE ?)")  # the originals too
            args += [f"%{query}%"] * 8
        if only_local:
            where.append("path != ''")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY COALESCE(NULLIF(albumartist, ''), artist) COLLATE NOCASE, album COLLATE NOCASE, disc, track, title COLLATE NOCASE LIMIT ?"
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, args + [limit])]

    def albums(self) -> list[dict[str, Any]]:
        return self._kept("albums", self._albums)

    def _albums(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(
                "SELECT COALESCE(NULLIF(albumartist, ''), artist) AS artist, album, COUNT(*) AS tracks, SUM(path != '') AS here, MAX(path) AS path, MAX(server_id) AS server_id "
                "FROM tracks WHERE album != '' GROUP BY 1, 2 ORDER BY 1 COLLATE NOCASE, 2 COLLATE NOCASE")]

    def where(self, sql: str, args: tuple = (), order: str = "") -> list[dict[str, Any]]:
        """Songs matching a condition, in album order unless told otherwise."""
        order = order or "COALESCE(NULLIF(albumartist, ''), artist) COLLATE NOCASE, album COLLATE NOCASE, disc, track, title COLLATE NOCASE"

        def make() -> list[dict[str, Any]]:
            with self._lock:
                return [dict(r) for r in self.conn.execute(f"SELECT * FROM tracks WHERE {sql} ORDER BY {order}", args)]

        return self._kept(("where", sql, tuple(args), order), make)

    def artists(self) -> list[dict[str, Any]]:
        return self._kept("artists", self._artists)

    def _artists(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(
                "SELECT COALESCE(NULLIF(albumartist, ''), artist) AS artist, COUNT(*) AS tracks, COUNT(DISTINCT album) AS albums, MAX(path) AS path, MAX(server_id) AS server_id, "
                "GROUP_CONCAT(path, char(10)) AS paths "
                "FROM tracks WHERE COALESCE(NULLIF(albumartist, ''), artist) != '' GROUP BY 1 ORDER BY 1 COLLATE NOCASE")]

    def genres(self) -> list[dict[str, Any]]:
        return self._kept("genres", self._genres)

    def _genres(self) -> list[dict[str, Any]]:
        """A song may hold up to three genres ("a; b; c"): it counts under each."""
        counts: dict[str, int] = {}
        first: dict[str, dict[str, Any]] = {}
        with self._lock:
            for row in self.conn.execute("SELECT genre, path, server_id, album, artist, albumartist FROM tracks WHERE genre != '' ORDER BY album != '' DESC, path = '', path"):
                for one in {x.strip() for x in row["genre"].replace(",", ";").split(";") if x.strip()}:
                    counts[one] = counts.get(one, 0) + 1
                    first.setdefault(one, dict(row))
        return [{"genre": g, "tracks": n, "first": first[g]} for g, n in sorted(counts.items(), key=lambda kv: kv[0].casefold())]

    def name_paths(self, root: Path) -> None:
        """Gives every song under the Music folder its path inside it, the name the server and the folder's data use."""
        prefix = str(root).rstrip("/") + "/"
        with self._lock, self.conn:
            self.conn.execute("UPDATE tracks SET server_path = substr(path, ?) WHERE server_path = '' AND substr(path, 1, ?) = ?",
                              (len(prefix) + 1, len(prefix), prefix))

    def apply_details(self, root: Path, songs: list[dict[str, Any]]) -> None:
        """The server's details for the songs here (Music/.curodav/sound/library.json): genres, plays, loudness, when added."""
        with self._lock, self.conn:
            for t in songs:
                if not isinstance(t, dict) or not t.get("path"):
                    continue
                self.conn.execute(
                    "UPDATE tracks SET server_path = ?, genre = COALESCE(NULLIF(?, ''), genre), plays = ?, gain = ?, added = ? WHERE path = ?",
                    (t["path"], t.get("genre") or "", int(t.get("plays") or 0), t.get("gain"), t.get("added_at") or "", str(root / t["path"])))

    def apply_latin(self, root: Path, readings: dict[str, dict[str, str]], on: bool) -> bool:
        """Curo's readings in Latin letters in place of the file's names (kept under o_*), or the file's names back.
        Answers whether anything changed."""
        want = {str(root / rel): r for rel, r in readings.items()} if on else {}
        changed = False
        with self._lock, self.conn:
            for row in self.conn.execute("SELECT key, path, " + ", ".join(NAMES) + ", " + ", ".join(f"o_{n}" for n in NAMES)
                                         + " FROM tracks WHERE path != ''").fetchall():
                own = {n: row[f"o_{n}"] if row[f"o_{n}"] is not None else row[n] for n in NAMES}
                r = want.get(row["path"]) or {}
                shown = {n: (r.get(n) or own[n]) for n in NAMES}
                if all(shown[n] == row[n] for n in NAMES) and (bool(r) == (row["o_title"] is not None)):
                    continue
                kept = own if r else {n: None for n in NAMES}
                self.conn.execute("UPDATE tracks SET " + ", ".join(f"{n} = ?, o_{n} = ?" for n in NAMES) + " WHERE key = ?",
                                  [v for n in NAMES for v in (shown[n], kept[n])] + [row["key"]])
                changed = True
        return changed

    def set_likes(self, root: Path, liked: set[str]) -> None:
        """Marks exactly the liked songs (paths inside the music folder)."""
        here = {str(root / p) for p in liked}
        with self._lock, self.conn:
            for key, path in self.conn.execute("SELECT key, path FROM tracks WHERE path != ''").fetchall():
                self.conn.execute("UPDATE tracks SET favourite = ? WHERE key = ?", (int(path in here), key))

    def set_favourite(self, key: str, on: bool) -> None:
        """A like changes one song: the kept lists get the new mark in place, and only the liked lists are made again."""
        with self._lock, self.conn:
            self.conn.execute("UPDATE tracks SET favourite = ? WHERE key = ?", (int(on), key))
        for k, (_g, value) in list(self._memo.items()):
            if isinstance(k, tuple) and k[0] == "where" and "favourite" in k[1]:
                del self._memo[k]
            elif isinstance(value, list):
                for t in value:
                    if isinstance(t, dict) and t.get("key") == key:
                        t["favourite"] = int(on)

    def by_rel(self, rels: list[str], missing: bool = False) -> list[dict[str, Any]]:
        """Songs for server paths, in the order given (a playlist). Paths with no song here are left out, or with `missing`
        kept as a stand-in named from the path (shown greyed, never played)."""
        return self._kept(("by_rel", tuple(rels), missing), lambda: self._by_rel(rels, missing))

    def _by_rel(self, rels: list[str], missing: bool = False) -> list[dict[str, Any]]:
        from .sync import music_root

        root = music_root()
        out = []
        with self._lock:
            for r in rels:
                row = self.conn.execute("SELECT * FROM tracks WHERE server_path = ? OR path = ? LIMIT 1", (r, str(root / r))).fetchone()
                if row:
                    out.append(dict(row))
                elif missing:
                    p = Path(r)
                    named = from_name(p, {"title": "", "artist": "", "album": "", "track": 0})
                    out.append({**named, "key": "missing:" + r, "path": "", "server_path": r, "missing": True, "duration": 0,
                                "favourite": 0, "albumartist": ""})
        return out

    def counts(self) -> dict[str, int]:
        with self._lock:
            row = self.conn.execute("SELECT COUNT(*) AS n, SUM(path != '') AS here, SUM(server_id IS NOT NULL) AS server FROM tracks").fetchone()
        return {"tracks": row["n"] or 0, "here": row["here"] or 0, "on_server": row["server"] or 0}
