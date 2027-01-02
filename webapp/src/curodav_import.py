"""Brings a Curodav server's data into Curo, once: `curo-ctl import --from /srv/curodav` runs this (python -m src.curodav_import).

Curo never reads Curodav's folder by itself (config.py), so this is the only way data comes over. What it does, in order:

1. Reads Curodav's .env to find its database, files and book library. Nothing there is ever written: the database is opened
   read only and copied with SQLite's backup API, so a running Curodav is not disturbed and the copy is consistent.
2. Copies the data folder beside the database, leaving out what Curo dropped or must not share with a Curodav that keeps
   running: the backups (Curo makes its own), the Vault (`*.kdbx`), Captures (`apps/`), Curodav's own Syncthing (its keys are Curodav's device; two servers with one device id would
   confuse every paired computer) and caches that rebuild themselves.
3. Copies (or shares) the book library, translates Curodav's settings (CC_X and CURODAV_X) into Curo's (CURO_X) and points
   every path that named Curodav's folders at Curo's.
4. In the copied database only: Syncthing is marked off (turn it on in Curo once Curodav stops), and the phone pushes are
   dropped (they belong to Curodav's address; Curo's own come when a browser allows them on Curo).
5. Runs Curo's migrations on the copy, then puts it in place. A Curo database already there is never overwritten unless
   --replace is given, and then it is kept beside, renamed.

`--dry-run` does steps 1 to 3 on paper: it reads only and prints what would come over, how big it is and whether it fits.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import stat
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

DB_NAME = "curo.sqlite"
# Top-level entries of Curodav's data folder that stay behind, and why (printed in the plan).
LEFT_BEHIND = {
    "backups": "Curodav's backups; Curo makes its own",
    "syncthing": "Curodav's Syncthing device; Curo gets its own when you turn Syncthing on",
    "apps": "Captures, which Curo dropped",
    "restic": "Curodav's differences-only backups",
    "photo_cache": "a cache that rebuilds itself",
    "previews": "Curodav's preview runs",
    "upload_tmp": "unfinished uploads, which Curo makes again when a file is sent",
}
# Pineart's pictures (libraries/Art) come over again: Pineart is a Curo plugin (D25).
LEFT_BEHIND_INSIDE: dict[Path, str] = {}
LEFT_BEHIND_SUFFIXES = (".kdbx", ".kdbx.lock", ".lock", "-wal", "-shm", "-journal")
# Syncthing's old versions and the leftovers of a rescue (.stversions, .stversions-calibre-...): duplicates, never Curo's data.
STVERSIONS = ".stversions"
# --media=link: files from this size are hard links to Curodav's (songs, films, books, pictures: no second copy on the disk);
# smaller ones (notes, covers, settings) and every database or secret are real copies, so the two apps never write into one.
LINK_MIN = 1 << 20
# A Proxmox thin disk can have less room than the container shows, so a big real copy waits for --yes-big.
BIG_COPY = 20 << 30
BIG_SHARE = 0.25
NEVER_LINKED = (".sqlite", ".sqlite3", ".db", ".json", ".env", ".toml", ".ini", ".conf", ".yml", ".yaml")
# Settings that are about where Curodav lives, its own ports or its own choices: Curo has its own.
NOT_CARRIED = {"DB_PATH", "BACKUP_DIR", "FILES_DIR", "PHOTO_CACHE_DIR", "ENV_FILE", "PORT", "HOST", "AUTH_SECRET", "DEPLOY_MODE",
               "MODULES", "PLUGINS", "SERVICES_FILE", "MACHINE_SYNCTHING", "SYNCTHING_GUI_PORT", "SYNCTHING_PORT", "TEXIGN_DIR",
               "REPO_URL", "SKIP_AUTH", "ATLAS_DATA", "ATLAS_PYTHON"}  # Atlas left Curo
# Curo's own Syncthing must not take Curodav's ports while both run.
CURO_DEFAULTS = {"CURO_SYNCTHING_GUI_PORT": "8395", "CURO_SYNCTHING_PORT": "22100"}


class ImportError_(Exception):
    """Something that stops the import before anything was written."""


@dataclass
class Plan:
    old_db: Path
    old_data: Path
    old_files: Path | None  # only when Curodav's files lived outside its data folder
    old_library: Path | None
    new_data: Path
    new_library: Path | None
    library_mode: str
    copies: list[tuple[Path, Path, int]] = field(default_factory=list)  # source, target, bytes
    left: list[tuple[str, str]] = field(default_factory=list)  # what stays behind, why
    env: dict[str, str] = field(default_factory=dict)
    env_dropped: list[str] = field(default_factory=list)
    paths: dict[str, str] = field(default_factory=dict)  # old prefix -> new prefix, rewritten in the database
    forced_modules: set[str] = field(default_factory=set)  # modules Curodav's .env forced on (CC_MODULES), shown by Curo's plugins
    media: str = "copy"  # "copy" (every file copied) or "link" (big files hard-linked to Curodav's, see LINK_MIN)
    media_why: str = ""
    linkable: int = 0  # bytes that link mode links instead of copying
    unreadable: int = 0  # files link mode would link that other users (Curo's user) cannot read
    writable: int = 0  # ...and that every user may write: Curo could change Curodav's file through its link
    unreadable_group: bool = True  # ...and whether all of them are readable by their group
    stversions: int = 0  # bytes of Syncthing's old versions left behind
    files: int = 0  # files that come over
    done: int = 0  # bytes an earlier run that stopped has written already (real copies in place); a rerun continues from there

    @property
    def bytes(self) -> int:
        """What the copy takes on the disk: everything, or with links only what is really copied."""
        return self.total - (self.linkable if self.media == "link" else 0)

    @property
    def remaining(self) -> int:
        """What this run still writes: a rerun after a stop keeps what is in place."""
        return max(0, self.bytes - self.done)

    @property
    def total(self) -> int:
        return sum(size for *_, size in self.copies)


def read_env(path: Path) -> dict[str, str]:
    """KEY=VALUE lines of a .env, quotes taken off; comments and blank lines skipped."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key] = value
    return out


def _setting(env: dict[str, str], name: str) -> str:
    """Curodav read CURODAV_X first, then CC_X."""
    return env.get(f"CURODAV_{name}") or env.get(f"CC_{name}") or ""


def _size(path: Path) -> int:
    return _measure(path)[0]


def _linkable(name: str, st: os.stat_result) -> bool:
    return stat.S_ISREG(st.st_mode) and st.st_size >= LINK_MIN and not name.lower().endswith(NEVER_LINKED)


def _ignored(name: str) -> bool:
    return name.startswith(STVERSIONS) or name.endswith(LEFT_BEHIND_SUFFIXES)


def _measure(path: Path) -> tuple[int, int, int, bool, int, int]:
    """Bytes that come over, of them bytes link mode would link, linkable files other users cannot read (and whether their
    group can), and bytes of Syncthing's old versions left behind. Reads only file metadata."""
    total = linkable = unreadable = stv = writable = 0
    group_ok = True

    def one(full: str, name: str) -> None:
        nonlocal total, linkable, unreadable, group_ok, writable
        try:
            st = os.lstat(full)
        except OSError:
            return
        total += st.st_size
        if _linkable(name, st):
            linkable += st.st_size
            if st.st_mode & stat.S_IWOTH:
                writable += 1
            if not st.st_mode & stat.S_IROTH:
                unreadable += 1
                group_ok = group_ok and bool(st.st_mode & stat.S_IRGRP)

    if path.is_symlink() or not path.is_dir():
        one(str(path), path.name)
        return total, linkable, unreadable, group_ok, stv, writable
    for root, dirs, files in os.walk(path):
        for d in [d for d in dirs if d.startswith(STVERSIONS)]:
            dirs.remove(d)
            stv += _size_all(os.path.join(root, d))
        for name in files:
            if not _ignored(name):
                one(os.path.join(root, name), name)
    return total, linkable, unreadable, group_ok, stv, writable


def _count(path: Path) -> int:
    if path.is_symlink() or not path.is_dir():
        return 1
    n = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not d.startswith(STVERSIONS)]
        n += sum(1 for name in files if not _ignored(name))
    return n


def _written(path: Path) -> int:
    """Bytes of real files already at a copy's target (an earlier run that stopped): hard links took no room, so they are left out."""
    total = 0
    if not path.exists() or path.is_symlink():
        return 0
    if path.is_file():
        st = path.stat()
        return st.st_size if st.st_nlink == 1 else 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                st = os.lstat(os.path.join(root, name))
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                total += st.st_size
    return total


COPY_RATE = 80 * 1024 * 1024  # bytes a second a copy on one ordinary disk keeps up (read and write); a thin or busy disk is slower
FILE_RATE = 1500  # files a second for links, folders and the many small files


def estimate(p: Plan) -> int:
    """Seconds this run should take, roughly: the bytes still to copy, the files to walk, and the database's copy and check."""
    return int((p.remaining + 2 * p.old_db.stat().st_size) / COPY_RATE + p.files / FILE_RATE) + 30


def _duration(seconds: int) -> str:
    if seconds < 90:
        return "about a minute"
    if seconds < 3600:
        return f"about {round(seconds / 60)} minutes"
    return f"about {seconds // 3600} h {round(seconds % 3600 / 60)} min"


def _size_all(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def _device(path: Path) -> int:
    while not path.exists():
        path = path.parent
    return path.stat().st_dev


def _left_behind(rel: Path) -> str | None:
    if len(rel.parts) == 1 and rel.parts[0] in LEFT_BEHIND:
        return LEFT_BEHIND[rel.parts[0]]
    if rel in LEFT_BEHIND_INSIDE:
        return LEFT_BEHIND_INSIDE[rel]
    if rel.name.endswith(LEFT_BEHIND_SUFFIXES):
        return "the Vault, which Curo dropped" if ".kdbx" in rel.name else "a lock or a database side file"
    return None


def plan(old_base: Path, new_data: Path, library_mode: str = "copy", new_library: Path | None = None, media: str = "auto") -> Plan:
    """What would come over from the Curodav installed in `old_base` (/srv/curodav), read only."""
    if library_mode not in {"copy", "share", "skip"}:
        raise ImportError_("--library is copy, share or skip")
    if media not in {"copy", "link", "auto"}:
        raise ImportError_("--media is copy, link or auto")
    env = read_env(old_base / "shared" / ".env")
    old_db = Path(_setting(env, "DB_PATH") or old_base / "shared" / "data" / "cache.sqlite")
    if not old_db.is_file():
        raise ImportError_(f"No Curodav database at {old_db}")
    old_data = old_db.parent
    files_setting = _setting(env, "FILES_DIR")
    old_files = Path(files_setting) if files_setting and not Path(files_setting).resolve().is_relative_to(old_data.resolve()) else None
    lib = _setting(env, "LIBRARY_PATH")
    old_library = Path(lib) if lib and Path(lib).is_dir() else None
    if library_mode == "copy" and old_library and new_library is None:
        new_library = old_library.with_name(old_library.name.replace("curodav", "curo")) if "curodav" in old_library.name else old_library.with_name(old_library.name + "-curo")
    if library_mode == "share":
        new_library = old_library
    if library_mode == "skip" or old_library is None:
        new_library = None
    out = Plan(old_db, old_data, old_files, old_library, new_data, new_library, library_mode)

    backup_dir = _setting(env, "BACKUP_DIR")
    for entry in sorted(old_data.iterdir()):
        rel = entry.relative_to(old_data)
        if entry == old_db or entry.name.startswith(old_db.name):
            continue
        if backup_dir and entry.resolve() == Path(backup_dir).resolve():
            out.left.append((str(rel), LEFT_BEHIND["backups"]))
            continue
        if entry.name.startswith(STVERSIONS):
            out.stversions += _size_all(str(entry))
            continue
        why = _left_behind(rel)
        if why:
            out.left.append((str(rel), why))
            continue
        if entry.is_dir() and not entry.is_symlink() and rel.parts[0] == "libraries":
            for inner in sorted(entry.iterdir()):
                why = _left_behind(inner.relative_to(old_data))
                if inner.name.startswith(STVERSIONS):
                    out.stversions += _size_all(str(inner))
                    continue
                if why:
                    out.left.append((str(inner.relative_to(old_data)), why))
                else:
                    out.copies.append((inner, new_data / inner.relative_to(old_data), _size(inner)))
            continue
        out.copies.append((entry, new_data / rel, _size(entry)))
    if old_files:
        out.copies.append((old_files, new_data / "files", _size(old_files)))
    if library_mode == "copy" and old_library and new_library:
        out.copies.append((old_library, new_library, _size(old_library)))

    for key, value in env.items():
        name = key.removeprefix("CURODAV_") if key.startswith("CURODAV_") else key.removeprefix("CC_") if key.startswith("CC_") else None
        if name is None:
            continue
        if name in NOT_CARRIED:
            out.env_dropped.append(key)
            if name == "MODULES":  # not a setting in Curo, but what it showed must stay shown: it joins the module switches
                out.forced_modules |= {k.strip() for k in value.split(",") if k.strip()}
            continue
        if name == "LIBRARY_PATH":
            if new_library:
                out.env["CURO_LIBRARY_PATH"] = str(new_library)
            continue
        if name == "MUSIC_DIR" and Path(value).is_absolute() and Path(value).resolve().is_relative_to(old_data.resolve()):
            value = str(new_data / Path(value).resolve().relative_to(old_data.resolve()))
        out.env.setdefault(f"CURO_{name}", value)  # CURODAV_X came first in Curodav, and is met first only if written first; both agree anyway
    out.env.update(CURO_DEFAULTS)

    _choose_media(out, media)

    out.paths[str(old_data.resolve())] = str(new_data.resolve() if new_data.exists() else new_data)
    if old_files:
        out.paths[str(old_files.resolve())] = str(new_data / "files")
    if old_library and new_library and new_library != old_library:
        out.paths[str(old_library.resolve())] = str(new_library)
    return out


def _choose_media(out: Plan, media: str) -> None:
    """Measures what comes over and picks copies or links. Links need Curodav and Curo on one filesystem; "auto" links only
    when a full copy would not fit."""
    out.linkable = out.unreadable = out.writable = 0
    for source, target, _size_ in out.copies:
        _total, linkable, unreadable, group_ok, stv, writable = _measure(source)
        out.linkable += linkable
        out.unreadable += unreadable
        out.writable += writable
        out.unreadable_group = out.unreadable_group and group_ok
        out.stversions += stv
    out.files = sum(_count(source) for source, _target, _size_ in out.copies)
    out.done = sum(_written(target) for _source, target, _size_ in out.copies)
    targets = {target.parent for _source, target, _size_ in out.copies} | {out.new_data}
    same = all(_device(source) == _device(target) for source, target, _size_ in out.copies) and \
        len({_device(t) for t in targets}) == 1
    full = out.total + out.old_db.stat().st_size
    if media == "link" and not same:
        raise ImportError_("--media=link needs Curodav and Curo's data on one filesystem (a hard link cannot cross disks)")
    if media == "link":
        out.media, out.media_why = "link", "asked for"
    elif media == "auto" and same and out.linkable and full * 1.1 > _free(out.new_data):
        out.media, out.media_why = "link", "a full copy would not fit, and Curodav and Curo share one filesystem"
    else:
        out.media = "copy"
        out.media_why = "asked for" if media == "copy" else ("it fits" if same or full * 1.1 <= _free(out.new_data)
                                                             else "Curodav and Curo are on different filesystems, so links cannot be made")


def _text_columns(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """(table, column) of every TEXT-ish column of an ordinary table: full-text indexes and their shadow tables are left alone
    (their contents follow from the tables they index)."""
    rows = conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall()
    virtual = {name for name, sql in rows if (sql or "").upper().startswith("CREATE VIRTUAL")}
    shadow = {name for name, _ in rows for v in virtual if name.startswith(v + "_")}
    out = []
    for name, _sql in rows:
        if name in virtual or name in shadow:
            continue
        for col in conn.execute(f'PRAGMA table_info("{name}")').fetchall():
            kind = (col[2] or "").upper()
            if kind == "" or "CHAR" in kind or "TEXT" in kind or "CLOB" in kind or "JSON" in kind:
                out.append((name, col[1]))
    return out


def path_mentions(conn: sqlite3.Connection, prefixes: dict[str, str]) -> dict[str, int]:
    """How many values in each table name one of Curodav's folders."""
    found: dict[str, int] = {}
    for table, column in _text_columns(conn):
        for old in prefixes:
            n = conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE instr("{column}", ?) > 0', (old,)).fetchone()[0]
            if n:
                found[table] = found.get(table, 0) + n
    return found


def rewrite_paths(conn: sqlite3.Connection, prefixes: dict[str, str]) -> int:
    changed = 0
    for table, column in _text_columns(conn):
        for old, new in prefixes.items():
            cur = conn.execute(f'UPDATE "{table}" SET "{column}" = replace("{column}", ?, ?) WHERE instr("{column}", ?) > 0', (old, new, old))
            changed += cur.rowcount
    return changed


def _human(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def _free(path: Path) -> int:
    probe = path
    while not probe.exists():
        probe = probe.parent
    return shutil.disk_usage(probe).free


def describe(p: Plan) -> list[str]:
    db_size = p.old_db.stat().st_size
    lines = [f"From Curodav: {p.old_db} ({_human(db_size)})", f"Into Curo:    {p.new_data / DB_NAME}", ""]
    lines.append("Comes over:")
    for source, target, size in p.copies:
        lines.append(f"  {source} -> {target}  ({_human(size)})")
    if p.library_mode == "share" and p.old_library:
        lines.append(f"  the book library stays where it is and both use it: {p.old_library}")
    lines.append("")
    lines.append("Stays behind:")
    for rel, why in p.left:
        lines.append(f"  {rel}: {why}")
    if p.stversions:
        lines.append(f"  .stversions folders ({_human(p.stversions)}): Syncthing's old versions and rescue leftovers, duplicates")
    lines.append("")
    lines.append("Settings carried over (as CURO_ names): " + (", ".join(sorted(p.env)) or "none"))
    if p.env_dropped:
        lines.append("Settings left out (Curo has its own): " + ", ".join(sorted(p.env_dropped)))
    if p.forced_modules:
        lines.append("Modules Curodav's settings kept on stay shown in Curo: " + ", ".join(sorted(p.forced_modules)))
    try:
        with _read_only(p.old_db) as conn:
            mentions = path_mentions(conn, p.paths)
            meta = dict(conn.execute("SELECT key, value FROM app_meta WHERE key IN ('syncthing_on')").fetchall())
            pushes = conn.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0] if _has_table(conn, "push_subscriptions") else 0
    except sqlite3.Error as exc:
        raise ImportError_(f"Curodav's database could not be read: {exc}") from exc
    if mentions:
        lines.append("Paths pointed at Curo's folders: " + ", ".join(f"{t} ({n})" for t, n in sorted(mentions.items())))
    if meta.get("syncthing_on") == "1":
        lines.append("Syncthing stays with Curodav; turn it on in Curo (Settings, Connections) after Curodav stops.")
    lines.append("Differences-only backups wait until you start them in Curo (Settings, Backups): Curodav's keep the files the two share.")
    if pushes:
        lines.append(f"{pushes} phone push subscription(s) stay with Curodav; allow notifications on Curo's address to get Curo's.")
    need = db_size + p.remaining
    free = _free(p.new_data)
    lines.append("")
    if p.done or _resuming(p):
        lines.append(f"An earlier run stopped: {_human(p.done)} is in place already and stays; this run continues from there.")
    if p.media == "link":
        lines.append(f"Files: hard links ({p.media_why}). {_human(p.linkable)} of songs, films, books and pictures (each file from "
                     f"{_human(LINK_MIN)}) are the same files as Curodav's, taking no second place on the disk; databases, notes and")
        lines.append("  settings are real copies, so the two apps never write into one. Linked files stay Curodav's: Curo reads them, and"
                     " a change Curo tries on one (a song's tags) is refused; what you add in Curo is Curo's own. Deleting in one app")
        lines.append("  leaves the other's file. Removing Curo later leaves every file of Curodav's as it was.")
        if p.unreadable:
            fix = ("sudo usermod -aG curodav curo" if p.unreadable_group else
                   "sudo find /srv/curodav -type f ! -perm -o=r -exec chmod o+r {} +  (makes them readable by every user)")
            lines.append(f"  {p.unreadable} of those files cannot be read by Curo's user, so Curo would not open them. To let it: {fix}")
        if p.writable:
            lines.append(f"  {p.writable} of those files may be written by every user, so a change made in Curo would change Curodav's"
                         " file too. To keep them apart: sudo find /srv/curodav -type f -perm -o=w -exec chmod o-w {} +")
    else:
        lines.append(f"Files: real copies ({p.media_why}).")
    lines.append(f"Needs {_human(need)}; {_human(free)} free where Curo keeps its data.")
    lines.append(f"Takes {_duration(estimate(p))} for {p.files} files (at about {COPY_RATE // 1024 // 1024} MB/s; a busy or thin disk takes longer). "
                 "Curo is stopped meanwhile; Curodav keeps running. If it stops, run the same command again: it continues.")
    if need * 1.1 > free:
        hint = "--media=link (same filesystem: songs, films and books are not copied) or " if p.media != "link" and p.linkable else ""
        lines.append(f"NOT ENOUGH ROOM: free some space, or run with {hint}--library=share so the books are not copied.")
    elif big_copy(p):
        lines.append(big_copy(p) + ".")
    return lines


def _drop_app_addresses(conn) -> None:
    """Curodav let a web app have a host name of its own; in Curo each is only a path under the one address (D31)."""
    row = conn.execute("SELECT value FROM app_meta WHERE key = 'web_apps'").fetchone()
    try:
        kept = json.loads(row[0]) if row and row[0] else None
    except ValueError:
        kept = None
    if not isinstance(kept, dict) or not isinstance(kept.get("apps"), dict):
        return
    apps = {k: {f: v for f, v in a.items() if f != "address"} for k, a in kept["apps"].items() if isinstance(a, dict)}
    conn.execute("UPDATE app_meta SET value = ? WHERE key = 'web_apps'", (json.dumps({**kept, "apps": apps}),))


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM pragma_table_list WHERE schema = 'main' AND type = 'table' AND name = ?", (name,)).fetchone() is not None


class _read_only:
    """Curodav's database, read only. Reading a WAL database leaves its -wal and -shm side files behind when they were not there
    (a stopped Curodav): made by root, they would keep Curodav's own user from opening its database. So side files this made are
    taken away again; a reader never writes into them, so they are empty."""

    def __init__(self, path: Path):
        self.path = path
        self.sides = [Path(f"{path}-wal"), Path(f"{path}-shm")]

    def __enter__(self) -> sqlite3.Connection:
        self.had = {side: side.exists() for side in self.sides}
        self.conn = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True, timeout=30)
        return self.conn

    def __exit__(self, *exc) -> None:
        self.conn.close()
        wal = self.sides[0]
        if not self.had[wal] and wal.exists() and wal.stat().st_size == 0:
            for side in self.sides:
                if not self.had[side]:
                    side.unlink(missing_ok=True)


def _relink(dest: str, prefixes: list[tuple[str, str]]) -> str:
    """A link into Curodav's own folders points at the same place in Curo's; any other link stays as it is."""
    if os.path.isabs(dest):
        for old, new in prefixes:
            if dest == old or dest.startswith(old.rstrip("/") + "/"):
                return new + dest[len(old):]
    return dest


def _clear(target: str, what: str) -> None:
    """Makes room at `target`: a link or a file goes (Curo's own fresh-install links, or a half-done import's copy); an
    empty folder goes; a folder that holds something is never removed."""
    if os.path.islink(target) or os.path.isfile(target):
        os.unlink(target)
    elif os.path.isdir(target):
        try:
            os.rmdir(target)
        except OSError:
            raise ImportError_(f"{target} is a folder that holds files, where Curodav has {what}; move it aside and run "
                               "the import again") from None


def _put_link(source: str, target: str, prefixes: list[tuple[str, str]], gone: tuple[str, ...] = ()) -> None:
    """The link again, pointing into Curo's folders. One into a part of Curodav that stays behind (Captures, its Syncthing...)
    is not made: in Curo it would lead nowhere. A link elsewhere stays as it is, even one whose place is not mounted now."""
    raw = os.readlink(source)
    if os.path.isabs(raw) and any(raw == g or raw.startswith(g + "/") for g in gone):
        return
    dest = _relink(raw, prefixes)
    if os.path.islink(target) and os.readlink(target) == dest:
        return
    if os.path.lexists(target):
        _clear(target, "a link")
    os.symlink(dest, target)


def _put_file(source: str, target: str, link: bool) -> None:
    """A hard link for a big media file (with link), a real copy for the rest. Run again, what is in place already stays:
    the same file linked, or a copy of the same size and time."""
    st = os.lstat(source)
    if os.path.lexists(target):
        if os.path.isfile(target) and not os.path.islink(target):
            have = os.lstat(target)
            if (have.st_dev, have.st_ino) == (st.st_dev, st.st_ino):
                return
            if have.st_size == st.st_size and int(have.st_mtime) == int(st.st_mtime) and \
                    not (link and _linkable(os.path.basename(source), st)):
                return
        _clear(target, "a file")
    if link and _linkable(os.path.basename(source), st):
        os.link(source, target, follow_symlinks=False)
    else:
        shutil.copy2(source, target, follow_symlinks=False)


def _copy(source: Path, target: Path, link: bool = False, prefixes: list[tuple[str, str]] | None = None, gone: tuple[str, ...] = ()) -> None:
    """Copies (or links) `source` to `target`, leaving behind what _ignored names. Curodav's links into its own folders
    are made again pointing into Curo's, so Curo never writes into Curodav through them. Safe to run again."""
    prefixes = prefixes or []
    target.parent.mkdir(parents=True, exist_ok=True)

    def walk(src: str, dst: str) -> None:
        if os.path.islink(src):
            _put_link(src, dst, prefixes, gone)
        elif os.path.isdir(src):
            if os.path.lexists(dst) and (os.path.islink(dst) or not os.path.isdir(dst)):
                _clear(dst, "a folder")
            os.makedirs(dst, exist_ok=True)
            with os.scandir(src) as entries:
                names = sorted(e.name for e in entries)
            for name in names:
                if not _ignored(name):
                    walk(os.path.join(src, name), os.path.join(dst, name))
            shutil.copystat(src, dst, follow_symlinks=False)
        else:
            _put_file(src, dst, link)

    walk(str(source), str(target))


def _gone(p: Plan) -> tuple[str, ...]:
    """The parts of Curodav that stay behind, each as written and as resolved: links into them are not made again. Backups is
    not one: Curo keeps its own in the same place, so the link leads there."""
    out = set()
    for rel, _why in p.left:
        if rel == "backups":
            continue
        old = p.old_data / rel
        out |= {str(old), str(old.resolve())}
    return tuple(sorted(out))


def _prefixes(p: Plan) -> list[tuple[str, str]]:
    """Curodav's folders and where they are in Curo, each as written and as resolved, the longest first."""
    pairs = dict(p.paths)
    for old in (p.old_data, p.old_files, p.old_library if p.library_mode == "copy" else None):
        if old is not None and str(old.resolve()) in p.paths:
            pairs[str(old)] = p.paths[str(old.resolve())]
    return sorted(pairs.items(), key=lambda kv: -len(kv[0]))


def merge_env(path: Path, values: dict[str, str]) -> None:
    """Adds `values` to Curo's .env; Curo's own lines (its database, backups, sign-in secret) are kept as they are."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    have = {line.split("=", 1)[0].strip() for line in lines if "=" in line and not line.lstrip().startswith("#")}
    added = [f"{k}={v}" for k, v in sorted(values.items()) if k not in have]
    if added:
        lines += ["", f"# Brought over from Curodav by curo-ctl import on {time.strftime('%Y-%m-%d %H:%M')}", *added]
        text = "\n".join(lines) + "\n"
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        if path.exists():
            shutil.copymode(path, tmp)
        tmp.replace(path)


# What a person makes. A database where all of these are empty is the one a fresh install made: the import sets it aside
# without asking for --replace.
_OWN_TABLES = ("tasks", "events", "notes", "contacts", "habits", "entries", "finance_transactions", "documents")


def _holds_data(path: Path) -> bool:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return any(_has_table(conn, t) and conn.execute(f'SELECT 1 FROM "{t}" LIMIT 1').fetchone() for t in _OWN_TABLES)
    finally:
        conn.close()


RUN_MARK = ".import-running"  # in Curo's data folder while an import runs: {"from", "stage"}; gone when it finished


def _mark(p: Plan) -> Path:
    return p.new_data / RUN_MARK


def _resuming(p: Plan) -> dict:
    """What an earlier run that stopped left in its mark, or {}: the same Curodav, so this run continues it."""
    try:
        found = json.loads(_mark(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) and found.get("from") == str(p.old_db) else {}


def _set_mark(p: Plan, stage: str) -> None:
    tmp = _mark(p).with_suffix(".tmp")
    tmp.write_text(json.dumps({"from": str(p.old_db), "stage": stage, "at": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
    tmp.replace(_mark(p))


def big_copy(p: Plan) -> str:
    """Why a copy this big waits for --yes-big, or "" when it does not."""
    need = p.remaining + p.old_db.stat().st_size
    if need <= min(BIG_COPY, BIG_SHARE * _free(p.new_data)):
        return ""
    return (f"This would write {_human(need)}. On a Proxmox thin disk the real free space can be smaller than the container "
            "shows; check `lvs` on the host first, then give --yes-big")


def run(p: Plan, env_file: Path | None, replace: bool = False, log=None, yes_big: bool = False) -> Path:
    """Does the import planned in `p`. Returns Curo's database."""
    log = log or _say
    target = p.new_data / DB_NAME
    earlier = _resuming(p)
    if earlier.get("stage") == "migrations" and target.exists():
        log("An earlier run copied everything and stopped before Curo's migrations; continuing with them.")
        return _finish(p, target, env_file, log)
    if target.exists() and not replace and not earlier and _holds_data(target):
        raise ImportError_(f"Curo already has a database at {target}; give --replace to set it aside and import anyway")
    if p.remaining + p.old_db.stat().st_size > _free(p.new_data):
        raise ImportError_("Not enough room for the copy; nothing was written")
    if not yes_big and big_copy(p):
        raise ImportError_(big_copy(p) + "; nothing was written")
    p.new_data.mkdir(parents=True, exist_ok=True)
    if earlier:
        log(f"Continuing the import that stopped ({earlier.get('at', '')}): what is in place stays.")
    _set_mark(p, "copy")
    staging = p.new_data / (DB_NAME + ".importing")
    for side in (staging, Path(f"{staging}-wal"), Path(f"{staging}-shm")):
        side.unlink(missing_ok=True)

    log(f"Copying the database from {p.old_db} (read only)...")
    with _read_only(p.old_db) as source:
        dest = sqlite3.connect(staging)
        try:
            source.backup(dest)
        finally:
            dest.close()
    check = sqlite3.connect(staging)
    try:
        if check.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ImportError_("The copied database does not pass SQLite's check; Curodav's own is untouched")
    finally:
        check.close()

    for source, dest_path, size in p.copies:
        log(f"{'Linking and copying' if p.media == 'link' else 'Copying'} {source} ({_human(size)})...")
        _copy(source, dest_path, link=p.media == "link", prefixes=_prefixes(p), gone=_gone(p))

    conn = sqlite3.connect(staging)
    try:
        changed = rewrite_paths(conn, p.paths)
        if _has_table(conn, "app_meta"):
            conn.execute("UPDATE app_meta SET value = '0' WHERE key = 'syncthing_on'")
            conn.execute("DELETE FROM app_meta WHERE key = 'curo_plugins'")  # worked out afresh from Curodav's module switches
            _drop_app_addresses(conn)
            if p.forced_modules:
                row = conn.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone()
                switched = {k for k in ((row[0] if row else "") or "").split(",") if k}
                conn.execute("INSERT INTO app_meta (key, value) VALUES ('modules_enabled', ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (",".join(sorted(switched | p.forced_modules)),))
        if _has_table(conn, "app_meta"):  # the differences-only backups wait to be started (restic_backup.WAITING_KEY)
            conn.execute("INSERT INTO app_meta (key, value) VALUES ('restic_waits', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                         (f"import {time.strftime('%Y-%m-%d')}",))
        if _has_table(conn, "push_subscriptions"):
            conn.execute("DELETE FROM push_subscriptions")
        conn.commit()
    finally:
        conn.close()
    log(f"{changed} value(s) that named Curodav's folders now name Curo's.")

    if target.exists():
        kept = target.with_name(f"{DB_NAME}.before-import-{time.strftime('%Y%m%d-%H%M%S')}")
        target.rename(kept)
        for side in ("-wal", "-shm"):
            Path(f"{target}{side}").unlink(missing_ok=True)
        log(f"Curo's earlier database is kept as {kept}")
    from . import plugin_db

    plugin_db.set_aside(target, "before-import", log)  # their rows belong to the database just set aside; the imported one fills new ones
    staging.replace(target)
    _set_mark(p, "migrations")
    return _finish(p, target, env_file, log)


def _finish(p: Plan, target: Path, env_file: Path | None, log) -> Path:
    log("Running Curo's migrations on the copy...")
    from . import db, plugins

    with db.connect(target) as live:
        plugins.load(live)  # the plugins follow what Curodav's modules showed
        on = sorted(plugins.on_keys())
    log("Plugins on: " + ", ".join(on))
    if env_file is not None:
        merge_env(env_file, p.env)
        log(f"Settings written to {env_file}")
    _mark(p).unlink(missing_ok=True)
    return target


def _say(text: str = "", err: bool = False) -> None:
    (sys.stderr if err else sys.stdout).write(text + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.curodav_import", description="Bring a Curodav server's data into Curo.")
    parser.add_argument("--from", dest="old", type=Path, default=Path("/srv/curodav"), help="where Curodav is installed")
    parser.add_argument("--data", type=Path, required=True, help="Curo's data folder (its database goes in as curo.sqlite)")
    parser.add_argument("--env", type=Path, default=None, help="Curo's .env, where Curodav's settings are added")
    parser.add_argument("--library", choices=("copy", "share", "skip"), default="copy")
    parser.add_argument("--library-to", type=Path, default=None)
    parser.add_argument("--media", choices=("copy", "link", "auto"), default="auto",
                        help="copy every file, hard-link big media files to Curodav's, or link only when a copy would not fit")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace", action="store_true", help="set Curo's database aside (renamed) and import anyway")
    parser.add_argument("--yes-big", action="store_true", help="write a real copy bigger than 20 GB or a quarter of the free space")
    parser.add_argument("--json", action="store_true", help="print the plan as JSON (for curo-ctl)")
    args = parser.parse_args(argv)
    try:
        p = plan(args.old, args.data, args.library, args.library_to, args.media)
        if args.json:
            _say(json.dumps({"bytes": p.remaining + p.old_db.stat().st_size, "free": _free(p.new_data), "media": p.media, "seconds": estimate(p),
                              "library": str(p.new_library or ""), "old_library": str(p.old_library or "")}))
            return 0
        _say("\n".join(describe(p)))
        if args.dry_run:
            _say("\nDry run: nothing was written.")
            return 0
        _say()
        run(p, args.env, args.replace, yes_big=args.yes_big)
        _say("\nDone. Curodav was only read; it keeps running as it was.")
        return 0
    except ImportError_ as exc:
        _say(f"Import stopped: {exc}", err=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
