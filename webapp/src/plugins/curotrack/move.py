"""Moving Curotrack's tables out of Curo's database into its own (migration 194), and back: plugin_db does the work for every plugin.

`move` runs inside migration 194, so it gets what every destructive migration gets: a copy of both databases first, and the whole
move in one transaction. Rows are copied, then checked table by table (the same number, every row's content in Curotrack's file), and
only then are the old tables dropped. While Curo's database still holds a table, its rows are the truth: rows already in Curotrack's
file (a move that an update rolled back) are replaced. Running it twice does nothing more: a database without the old tables has
nothing to move.

    python -m src.plugins.curotrack.move check  <curo.sqlite>          what would move, read only (`curo-ctl migrate check` tries the
                                                               whole update on a copy)
    python -m src.plugins.curotrack.move revert <curo.sqlite> --yes    puts the tables back into Curo's database for an older Curo;
                                                               Curo stopped first. This version moves them out again at its next start.
"""

from __future__ import annotations

import sys
from pathlib import Path

from ... import plugin_db
from .db import DB

MoveError = plugin_db.PluginDBError
_count = plugin_db._count


def waiting(conn, schema: str = "main") -> dict[str, int]:
    """Curotrack's tables still in Curo's database, with their rows: {table: rows}."""
    return plugin_db.waiting(DB, conn, schema)


def waiting_in(path: Path) -> dict[str, int]:
    return plugin_db.waiting_in(DB, path)


def move(conn) -> dict[str, int]:
    """Moves every Curotrack table still in Curo's database into Curotrack's and drops the old ones. Returns {table: rows moved}."""
    return plugin_db.move(DB, conn)


def fold_in(conn) -> dict[str, int]:
    """Curotrack's tables (attached as `track`) written into the connection's main database the way Curodav kept them; migration 194
    is forgotten there, so the next start of Curo moves them out again."""
    return plugin_db.fold_in(DB, conn)


def check(db_path: Path) -> str:
    """What migration 194 would move, read only."""
    text = plugin_db.check(DB, db_path)
    if plugin_db.waiting_in(DB, db_path):
        text += f"\nCuro's database is copied first (curo.sqlite.before-migration-{DB.moved_by:04d}-*)."
    return text + "\n" + plugin_db.free_space(db_path)


def revert(db_path: Path) -> dict[str, int]:
    """Puts Curotrack's tables back into Curo's database (for an older Curo) and sets Curotrack's file aside. Curo must be stopped."""
    return plugin_db.revert(DB, db_path)


def main(argv: list[str]) -> int:
    from ... import plugin_move

    if len(argv) < 2 or argv[0] not in ("check", "revert"):
        sys.stderr.write(__doc__.split("\n\n", 2)[2])
        return 2
    return plugin_move.main([argv[0], *argv[1:], "--plugin", "curotrack"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
