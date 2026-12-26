"""Moving Curotrack's tables out of Curo's database into its own (migration 194), and back.

`move` runs inside migration 194, so it gets what every destructive migration gets: a copy of both databases first, and the whole
move in one transaction (Curo's file and Curotrack's are written together or not at all). Rows are copied, then checked table by
table (the same number, every row's key in Curotrack's file), and only then are the old tables dropped. While Curo's database still
holds a table, its rows are the truth: rows already in Curotrack's file (a move that an update rolled back) are replaced. Running it
twice does nothing more: a database without the old tables has nothing to move.

    python -m src.curotrack_move check  <curo.sqlite>          what would move, read only (`curo-ctl migrate check` tries the
                                                               whole update on a copy)
    python -m src.curotrack_move revert <curo.sqlite> --yes    puts the tables back into Curo's database for an older Curo;
                                                               Curo stopped first. This version moves them out again at its next start.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import curotrack_db
from .curotrack_db import SCHEMA, TABLES
from .log import get_logger

logger = get_logger(__name__)


class MoveError(RuntimeError):
    """The rows could not all be moved; nothing was dropped."""


def _tables_in(conn: sqlite3.Connection, schema: str) -> set[str]:
    return {r[0] for r in conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table'")}


def _columns(conn: sqlite3.Connection, schema: str, table: str) -> list[tuple[str, int]]:
    """(name, place in the primary key) of each column."""
    return [(r[1], r[5]) for r in conn.execute(f"PRAGMA {schema}.table_info({table})")]


def _count(conn: sqlite3.Connection, schema: str, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {schema}.{table}").fetchone()[0]


def waiting(conn: sqlite3.Connection, schema: str = "main") -> dict[str, int]:
    """Curotrack's tables still in Curo's database, with their rows: {table: rows}."""
    here = _tables_in(conn, schema)
    return {t: _count(conn, schema, t) for t in TABLES if t in here}


def waiting_in(path: Path) -> dict[str, int]:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return waiting(conn)
    finally:
        conn.close()


def _copy(conn: sqlite3.Connection, table: str, source: str, target: str) -> None:
    """Copies one table's rows from schema `source` to `target`, then checks that every row's key arrived."""
    have = _columns(conn, source, table)
    there = {name for name, _ in _columns(conn, target, table)}
    lost = [name for name, _ in have if name not in there]
    if lost:
        filled = [c for c in lost if conn.execute(f"SELECT 1 FROM {source}.{table} WHERE {c} IS NOT NULL AND {c} != '' LIMIT 1").fetchone()]
        if filled:
            raise MoveError(f"{table} has columns Curotrack's database does not know ({', '.join(filled)}); nothing was moved")
    names = [name for name, _ in have if name in there]
    if table == "citations":  # the search index points at an entry's rowid
        names = ["rowid", *names]
    cols = ", ".join(names)
    conn.execute(f"DELETE FROM {target}.{table}")  # what the source holds is the truth; rows there are a move that was rolled back
    conn.execute(f"INSERT INTO {target}.{table} ({cols}) SELECT {cols} FROM {source}.{table}")
    key = [name for name, place in sorted(have, key=lambda c: c[1]) if place and name in there]
    missing = abs(_count(conn, source, table) - _count(conn, target, table))
    if key and not missing:
        k = ", ".join(key)
        missing = conn.execute(f"SELECT count(*) FROM (SELECT {k} FROM {source}.{table} EXCEPT SELECT {k} FROM {target}.{table})").fetchone()[0]
    if missing:
        raise MoveError(f"{missing} row(s) of {table} did not reach {target}; nothing was dropped")


def move(conn: sqlite3.Connection) -> dict[str, int]:
    """Moves every Curotrack table still in Curo's database into Curotrack's and drops the old ones. Returns {table: rows moved}."""
    if not curotrack_db.attached(conn):
        raise MoveError("Curotrack's database is not open beside Curo's")
    found = waiting(conn)
    for table in found:
        _copy(conn, table, "main", SCHEMA)
    if found:
        curotrack_db.fill_search(conn)
    for table in reversed([t for t in TABLES if t in found]):
        conn.execute(f"DROP TABLE main.{table}")
    conn.execute("DROP TABLE IF EXISTS main.citations_fts")
    if "sqlite_sequence" in _tables_in(conn, "main"):
        conn.execute("DELETE FROM main.sqlite_sequence WHERE name IN (%s)" % ",".join("?" * len(TABLES)), TABLES)
    if any(found.values()):
        logger.info("Curotrack's tables moved to its own database: %s", ", ".join(f"{t} {n}" for t, n in found.items()))
    return found


# ---------------------------------------------------------------- check and revert, from the command line


def check(db_path: Path) -> str:
    """What migration 194 would move, read only."""
    lines = []
    found = waiting_in(db_path)
    target = curotrack_db.path_for(db_path)
    if not found:
        lines.append("Curo's database holds none of Curotrack's tables: nothing to move.")
    else:
        lines.append(f"Would move {sum(found.values())} row(s) in {len(found)} table(s) to {target}:")
        lines += [f"  {table:26} {rows}" for table, rows in found.items()]
        lines.append("Then those tables are dropped from Curo's database. Curo's database is copied first (curo.sqlite.before-migration-0194-*).")
    if target.exists():
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
        try:
            there = {t: n for t, n in waiting(conn).items() if n}
        finally:
            conn.close()
        lines.append(f"{target} holds {sum(there.values())} row(s) already" + (" (left by a move that was rolled back): Curo's rows replace them." if there else "."))
    free = shutil.disk_usage(db_path.parent).free
    lines.append(f"Free space: {free // 1_000_000} MB; Curo's database is {db_path.stat().st_size // 1_000_000} MB.")
    return "\n".join(lines)


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _snapshot(path: Path, why: str) -> Path:
    target = path.with_name(f"{path.name}.before-{why}-{_stamp()}")
    source, copy = sqlite3.connect(path), sqlite3.connect(target)
    try:
        source.backup(copy)
    finally:
        copy.close()
        source.close()
    target.chmod(0o600)
    return target


def _main_sql(sql: str) -> str:
    """A CREATE statement from Curotrack's file, made to land in Curo's database."""
    return re.sub(r"^CREATE (UNIQUE INDEX|INDEX|VIRTUAL TABLE|TABLE|TRIGGER) (IF NOT EXISTS )?", r"CREATE \1 IF NOT EXISTS main.", sql.strip())


def fold_in(conn: sqlite3.Connection) -> dict[str, int]:
    """Writes Curotrack's tables (attached as `track`) into the connection's main database the way Curodav kept them, and forgets
    migration 194 there, so the next start of Curo moves them out again. Used by revert and by the automatic backups, whose one
    file then holds everything (an older Curo, or a restore, reads it as it reads a database brought over from Curodav)."""
    from .migrations import CUROTRACK_MOVED

    found = waiting(conn, SCHEMA)
    made = conn.execute(f"SELECT type, name, tbl_name, sql FROM {SCHEMA}.sqlite_master WHERE sql IS NOT NULL").fetchall()
    mine = set(TABLES) | {"citations_fts"}
    order = {"table": 0, "index": 1, "trigger": 2}
    for _kind, name, table, sql in sorted(made, key=lambda r: order.get(r[0], 3)):
        if table in mine and not name.startswith("citations_fts_"):
            conn.execute(_main_sql(sql))
    for table in found:
        _copy(conn, table, SCHEMA, "main")
    curotrack_db.fill_search(conn, "main")
    if "schema_migrations" in _tables_in(conn, "main"):
        conn.execute("DELETE FROM main.schema_migrations WHERE number = ?", (CUROTRACK_MOVED,))
    return found


def revert(db_path: Path) -> dict[str, int]:
    """Puts Curotrack's tables back into Curo's database (for an older Curo) and sets Curotrack's file aside. Curo must be stopped."""
    track = curotrack_db.path_for(db_path)
    if not track.exists():
        raise MoveError(f"{track} does not exist: nothing to put back")
    kept = [_snapshot(db_path, "curotrack-revert"), _snapshot(track, "curotrack-revert")]
    conn = sqlite3.connect(db_path, isolation_level=None)
    try:
        conn.execute(f"ATTACH DATABASE ? AS {SCHEMA}", (str(track),))
        conn.execute("BEGIN IMMEDIATE")
        found = fold_in(conn)
        conn.execute("COMMIT")
        conn.execute(f"PRAGMA {SCHEMA}.wal_checkpoint(TRUNCATE)")
        conn.execute(f"DETACH DATABASE {SCHEMA}")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    aside = track.with_name(f"{track.name}.reverted-{_stamp()}")
    track.rename(aside)
    for side in ("-wal", "-shm"):
        Path(str(track) + side).unlink(missing_ok=True)
    logger.info("Curotrack's tables put back into %s (copies: %s); its own file set aside as %s", db_path, ", ".join(map(str, kept)), aside)
    return found


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] not in ("check", "revert"):
        sys.stderr.write(__doc__.split("\n\n", 2)[2])
        return 2
    path = Path(argv[1])
    if not path.exists():
        sys.stderr.write(f"{path} does not exist\n")
        return 2
    try:
        if argv[0] == "check":
            sys.stdout.write(check(path) + "\n")
        else:
            if "--yes" not in argv:
                sys.stderr.write("revert writes to Curo's database: stop Curo, then run it again with --yes\n")
                return 2
            back = revert(path)
            sys.stdout.write(f"Put back {sum(back.values())} row(s) in {len(back)} table(s). Curotrack's own file was set aside.\n")
    except (MoveError, sqlite3.Error) as exc:
        sys.stderr.write(f"Failed: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
