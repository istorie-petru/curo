"""The plugins' own databases from the command line: what would move, moving now, and the way back (plugin_db).

    python -m src.plugin_move check  <curo.sqlite> [--plugin KEY]         read only: what is where, then the move tried on a copy
    python -m src.plugin_move move   <curo.sqlite> [--plugin KEY] --yes   moves now what the next start would (Curo stopped first)
    python -m src.plugin_move revert <curo.sqlite> [--plugin KEY] --yes   puts the tables back into Curo's database for an older Curo;
                                                                         Curo stopped first. This version moves them out again at its
                                                                         next start.

Without --plugin it is every plugin that keeps a database of its own. On the server: `sudo curo-ctl plugins move --check [KEY]`,
`sudo curo-ctl plugins move [KEY]` and `sudo curo-ctl plugins move --revert [KEY]`.
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

from . import plugin_db


def _chosen(key: str | None) -> list[plugin_db.PluginDB]:
    return [plugin_db.by_key(key)] if key else plugin_db.specs()


def trial(db_path: Path) -> dict[str, dict[str, int]]:
    """The whole start (Curo's migrations, the modules', the plugins' moves) on a throw-away copy of the database and the plugins'
    files; the real ones are only read. Returns what each plugin's file holds afterwards, and raises when the start fails."""
    from . import db, migrations

    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / db_path.name
        migrations._copy_read_only(db_path, copy)
        plugin_db.copy_beside(db_path, copy)
        with db.connect(copy) as conn:
            held = {spec.key: plugin_db.waiting(spec, conn, spec.alias) for spec in plugin_db.specs() if plugin_db.attached(spec, conn)}
            left = {spec.key: plugin_db.waiting(spec, conn) for spec in plugin_db.specs()}
    for key, tables in left.items():
        if tables:
            raise plugin_db.PluginDBError(f"on the copy, {key}'s tables stayed in Curodesk's database: {', '.join(tables)}")
    return held


def check(db_path: Path, key: str | None = None) -> str:
    lines = [plugin_db.check(spec, db_path) for spec in _chosen(key)]
    try:
        held = trial(db_path)
    except Exception as exc:  # the report says what failed; nothing real was written
        lines.append(f"Tried on a copy: the start FAILED: {exc}")
    else:
        wanted = {s.key for s in _chosen(key)}
        lines.append("Tried on a copy: the start moved everything; each plugin's file would then hold " +
                     "; ".join(f"{k} {sum(t.values())} row(s)" for k, t in held.items() if k in wanted) + ".")
    lines.append(plugin_db.free_space(db_path))
    return "\n".join(lines)


def move_now(db_path: Path, key: str | None = None) -> dict[str, dict[str, int]]:
    """What a start does, now: Curo's database opened once, which runs every migration and moves what waits."""
    from . import db

    with db.connect(db_path) as conn:
        left = {spec.key: plugin_db.waiting(spec, conn) for spec in _chosen(key)}
        held = {spec.key: plugin_db.waiting(spec, conn, spec.alias) for spec in _chosen(key)}
    stuck = {k: t for k, t in left.items() if t}
    if stuck:
        raise plugin_db.PluginDBError("these stayed in Curodesk's database (the log says why): " +
                                      "; ".join(f"{k}: {', '.join(t)}" for k, t in stuck.items()))
    return held


def revert(db_path: Path, key: str | None = None) -> dict[str, dict[str, int]]:
    back = {}
    for spec in _chosen(key):
        if plugin_db.path_for(spec, db_path).exists():
            back[spec.key] = plugin_db.revert(spec, db_path)
    return back


def _args(argv: list[str]) -> tuple[str, Path, str | None, bool] | None:
    rest = list(argv)
    key = None
    if "--plugin" in rest:
        at = rest.index("--plugin")
        if at + 1 >= len(rest):
            return None
        key = rest[at + 1]
        del rest[at:at + 2]
        if key in ("", "all"):
            key = None
    yes = "--yes" in rest
    rest = [a for a in rest if a != "--yes"]
    if len(rest) != 2 or rest[0] not in ("check", "move", "revert"):
        return None
    return rest[0], Path(rest[1]), key, yes


def main(argv: list[str]) -> int:
    parsed = _args(argv)
    if parsed is None:
        sys.stderr.write(__doc__.split("\n\n", 2)[1] + "\n")
        return 2
    command, path, key, yes = parsed
    if not path.exists():
        sys.stderr.write(f"{path} does not exist\n")
        return 2
    try:
        if command == "check":
            sys.stdout.write(check(path, key) + "\n")
            return 0
        if not yes:
            sys.stderr.write(f"{command} writes to Curodesk's database: stop Curodesk, then run it again with --yes\n")
            return 2
        if command == "move":
            held = move_now(path, key)
            sys.stdout.write("".join(f"{k}: its own database holds {sum(t.values())} row(s) in {len(t)} table(s).\n" for k, t in held.items()))
        else:
            back = revert(path, key)
            if not back:
                sys.stdout.write("No plugin database to put back.\n")
            for k, t in back.items():
                sys.stdout.write(f"{k}: put back {sum(t.values())} row(s) in {len(t)} table(s); its own file was set aside.\n")
    except (plugin_db.PluginDBError, sqlite3.Error) as exc:
        sys.stderr.write(f"Failed: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
