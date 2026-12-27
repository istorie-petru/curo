from __future__ import annotations

import pytest

from curo import migrations
from curo.db import connect
from curo.migrations import Migration, MigrationError
from curo.shell import schema as shell_schema

pytestmark = pytest.mark.core


def _table(name):
    return lambda conn: conn.execute(f"CREATE TABLE {name} (id INTEGER PRIMARY KEY)")


def test_runs_in_order_once(tmp_path):
    series = (Migration(1, "a", _table("a")), Migration(2, "b", _table("b")))
    with connect(tmp_path / "x.sqlite") as conn:
        assert migrations.run(conn, series, "x") == [1, 2]
        assert migrations.run(conn, series, "x") == []
        assert migrations.applied(conn) == {1, 2}


def test_gaps_are_refused(tmp_path):
    with connect(tmp_path / "x.sqlite") as conn, pytest.raises(MigrationError):
        migrations.run(conn, (Migration(1, "a", _table("a")), Migration(3, "c", _table("c"))), "x")


def test_failure_rolls_back_and_stops(tmp_path):
    def broken(conn):
        conn.execute("CREATE TABLE half (id INTEGER)")
        raise RuntimeError("boom")

    series = (Migration(1, "a", _table("a")), Migration(2, "broken", broken), Migration(3, "c", _table("c")))
    with connect(tmp_path / "x.sqlite") as conn:
        with pytest.raises(MigrationError, match="2"):
            migrations.run(conn, series, "x")
        assert migrations.applied(conn) == {1}
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='half'").fetchone() is None


def test_copy_kept_before_migrating_an_existing_database(tmp_path):
    backups = tmp_path / "backups"
    with connect(tmp_path / "x.sqlite") as conn:
        migrations.run(conn, (Migration(1, "a", _table("a")),), "x", backups)
        assert not (backups / "before-migration").exists()  # a new database needs no copy
        migrations.run(conn, (Migration(1, "a", _table("a")), Migration(2, "b", _table("b"))), "x", backups)
    copies = list((backups / "before-migration").glob("x-*.sqlite"))
    assert len(copies) == 1
    with connect(copies[0]) as copy:
        assert migrations.applied(copy) == {1}


def test_shell_series_is_numbered():
    migrations.check_series(shell_schema.SERIES, "shell")
