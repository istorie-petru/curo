"""Brings a Curodav server's data into Curo, once: `curo-ctl import --from /srv/curodav` runs this (python -m src.curodav_import).

Curo never reads Curodav's folder by itself (config.py), so this is the only way data comes over. What it does, in order:

1. Reads Curodav's .env to find its database, files and book library. Nothing there is ever written: the database is opened
   read only and copied with SQLite's backup API, so a running Curodav is not disturbed and the copy is consistent.
2. Copies the data folder beside the database, leaving out what Curo dropped or must not share with a Curodav that keeps
   running: the backups (Curo makes its own), the Vault (`*.kdbx`), Captures (`apps/`), Pineart's pictures (`libraries/Art`,
   Pineart is its own app now), Curodav's own Syncthing (its keys are Curodav's device; two servers with one device id would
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
}
LEFT_BEHIND_INSIDE = {Path("libraries") / "Art": "Pineart's pictures; Pineart is its own app now"}
LEFT_BEHIND_SUFFIXES = (".kdbx", ".kdbx.lock", ".lock", "-wal", "-shm", "-journal")
# Settings that are about where Curodav lives, its own ports or its own choices: Curo has its own.
NOT_CARRIED = {"DB_PATH", "BACKUP_DIR", "FILES_DIR", "PHOTO_CACHE_DIR", "ENV_FILE", "PORT", "HOST", "AUTH_SECRET", "DEPLOY_MODE",
               "MODULES", "PLUGINS", "SERVICES_FILE", "MACHINE_SYNCTHING", "SYNCTHING_GUI_PORT", "SYNCTHING_PORT", "TEXIGN_DIR",
               "REPO_URL", "SKIP_AUTH"}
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

    @property
    def bytes(self) -> int:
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
    if path.is_symlink() or path.is_file():
        try:
            return path.lstat().st_size
        except OSError:
            return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def _left_behind(rel: Path) -> str | None:
    if len(rel.parts) == 1 and rel.parts[0] in LEFT_BEHIND:
        return LEFT_BEHIND[rel.parts[0]]
    if rel in LEFT_BEHIND_INSIDE:
        return LEFT_BEHIND_INSIDE[rel]
    if rel.name.endswith(LEFT_BEHIND_SUFFIXES):
        return "the Vault, which Curo dropped" if ".kdbx" in rel.name else "a lock or a database side file"
    return None


def plan(old_base: Path, new_data: Path, library_mode: str = "copy", new_library: Path | None = None) -> Plan:
    """What would come over from the Curodav installed in `old_base` (/srv/curodav), read only."""
    if library_mode not in {"copy", "share", "skip"}:
        raise ImportError_("--library is copy, share or skip")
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
        why = _left_behind(rel)
        if why:
            out.left.append((str(rel), why))
            continue
        if entry.is_dir() and not entry.is_symlink() and rel.parts[0] == "libraries":
            for inner in sorted(entry.iterdir()):
                why = _left_behind(inner.relative_to(old_data))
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

    out.paths[str(old_data.resolve())] = str(new_data.resolve() if new_data.exists() else new_data)
    if old_files:
        out.paths[str(old_files.resolve())] = str(new_data / "files")
    if old_library and new_library and new_library != old_library:
        out.paths[str(old_library.resolve())] = str(new_library)
    return out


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
    if pushes:
        lines.append(f"{pushes} phone push subscription(s) stay with Curodav; allow notifications on Curo's address to get Curo's.")
    need = db_size + p.bytes
    free = _free(p.new_data)
    lines.append("")
    lines.append(f"Needs {_human(need)}; {_human(free)} free where Curo keeps its data.")
    if need * 1.1 > free:
        lines.append("NOT ENOUGH ROOM: free some space, or run with --library=share so the books are not copied.")
    return lines


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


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


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir() and not source.is_symlink():
        shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True,
                        ignore=lambda folder, names: [n for n in names if n.endswith(LEFT_BEHIND_SUFFIXES)])
    else:
        shutil.copy2(source, target, follow_symlinks=False)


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


def run(p: Plan, env_file: Path | None, replace: bool = False, log=None) -> Path:
    """Does the import planned in `p`. Returns Curo's database."""
    log = log or _say
    target = p.new_data / DB_NAME
    if target.exists() and not replace and _holds_data(target):
        raise ImportError_(f"Curo already has a database at {target}; give --replace to set it aside and import anyway")
    if p.bytes + p.old_db.stat().st_size > _free(p.new_data):
        raise ImportError_("Not enough room for the copy; nothing was written")
    p.new_data.mkdir(parents=True, exist_ok=True)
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
        log(f"Copying {source} ({_human(size)})...")
        _copy(source, dest_path)

    conn = sqlite3.connect(staging)
    try:
        changed = rewrite_paths(conn, p.paths)
        if _has_table(conn, "app_meta"):
            conn.execute("UPDATE app_meta SET value = '0' WHERE key = 'syncthing_on'")
            conn.execute("DELETE FROM app_meta WHERE key = 'curo_plugins'")  # worked out afresh from Curodav's module switches
            if p.forced_modules:
                row = conn.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone()
                switched = {k for k in ((row[0] if row else "") or "").split(",") if k}
                conn.execute("INSERT INTO app_meta (key, value) VALUES ('modules_enabled', ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (",".join(sorted(switched | p.forced_modules)),))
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
    from . import curotrack_db

    track = curotrack_db.path_for(target)
    if track.exists():  # its rows belong to the database just set aside; the imported one fills a new one at its first start
        aside = track.with_name(f"{track.name}.before-import-{time.strftime('%Y%m%d-%H%M%S')}")
        track.rename(aside)
        for side in ("-wal", "-shm"):
            Path(f"{track}{side}").unlink(missing_ok=True)
        log(f"Curotrack's earlier database is kept as {aside}")
    staging.rename(target)

    log("Running Curo's migrations on the copy...")
    from . import db, plugins

    with db.connect(target) as live:
        plugins.load(live)  # the plugins follow what Curodav's modules showed
        on = sorted(plugins.on_keys())
    log("Plugins on: " + ", ".join(on))
    if env_file is not None:
        merge_env(env_file, p.env)
        log(f"Settings written to {env_file}")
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
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace", action="store_true", help="set Curo's database aside (renamed) and import anyway")
    parser.add_argument("--json", action="store_true", help="print the plan as JSON (for curo-ctl)")
    args = parser.parse_args(argv)
    try:
        p = plan(args.old, args.data, args.library, args.library_to)
        if args.json:
            _say(json.dumps({"bytes": p.bytes + p.old_db.stat().st_size, "free": _free(p.new_data),
                              "library": str(p.new_library or ""), "old_library": str(p.old_library or "")}))
            return 0
        _say("\n".join(describe(p)))
        if args.dry_run:
            _say("\nDry run: nothing was written.")
            return 0
        _say()
        run(p, args.env, args.replace)
        _say("\nDone. Curodav was only read; it keeps running as it was.")
        return 0
    except ImportError_ as exc:
        _say(f"Import stopped: {exc}", err=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
