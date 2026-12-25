"""Schema changes, one numbered series per database.

The shell and every plugin keep their own series starting at 1 (old Curodav's one series of 192 is not carried over).
A migration is a number, a short name and a function that changes the schema; each runs in its own transaction and is
recorded in that database's `schema_migrations`. Before a database that already holds tables gets a pending change, a
copy is taken with SQLite's backup API into `backups/before-migration/`, so a failed or wrong change can be undone by hand.

Rules (tests/test_migrations.py checks the first two for every series):
- numbers run 1, 2, 3... with no gaps or repeats, and a number once released never changes meaning;
- the function only changes its own database;
- a migration is never edited after release: a new number fixes it.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from .db import has_tables, transaction
from .log import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Migration:
    number: int
    name: str
    apply: Callable[[sqlite3.Connection], None]


class MigrationError(RuntimeError):
    pass


def check_series(series: Sequence[Migration], owner: str) -> None:
    numbers = [m.number for m in series]
    if numbers != list(range(1, len(numbers) + 1)):
        raise MigrationError(f"{owner}: migrations must be numbered 1..{len(numbers)} with no gaps, got {numbers}")


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (number INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at INTEGER NOT NULL)")


def applied(conn: sqlite3.Connection) -> set[int]:
    _ensure_table(conn)
    return {row[0] for row in conn.execute("SELECT number FROM schema_migrations")}


def pending(conn: sqlite3.Connection, series: Sequence[Migration]) -> list[Migration]:
    done = applied(conn)
    return [m for m in series if m.number not in done]


def backup_copy(conn: sqlite3.Connection, folder: Path, label: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{label}-{time.strftime('%Y%m%d-%H%M%S')}.sqlite"
    n = 1
    while target.exists():
        n += 1
        target = folder / f"{label}-{time.strftime('%Y%m%d-%H%M%S')}-{n}.sqlite"
    with sqlite3.connect(target) as copy:
        conn.backup(copy)
    copy.close()
    return target


def run(conn: sqlite3.Connection, series: Sequence[Migration], owner: str, backups: Path | None = None) -> list[int]:
    """Applies the pending migrations of `series` in order and returns their numbers. A failing one is rolled back and
    stops the run with MigrationError; the ones before it stay applied."""
    check_series(series, owner)
    todo = pending(conn, series)
    if not todo:
        return []
    if backups is not None and has_tables(conn) and applied(conn):
        path = backup_copy(conn, backups / "before-migration", owner)
        logger.info("%s: copy before migrating kept at %s", owner, path)
    done = []
    for migration in todo:
        try:
            with transaction(conn):
                migration.apply(conn)
                conn.execute("INSERT INTO schema_migrations (number, name, applied_at) VALUES (?, ?, ?)",
                             (migration.number, migration.name, int(time.time())))
        except Exception as exc:
            raise MigrationError(f"{owner}: migration {migration.number} ({migration.name}) failed: {exc}") from exc
        logger.info("%s: migration %d (%s) applied", owner, migration.number, migration.name)
        done.append(migration.number)
    return done
