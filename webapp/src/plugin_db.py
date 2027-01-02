"""One database per plugin: `plugins/<key>/<key>.sqlite` beside Curo's, its own migration series from 1, attached to every connection.

A plugin that owns tables describes them once (`PluginDB`) and registers it here. Everything else is shared, so no plugin copies it:

- the file and its series: `path_for`, `migrate`, `ensure`; a database that knows a number this code does not is refused;
- the attachment: every connection Curo opens attaches the file under the plugin's schema name (plugin_databases), so SQL that names
  one of its tables without a schema finds it there once Curo's own copy is gone, and a query may join it with Curo's tables;
- the move out of Curo's database: rows copied, then checked table by table (the same number of rows and every row's content, compared
  column by column with EXCEPT), and only then are the old tables dropped. While Curo's database holds a table its rows are the truth:
  rows already in the plugin's file (a move that was rolled back) are replaced. Moving twice does nothing more;
- the way back (`revert`), a read-only look first (`check`), and `fold_in`, which writes a plugin's tables into one database file the way
  Curodav kept them (the automatic backups, so one backup file still holds everything).

Curotrack moves in Curo's migration 194 (its `moved_by`). The other plugins move at the end of a start, after the modules' own
migrations (which made their tables in Curo's database): `move_waiting`. Each move is two transactions, each writing one file: the rows go
into the plugin's file and are checked, then, holding Curo's write lock, they are checked again and the old tables are dropped. A crash
between the two leaves Curo's tables in place, and the next start moves them again. Curo's database and the plugin's file are copied first
(`<file>.before-plugin-move-<time>`) when there is anything to move.

A plugin's tables are its own from then on: a schema change is a new migration in its series, never one of Curo's or a module's (those
run with names that land in Curo's database). A plugin that is off keeps its file, attached as before: off hides pages, not data.
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import plugin_databases
from .log import get_logger

logger = get_logger(__name__)

Migration = tuple[int, str, Callable[[sqlite3.Connection], None]]
_FTS_PARTS = ("_config", "_content", "_data", "_docsize", "_idx")


class PluginDBError(RuntimeError):
    """A plugin's database could not be opened, migrated or filled; nothing was dropped."""


@dataclass(frozen=True)
class PluginDB:
    key: str  # the plugin's key: its file is plugins/<key>/<key>.sqlite
    title: str  # its name in messages
    tables: tuple[str, ...]  # the tables that move, in the order rows move (what others hang on first)
    migrations: tuple[Migration, ...]
    schema: str = ""  # the name it is attached under; the key unless given (Curotrack keeps "track")
    rebuilt: tuple[str, ...] = ()  # tables its migrations make that are filled again rather than moved (a search index)
    after_copy: Callable[[sqlite3.Connection, str], None] | None = None  # fills `rebuilt` in the schema given, once rows arrived
    moved_by: int | None = None  # the Curo migration that moves it (Curotrack: 194); None: moved at the end of a start
    joined: tuple[str, ...] = ()  # tables of `tables` it took from Curo's database after its first move; each moves once, by itself
    _ready: set = field(default_factory=set, compare=False, repr=False)

    @property
    def alias(self) -> str:
        return self.schema or self.key

    @property
    def series_table(self) -> str:
        return f"{self.key}_migrations"

    @property
    def marker(self) -> str:
        """The app_meta key that says Curo's database gave this plugin its tables (for a plugin with no `moved_by`)."""
        return f"plugin_db_moved:{self.key}"


SPECS: dict[str, PluginDB] = {}
_lock = threading.Lock()


def register(spec: PluginDB) -> PluginDB:
    SPECS[spec.key] = spec
    plugin_databases.register(spec.alias, lambda conn, main_db: attach(spec, conn, main_db))
    return spec


def specs() -> list[PluginDB]:
    plugin_databases._load()
    return list(SPECS.values())


def by_key(key: str) -> PluginDB:
    found = {s.key: s for s in specs()}
    if key not in found:
        raise PluginDBError(f"No plugin keeps a database of its own under '{key}' (there are: {', '.join(sorted(found))})")
    return found[key]


# ---------------------------------------------------------------- the file and its series


def path_for(spec: PluginDB, main_db: Path | str) -> Path:
    """Where the plugin's database sits for Curo's database `main_db`: plugins/<key>/<key>.sqlite in the same data folder. A database
    by another name (a copy, a test's) gets its own beside it, so two databases in one folder never share one."""
    main_db = Path(main_db)
    name = f"{spec.key}.sqlite" if main_db.stem == "curo" else f"{spec.key}.{main_db.stem}.sqlite"
    return main_db.parent / "plugins" / spec.key / name


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def applied(spec: PluginDB, conn: sqlite3.Connection) -> set[int]:
    conn.execute(f"CREATE TABLE IF NOT EXISTS {spec.series_table} (number INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
    return {r[0] for r in conn.execute(f"SELECT number FROM {spec.series_table}")}


def migrate(spec: PluginDB, path: Path) -> list[int]:
    """Brings the file at `path` up to date on a connection to it alone (a CREATE there can never land in Curo's database) and returns
    the numbers applied."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 5000")
        have = applied(spec, conn)
        conn.commit()
        ahead = sorted(have - {m[0] for m in spec.migrations})
        if ahead:
            raise PluginDBError(f"{spec.title}'s database was migrated by a newer release (migrations {', '.join(map(str, ahead))})")
        done = []
        for number, name, apply in spec.migrations:
            if number in have:
                continue
            try:
                apply(conn)  # executescript commits what came before and runs its own statements
                conn.execute(f"INSERT INTO {spec.series_table} (number, name, applied_at) VALUES (?, ?, ?)", (number, name, _now()))
                conn.commit()
            except Exception as exc:
                conn.rollback()
                raise PluginDBError(f"{spec.title} migration {number} ({name}) failed: {exc}") from exc
            done.append(number)
        if done:
            logger.info("%s's database %s: migrations %s applied", spec.title, path, ", ".join(map(str, done)))
        return done
    finally:
        conn.close()


def ensure(spec: PluginDB, main_db: Path | str) -> Path:
    """The plugin's database for `main_db`, made and migrated once per process (again when the file is replaced)."""
    path = path_for(spec, main_db)
    try:
        key = (str(path), path.stat().st_ino)
    except OSError:
        key = None
    if key is not None and key in spec._ready:
        return path
    with _lock:
        migrate(spec, path)
        spec._ready.add((str(path), path.stat().st_ino))
    return path


def attached(spec: PluginDB, conn: sqlite3.Connection) -> bool:
    return any(r[1] == spec.alias for r in conn.execute("PRAGMA database_list"))


def holds(spec: PluginDB, conn: sqlite3.Connection, table: str) -> bool:
    """True when the table is the plugin's own already (its file is attached and has it)."""
    return attached(spec, conn) and bool(conn.execute("SELECT 1 FROM pragma_table_list WHERE schema = ? AND type = 'table' AND name = ?", (spec.alias, table)).fetchone())


def attach(spec: PluginDB, conn: sqlite3.Connection, main_db: Path | str) -> None:
    """Once per connection: the file's WAL mode is stored in it; its sync level is not, so it is set to NORMAL here as Curo's own
    (safe under WAL, and a commit skips an fsync per plugin database; Curo 7 gaps, pick 5). Connections are kept open (db.kept), so
    this runs once per kept connection, not per request."""
    done = getattr(conn, "_plugin_dbs", None)
    if done is not None and spec.alias in done:
        return
    path = ensure(spec, main_db)
    try:
        conn.execute(f"ATTACH DATABASE ? AS {spec.alias}", (str(path),))
    except sqlite3.OperationalError:
        if not attached(spec, conn):  # "database ... is already in use" is the only failure that is fine
            raise
    conn.execute(f"PRAGMA {spec.alias}.synchronous = NORMAL")
    try:
        if done is None:
            conn._plugin_dbs = done = set()
        done.add(spec.alias)
    except AttributeError:  # a plain sqlite3 connection takes no attributes: attached() asks next time
        pass


def owned(conn: sqlite3.Connection, table: str) -> bool:
    """True when a plugin's file attached to this connection has `table` and Curo's database does not: code that makes a table with
    CREATE ... IF NOT EXISTS leaves it alone then, since that CREATE would make an empty one in Curo's database in front of it."""
    if conn.execute("SELECT 1 FROM pragma_table_list WHERE schema = 'main' AND type = 'table' AND name = ?", (table,)).fetchone():
        return False
    return any(holds(spec, conn, table) for spec in SPECS.values() if table in spec.tables)


# ---------------------------------------------------------------- what is where


def _tables_in(conn: sqlite3.Connection, schema: str) -> set[str]:
    return {r[0] for r in conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table'")}


def _columns(conn: sqlite3.Connection, schema: str, table: str) -> list[tuple[str, str, int]]:
    """(name, type, place in the primary key) of each column."""
    return [(r[1], (r[2] or "").upper(), r[5]) for r in conn.execute(f"PRAGMA {schema}.table_info({table})")]


def _count(conn: sqlite3.Connection, schema: str, table: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {schema}.{table}").fetchone()[0]


def waiting(spec: PluginDB, conn: sqlite3.Connection, schema: str = "main") -> dict[str, int]:
    """The plugin's tables in `schema` (Curo's database unless named), with their rows: {table: rows}."""
    here = _tables_in(conn, schema)
    return {t: _count(conn, schema, t) for t in spec.tables if t in here}


def _read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def waiting_in(spec: PluginDB, path: Path) -> dict[str, int]:
    conn = _read_only(path)
    try:
        return waiting(spec, conn)
    finally:
        conn.close()


def is_moved(spec: PluginDB, conn: sqlite3.Connection) -> bool:
    if spec.moved_by is not None:
        from .migrations import applied_numbers

        return spec.moved_by in applied_numbers(conn)
    return bool(conn.execute("SELECT 1 FROM main.app_meta WHERE key = ?", (spec.marker,)).fetchone())


def _mark(spec: PluginDB, conn: sqlite3.Connection) -> None:
    conn.execute("INSERT OR REPLACE INTO main.app_meta (key, value) VALUES (?, ?)", (spec.marker, _now()))


def _forget(spec: PluginDB, conn: sqlite3.Connection, schema: str = "main") -> None:
    """The database in `schema` no longer counts as moved, so the next start of Curo moves the tables out again."""
    here = _tables_in(conn, schema)
    if spec.moved_by is not None:
        if "schema_migrations" in here:
            conn.execute(f"DELETE FROM {schema}.schema_migrations WHERE number = ?", (spec.moved_by,))
    elif "app_meta" in here:
        conn.execute(f"DELETE FROM {schema}.app_meta WHERE key = ? OR key LIKE ?", (spec.marker, spec.marker + ":%"))


# ---------------------------------------------------------------- copying and checking


def _rowid_kept(conn: sqlite3.Connection, schema: str, table: str, columns: list[tuple[str, str, int]]) -> bool:
    """A table whose rows are found by rowid (a search index points at it) keeps each row's rowid, unless a column is the rowid."""
    if sum(1 for c in columns if c[2]) == 1 and any(c[2] and c[1] == "INTEGER" for c in columns):
        return False
    sql = conn.execute(f"SELECT sql FROM {schema}.sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
    return not (sql and re.search(r"WITHOUT\s+ROWID\s*$", sql[0].strip().rstrip(";"), re.I))


def _differences(conn: sqlite3.Connection, table: str, source: str, target: str, cols: str) -> int:
    """How many rows of `source` are not in `target`, compared on every column: a count and a checksum in one."""
    return conn.execute(f"SELECT count(*) FROM (SELECT {cols} FROM {source}.{table} EXCEPT SELECT {cols} FROM {target}.{table})").fetchone()[0]


def _shared_columns(conn: sqlite3.Connection, spec: PluginDB, table: str, source: str, target: str) -> list[str]:
    have = _columns(conn, source, table)
    there = {c[0] for c in _columns(conn, target, table)}
    lost = [c[0] for c in have if c[0] not in there]
    filled = [c for c in lost if conn.execute(f"SELECT 1 FROM {source}.{table} WHERE {c} IS NOT NULL AND {c} != '' LIMIT 1").fetchone()]
    if filled:
        raise PluginDBError(f"{table} has columns {spec.title}'s database does not know ({', '.join(filled)}); nothing was moved")
    names = [c[0] for c in have if c[0] in there]
    return ["rowid", *names] if _rowid_kept(conn, source, table, have) else names


def verify(conn: sqlite3.Connection, spec: PluginDB, table: str, source: str, target: str) -> None:
    """Raises unless `target` holds exactly the rows of `source`: the same number, and every row's content found there."""
    cols = ", ".join(_shared_columns(conn, spec, table, source, target))
    missing = abs(_count(conn, source, table) - _count(conn, target, table)) or _differences(conn, table, source, target, cols)
    if missing:
        raise PluginDBError(f"{missing} row(s) of {table} did not reach {target}; nothing was dropped")


def copy_table(conn: sqlite3.Connection, spec: PluginDB, table: str, source: str, target: str) -> None:
    """Copies one table's rows from schema `source` to `target` (what `target` held is replaced), then checks them."""
    cols = ", ".join(_shared_columns(conn, spec, table, source, target))
    conn.execute(f"DELETE FROM {target}.{table}")
    conn.execute(f"INSERT INTO {target}.{table} ({cols}) SELECT {cols} FROM {source}.{table}")
    if "sqlite_sequence" in _tables_in(conn, source) and "sqlite_sequence" in _tables_in(conn, target):  # a deleted number stays used
        seq = conn.execute(f"SELECT seq FROM {source}.sqlite_sequence WHERE name = ?", (table,)).fetchone()
        if seq:
            conn.execute(f"UPDATE {target}.sqlite_sequence SET seq = max(seq, ?) WHERE name = ?", (seq[0], table))
    verify(conn, spec, table, source, target)


def _drop(conn: sqlite3.Connection, spec: PluginDB, found: dict[str, int]) -> None:
    for table in reversed([t for t in spec.tables if t in found]):
        conn.execute(f"DROP TABLE main.{table}")
    for table in spec.rebuilt:
        conn.execute(f"DROP TABLE IF EXISTS main.{table}")
    if "sqlite_sequence" in _tables_in(conn, "main"):
        conn.execute("DELETE FROM main.sqlite_sequence WHERE name IN (%s)" % ",".join("?" * len(spec.tables)), spec.tables)


def move(spec: PluginDB, conn: sqlite3.Connection) -> dict[str, int]:
    """Moves every table of the plugin still in Curo's database into its file and drops the old ones, in the caller's transaction (a
    Curo migration's). Returns {table: rows moved}."""
    if not attached(spec, conn):
        raise PluginDBError(f"{spec.title}'s database is not open beside Curodesk's")
    found = waiting(spec, conn)
    for table in found:
        copy_table(conn, spec, table, "main", spec.alias)
    if found and spec.after_copy:
        spec.after_copy(conn, spec.alias)
    _drop(conn, spec, found)
    if any(found.values()):
        logger.info("%s's tables moved to its own database: %s", spec.title, ", ".join(f"{t} {n}" for t, n in found.items()))
    return found


# ---------------------------------------------------------------- the move at the end of a start


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _snapshot_schema(conn: sqlite3.Connection, schema: str, path: Path, why: str, stamp: str) -> Path:
    target = path.with_name(f"{path.name}.before-{why}-{stamp}")
    copy = sqlite3.connect(target)
    try:
        conn.backup(copy, name=schema)
    finally:
        copy.close()
    target.chmod(0o600)
    return target


def _main_file(conn: sqlite3.Connection) -> Path | None:
    row = conn.execute("PRAGMA database_list").fetchone()
    return Path(row[2]) if row and row[2] else None


def _move_in_two_steps(spec: PluginDB, conn: sqlite3.Connection, only: set[str] | None = None) -> dict[str, int]:
    """The rows go into the plugin's file and are checked (that transaction writes only that file); then, holding Curo's write lock,
    they are checked again and Curo's tables dropped (that one writes only Curo's file). Rows written in between start it again.
    `only`: just these tables, ones the plugin joined after its first move."""
    def found_now() -> dict[str, int]:
        return {t: n for t, n in waiting(spec, conn).items() if only is None or t in only}

    for _attempt in range(3):
        conn.execute("BEGIN IMMEDIATE")
        try:
            found = found_now()
            for table in found:
                copy_table(conn, spec, table, "main", spec.alias)
            if found and spec.after_copy:
                spec.after_copy(conn, spec.alias)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        conn.execute("BEGIN IMMEDIATE")
        try:
            if found_now() != found:
                conn.execute("ROLLBACK")
                continue
            for table in found:
                verify(conn, spec, table, "main", spec.alias)
            _drop(conn, spec, found)
            if only is None:
                _mark(spec, conn)
            for table in (spec.joined if only is None else found):
                conn.execute("INSERT OR REPLACE INTO main.app_meta (key, value) VALUES (?, ?)", (_table_marker(spec, table), _now()))
            conn.execute("COMMIT")
            return found
        except PluginDBError:
            conn.execute("ROLLBACK")
            continue
        except Exception:
            conn.execute("ROLLBACK")
            raise
    raise PluginDBError(f"{spec.title}'s rows kept changing while they moved; nothing was dropped")


def _strays(spec: PluginDB, conn: sqlite3.Connection, found: dict[str, int]) -> None:
    """Tables made again in Curo's database after the move (a CREATE ... IF NOT EXISTS that ran without the plugin's file): empty ones
    are dropped, so the plugin's are found again; one with rows is left for a person to look at."""
    full = {t: n for t, n in found.items() if n}
    with conn:
        for table in found:
            if table not in full:
                conn.execute(f"DROP TABLE main.{table}")
    if full:
        logger.error("Curodesk's database holds %s's tables again, with rows, after they moved to %s's own database: %s. They hide that "
                     "database's rows until a person looks (`curo-ctl plugins check %s`).", spec.title, spec.title,
                     ", ".join(f"{t} {n}" for t, n in full.items()), spec.key)
    else:
        logger.warning("Empty copies of %s's tables were made in Curodesk's database again and were dropped: %s", spec.title, ", ".join(found))


def move_waiting(conn: sqlite3.Connection) -> dict[str, dict[str, int]]:
    """Moves the tables of every plugin that moves at the end of a start and still has tables in Curo's database. Run by
    init_schema after the modules' migrations; a plugin whose move fails is logged and keeps its tables in Curo's database (they
    are found there, so nothing is lost), the others move. Returns {plugin: {table: rows}}."""
    if conn.in_transaction:
        conn.commit()
    todo: list[tuple[PluginDB, dict[str, int]]] = []
    for spec in specs():
        if spec.moved_by is not None or not attached(spec, conn):
            continue
        found = waiting(spec, conn)
        if not found:
            if not is_moved(spec, conn):
                with conn:
                    _mark(spec, conn)
            continue
        if is_moved(spec, conn):
            joining = {t for t in found if t in spec.joined and not _table_moved(spec, conn, t)}
            if joining:
                todo.append((spec, {t: found[t] for t in joining}))
            strays = {t: n for t, n in found.items() if t not in joining}
            if strays:
                _strays(spec, conn, strays)
            continue
        todo.append((spec, found))
    if not todo:
        return {}
    main = _main_file(conn)
    from . import migrations

    # a fresh install moves only the defaults it just made: nothing to keep a copy of (QA-3)
    if main is not None and main.exists() and not migrations.new_install() and any(n for _, found in todo for n in found.values()):
        stamp = _stamp()
        kept = [_snapshot_schema(conn, "main", main, "plugin-move", stamp)]
        for spec, _found in todo:
            kept.append(_snapshot_schema(conn, spec.alias, path_for(spec, main), "plugin-move", stamp))
        logger.info("Copies before the plugins' tables move out: %s", ", ".join(map(str, kept)))
    moved: dict[str, dict[str, int]] = {}
    for spec, found in todo:
        try:
            moved[spec.key] = _move_in_two_steps(spec, conn, set(found) if is_moved(spec, conn) else None)
        except (PluginDBError, sqlite3.Error) as exc:
            logger.error("%s's tables stay in Curodesk's database for now: %s", spec.title, exc)
            continue
        if any(moved[spec.key].values()):
            logger.info("%s's tables moved to its own database: %s", spec.title, ", ".join(f"{t} {n}" for t, n in moved[spec.key].items()))
    return moved


def _table_marker(spec: PluginDB, table: str) -> str:
    return f"{spec.marker}:{table}"


def _table_moved(spec: PluginDB, conn: sqlite3.Connection, table: str) -> bool:
    return bool(conn.execute("SELECT 1 FROM main.app_meta WHERE key = ?", (_table_marker(spec, table),)).fetchone())


def elsewhere(spec: PluginDB, conn: sqlite3.Connection) -> dict[str, tuple[PluginDB, int]]:
    """The plugin's tables that another plugin's attached file still holds though that plugin gave them up (book_annotations, made
    by Curotrack's migration 1, belongs to Curodemic): {table: (that plugin, rows)}."""
    found = {}
    for other in SPECS.values():
        if other is spec or not attached(other, conn):
            continue
        here = _tables_in(conn, other.alias)
        for table in spec.tables:
            if table in here and table not in other.tables:
                try:
                    found[table] = (other, _count(conn, other.alias, table))
                except sqlite3.OperationalError:
                    if table in _tables_in(conn, other.alias):
                        raise
                    # another connection of this start moved it between the two reads (seen in CI: "no such table:
                    # track.book_annotations" at a test's setup); nothing is left to move
    return found


def _move_between(spec: PluginDB, conn: sqlite3.Connection, table: str, other: PluginDB) -> int:
    """One table from another plugin's file into this one's, in two transactions that each write one file: the rows (the other file's
    are the truth until it lets the table go), then the other file drops it. An empty table there is only dropped, never copied over
    rows here; one with rows after the move happened is logged and left."""
    done = bool(conn.execute("SELECT 1 FROM main.app_meta WHERE key = ?", (_table_marker(spec, table),)).fetchone())
    rows = _count(conn, other.alias, table)
    if done and rows:
        logger.error("%s's file holds %s again, with %d row(s), after it moved to %s's own database; left for a person to look at",
                     other.title, table, rows, spec.title)
        return 0
    copying = bool(rows) and not done  # an empty table there never replaces rows here (a new file's migration made it)
    if copying:
        conn.execute("BEGIN IMMEDIATE")
        try:
            copy_table(conn, spec, table, other.alias, spec.alias)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    conn.execute("BEGIN IMMEDIATE")
    try:
        if copying:
            verify(conn, spec, table, other.alias, spec.alias)
        conn.execute(f"DROP TABLE {other.alias}.{table}")
        conn.execute("INSERT OR REPLACE INTO main.app_meta (key, value) VALUES (?, ?)", (_table_marker(spec, table), _now()))
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    if rows:
        logger.info("%s moved from %s's database to %s's: %d row(s)", table, other.title, spec.title, rows)
    return rows


def move_between(conn: sqlite3.Connection) -> dict[str, int]:
    """Every table that changed plugin, moved into its new plugin's file. Run at the end of a start, after move_waiting."""
    if conn.in_transaction:
        conn.commit()
    moved = {}
    for spec in specs():
        if not attached(spec, conn):
            continue
        for table, (other, _rows) in elsewhere(spec, conn).items():
            try:
                moved[table] = _move_between(spec, conn, table, other)
            except (PluginDBError, sqlite3.Error) as exc:
                logger.error("%s stays in %s's database for now: %s", table, other.title, exc)
    return moved


# ---------------------------------------------------------------- folding back in: revert and the backups


def _main_sql(sql: str) -> str:
    """A CREATE statement from a plugin's file, made to land in the connection's main database."""
    return re.sub(r"^CREATE (UNIQUE INDEX|INDEX|VIRTUAL TABLE|TABLE|TRIGGER) (IF NOT EXISTS )?", r"CREATE \1 IF NOT EXISTS main.", sql.strip())


def _fts_part(name: str, virtual: set[str]) -> bool:
    return any(name == v + part for v in virtual for part in _FTS_PARTS)


def fold_in(spec: PluginDB, conn: sqlite3.Connection) -> dict[str, int]:
    """Writes the plugin's tables (its file attached under its schema name) into the connection's main database the way Curodav kept
    them, and forgets the move there, so the next start of Curo moves them out again. Used by revert and by the automatic backups,
    whose one file then holds everything (an older Curo, or a restore, reads it as it reads a database brought over from Curodav)."""
    found = waiting(spec, conn, spec.alias)
    mine = set(spec.tables) | set(spec.rebuilt)
    made = conn.execute(f"SELECT type, name, tbl_name, sql FROM {spec.alias}.sqlite_master WHERE sql IS NOT NULL").fetchall()
    virtual = {name for kind, name, _t, sql in made if kind == "table" and sql.upper().startswith("CREATE VIRTUAL TABLE")}
    ours = [(kind, name, sql) for kind, name, table, sql in made if table in mine and not (kind == "table" and _fts_part(name, virtual))]
    for wanted in ("table", "index"):
        for kind, _name, sql in ours:
            if kind == wanted:
                conn.execute(_main_sql(sql))
    for table in found:
        copy_table(conn, spec, table, spec.alias, "main")
    for kind, _name, sql in ours:
        if kind == "trigger":  # after the rows, so they are not run once per row
            conn.execute(_main_sql(sql))
    if spec.after_copy:
        spec.after_copy(conn, "main")
    _forget(spec, conn)
    return found


def fold_in_copy(db_path: Path, copy: sqlite3.Connection) -> list[str]:
    """Every plugin database of the Curo database at `db_path` folded into `copy` (a connection to a fresh copy of Curo's database),
    each through a consistent copy of its own first: attaching a live file would read it while a worker writes. Returns the keys."""
    folded = []
    here = Path(copy.execute("PRAGMA database_list").fetchone()[2])
    for spec in specs():
        live = path_for(spec, db_path)
        if not live.exists():
            continue
        snap = here.with_name(f"{here.name}.{spec.key}.sqlite")
        source, out = sqlite3.connect(live), sqlite3.connect(snap)
        try:
            source.backup(out)
        finally:
            out.close()
            source.close()
        copy.execute(f"ATTACH DATABASE ? AS {spec.alias}", (str(snap),))
        try:
            with copy:
                fold_in(spec, copy)
        finally:
            copy.execute(f"DETACH DATABASE {spec.alias}")
            snap.unlink(missing_ok=True)
        folded.append(spec.key)
    return folded


def revert(spec: PluginDB, db_path: Path) -> dict[str, int]:
    """Puts the plugin's tables back into Curo's database (for an older Curo) and sets its file aside. Curo must be stopped. Both files
    are copied first; the rows are written and checked in Curo's database before the plugin's file is set aside."""
    own = path_for(spec, db_path)
    if not own.exists():
        raise PluginDBError(f"{own} does not exist: nothing to put back")
    stamp = _stamp()
    conn = sqlite3.connect(db_path, isolation_level=None)
    try:
        kept = [_snapshot_schema(conn, "main", db_path, f"{spec.key}-revert", stamp)]
        conn.execute(f"ATTACH DATABASE ? AS {spec.alias}", (str(own),))
        kept.append(_snapshot_schema(conn, spec.alias, own, f"{spec.key}-revert", stamp))
        conn.execute("BEGIN IMMEDIATE")
        found = fold_in(spec, conn)
        conn.execute("COMMIT")
        conn.execute(f"PRAGMA {spec.alias}.wal_checkpoint(TRUNCATE)")
        conn.execute(f"DETACH DATABASE {spec.alias}")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()
    aside = own.with_name(f"{own.name}.reverted-{stamp}")
    own.rename(aside)
    for side in ("-wal", "-shm"):
        Path(str(own) + side).unlink(missing_ok=True)
    logger.info("%s's tables put back into %s (copies: %s); its own file set aside as %s", spec.title, db_path, ", ".join(map(str, kept)), aside)
    return found


def set_aside(db_path: Path, why: str, log: Callable[[str], None] | None = None) -> list[Path]:
    """Every plugin file of the Curo database at `db_path` renamed `<file>.<why>-<time>` (a database put in its place brings its own
    rows, and fills new files at its first start)."""
    aside = []
    for spec in specs():
        own = path_for(spec, db_path)
        if not own.exists():
            continue
        target = own.with_name(f"{own.name}.{why}-{_stamp()}")
        own.rename(target)
        for side in ("-wal", "-shm"):
            Path(f"{own}{side}").unlink(missing_ok=True)
        aside.append(target)
        if log:
            log(f"{spec.title}'s earlier database is kept as {target}")
    return aside


def copy_beside(db_path: Path, copy: Path) -> None:
    """Every plugin file of `db_path` copied read-only to where the plugin's file of `copy` belongs (a dry run on a copy)."""
    for spec in specs():
        own = path_for(spec, db_path)
        if not own.exists():
            continue
        target = path_for(spec, copy)
        target.parent.mkdir(parents=True, exist_ok=True)
        source, out = _read_only(own), sqlite3.connect(target)
        try:
            source.backup(out)
        finally:
            out.close()
            source.close()


def copy_attached(conn: sqlite3.Connection, why: str) -> dict[Path, Path]:
    """A copy of every plugin file attached to `conn`, beside it (`<file>.before-<why>-<time>`), for a step that may have to put
    everything back: {file: copy}. Curo's own database is the caller's to copy."""
    stamp, copies = _stamp(), {}
    for schema, path in plugin_databases.files(conn).items():
        if path.exists():
            copies[path] = _snapshot_schema(conn, schema, path, why, stamp)
    return copies


def put_back_attached(conn: sqlite3.Connection, copies: dict[Path, Path]) -> None:
    """The copies `copy_attached` made written back over the plugin files, whole (through a connection of their own: SQLite's
    backup writes only into a connection's main database)."""
    if conn.in_transaction:
        conn.rollback()
    for path, copy in copies.items():
        back, live = sqlite3.connect(copy), sqlite3.connect(path, timeout=30)
        try:
            back.backup(live)
        finally:
            live.close()
            back.close()


def attach_read_only(conn: sqlite3.Connection, db_path: Path) -> None:
    """Every plugin file of `db_path` that exists attached read-only to `conn`, under its schema name."""
    for spec in specs():
        own = path_for(spec, db_path)
        if own.exists() and not attached(spec, conn):
            try:
                conn.execute(f"ATTACH DATABASE ? AS {spec.alias}", (f"file:{own}?mode=ro",))
            except sqlite3.OperationalError:  # a connection opened without uri=True reads the name as a file's: attach it as it is
                conn.execute(f"ATTACH DATABASE ? AS {spec.alias}", (str(own),))


# ---------------------------------------------------------------- check, from the command line


def check(spec: PluginDB, db_path: Path) -> str:
    """What moving the plugin's tables would do, read only."""
    lines = []
    found = waiting_in(spec, db_path)
    target = path_for(spec, db_path)
    when = f"Curodesk's migration {spec.moved_by}" if spec.moved_by is not None else "the next start of Curodesk"
    conn = _read_only(db_path)
    try:
        moved = "app_meta" in _tables_in(conn, "main") and is_moved(spec, conn)
    finally:
        conn.close()
    if not found:
        lines.append(f"{spec.title}: Curodesk's database holds none of its tables" + (", they are in its own database." if moved else ": nothing to move."))
    elif moved:
        lines.append(f"{spec.title}: Curodesk's database holds its tables AGAIN after they moved: {', '.join(f'{t} {n}' for t, n in found.items())}.")
        lines.append("  Empty ones are dropped at the next start; ones with rows are left for you to look at.")
    else:
        lines.append(f"{spec.title}: {when} would move {sum(found.values())} row(s) in {len(found)} table(s) to {target}:")
        lines += [f"  {table:26} {rows}" for table, rows in found.items()]
        lines.append("  Each table is checked (rows and content) before the old ones are dropped; both databases are copied first.")
    main_conn = _read_only(db_path)
    try:
        for other in SPECS.values():
            own = path_for(other, db_path)
            if other is spec or not own.exists():
                continue
            main_conn.execute(f"ATTACH DATABASE ? AS {other.alias}", (f"file:{own}?mode=ro",))
            for table in sorted(_tables_in(main_conn, other.alias) & (set(spec.tables) - set(other.tables))):
                lines.append(f"  {table} is still in {other.title}'s database with {_count(main_conn, other.alias, table)} row(s): "
                             f"the next start moves it to {spec.title}'s.")
    finally:
        main_conn.close()
    if target.exists():
        conn = _read_only(target)
        try:
            there = {t: n for t, n in waiting(spec, conn).items() if n}
        finally:
            conn.close()
        held = sum(there.values())
        note = " (left by a move that was rolled back): Curodesk's rows replace them." if there and found and not moved else "."
        lines.append(f"  {target} holds {held} row(s){note}")
    return "\n".join(lines)


def free_space(db_path: Path) -> str:
    free = shutil.disk_usage(db_path.parent).free
    return f"Free space: {free // 1_000_000} MB; Curodesk's database is {db_path.stat().st_size // 1_000_000} MB."
