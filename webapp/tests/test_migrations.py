"""Numbered migrations run once, in order, safely twice, and back up the database before dropping data."""

from __future__ import annotations

import gzip
import sqlite3
import threading
from contextlib import closing

import pytest

from src import db, migrations
from tests import legacy_layout


def _columns(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def test_a_new_database_records_every_migration(tmp_path):
    with db.connect(tmp_path / "a.sqlite") as conn:
        numbers = [r[0] for r in conn.execute("SELECT number FROM schema_migrations ORDER BY number")]
    assert numbers == sorted(migrations.RETIRED | {m.number for m in migrations.MIGRATIONS})


def test_a_database_older_than_curodav_5_9_is_refused_untouched(tmp_path):
    path = tmp_path / "old.sqlite"
    with db.connect(path) as conn:
        conn.execute("DELETE FROM schema_migrations WHERE number = 35")
        conn.commit()
    with pytest.raises(migrations.MigrationError, match="older than Curodav 5.9.0"):
        with db.connect(path):
            pass
    with sqlite3.connect(path) as conn:
        assert 35 not in {r[0] for r in conn.execute("SELECT number FROM schema_migrations")}


def test_a_new_database_starts_from_the_baseline_and_runs_only_curos_own_migrations(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(migrations, "MIGRATIONS", [migrations.Migration(m.number, m.name, (lambda f, n: lambda c: (seen.append(n), f(c)))(m.apply, m.number),
                                                                        m.destructive, m.prepare) for m in migrations.MIGRATIONS])
    with db.connect(tmp_path / "a.sqlite") as conn:
        assert "is_template" in _columns(conn, "notebook_documents") and "required" not in _columns(conn, "notebook_field_config")
    assert seen == [m.number for m in migrations.MIGRATIONS] and min(seen) > max(migrations.RETIRED)


def test_running_twice_applies_nothing_the_second_time(tmp_path):
    with db.connect(tmp_path / "a.sqlite") as conn:
        assert migrations.run(conn) == []


def test_every_migration_is_safe_to_run_again_by_itself(tmp_path):
    """On the layout the migrations before 194 knew (Curotrack's tables in Curo's database); 194 then moves them out, twice."""
    path = legacy_layout.make(tmp_path / "a.sqlite")
    with closing(legacy_layout.connect(path)) as conn:
        for migration in migrations.MIGRATIONS:
            if migration.prepare:
                conn.commit()
                migration.prepare(conn)
            migration.apply(conn)
        migrations._curotrack_moves_out(conn)
        conn.commit()
        assert "citations" not in {r[0] for r in conn.execute("SELECT name FROM main.sqlite_master")}


def _drops_a_column(conn):
    conn.execute("ALTER TABLE dashboard_widgets DROP COLUMN title")  # a table of Curo's own (the notes are in Curonotes' database)


def test_a_destructive_migration_copies_the_database_first(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite"
    with db.connect(path):
        pass
    for setup_copy in tmp_path.glob("old.sqlite.before-migration-*"):  # the first start's own copies
        setup_copy.unlink()
    monkeypatch.setattr(migrations, "MIGRATIONS", [*migrations.MIGRATIONS, migrations.Migration(9000, "drops a column", _drops_a_column, destructive=True)])
    with sqlite3.connect(path) as conn:
        migrations.run(conn)
    conn.close()
    backups = list(tmp_path.glob("old.sqlite.before-migration-9000-*"))
    assert len(backups) == 1
    copy = backups[0]
    if copy.suffix == ".gz":
        restored = tmp_path / "restored.sqlite"
        restored.write_bytes(gzip.decompress(copy.read_bytes()))
        copy = restored
    with sqlite3.connect(copy) as old:
        assert "title" in _columns(old, "dashboard_widgets")


def test_numbers_are_unique_and_in_order():
    numbers = [m.number for m in migrations.MIGRATIONS]
    assert numbers == sorted(set(numbers)) and numbers[0] == max(migrations.RETIRED) + 1 and not set(numbers) & migrations.RETIRED


def test_a_database_migrated_by_a_newer_release_is_refused_untouched(tmp_path):
    path = tmp_path / "new.sqlite"
    with db.connect(path) as conn:
        conn.execute("INSERT INTO schema_migrations (number, name, applied_at) VALUES (999, 'from the future', 'x')")
        conn.commit()
    with pytest.raises(migrations.MigrationError, match="newer release"):
        with db.connect(path):
            pass
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE number = 999").fetchone()[0] == 1


def test_a_failing_migration_rolls_back_is_not_recorded_and_names_the_backup(tmp_path, monkeypatch):
    path = tmp_path / "a.sqlite"
    with db.connect(path) as conn:
        conn.execute("DELETE FROM schema_migrations WHERE number = 196")
        conn.commit()

    def boom(conn):
        conn.execute("CREATE TABLE half_done (x)")
        raise ValueError("disk on fire")

    monkeypatch.setattr(migrations, "MIGRATIONS", [m if m.number != 196 else migrations.Migration(196, "boom", boom, destructive=True) for m in migrations.MIGRATIONS])
    with sqlite3.connect(path) as conn:
        with pytest.raises(migrations.MigrationError, match=r"Migration 196 \(boom\) failed: disk on fire.*before-migration-0196"):
            migrations.run(conn)
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'half_done'").fetchone()
        assert 196 not in {r[0] for r in conn.execute("SELECT number FROM schema_migrations")}
    assert any(".before-migration-0196-" in f.name for f in tmp_path.iterdir())


def test_the_backup_holds_what_was_still_in_the_wal(tmp_path):
    path = tmp_path / "a.sqlite"
    with db.connect(path) as conn:
        conn.execute("CREATE TABLE marker (v)")
        conn.execute("INSERT INTO marker VALUES ('kept')")
        conn.commit()
        backup = migrations._backup(conn, 1)
    with sqlite3.connect(backup) as copy:
        assert copy.execute("SELECT v FROM marker").fetchone()[0] == "kept"


def test_the_dry_run_migrates_a_copy_and_leaves_the_database_alone(tmp_path):
    path = tmp_path / "a.sqlite"
    with closing(legacy_layout.opened(path)) as conn:  # Curotrack's tables back in Curo's database, as before 194
        conn.execute("DELETE FROM schema_migrations WHERE number = 196")
        conn.commit()
    listing = lambda: sorted(f.name for f in tmp_path.iterdir() if not f.name.endswith(("-wal", "-shm")))  # noqa: E731
    before, files = path.read_bytes(), listing()
    assert migrations.dry_run(path) == [migrations.CUROTRACK_MOVED, 196]
    assert path.read_bytes() == before and listing() == files
    with sqlite3.connect(path) as conn:
        assert 196 not in {r[0] for r in conn.execute("SELECT number FROM schema_migrations")}


def test_the_check_command_reports_success_and_failure(tmp_path, capsys):
    path = tmp_path / "a.sqlite"
    with db.connect(path):
        pass
    assert migrations.main(["check", str(path)]) == 0 and "nothing pending" in capsys.readouterr().out
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO schema_migrations (number, name, applied_at) VALUES (999, 'x', 'x')")
    assert migrations.main(["check", str(path)]) == 1 and "ahead" in capsys.readouterr().err


def test_pineart_starts_off_on_a_new_database_and_stays_on_on_an_old_one(tmp_path):
    with db.connect(tmp_path / "new.sqlite") as conn:
        assert conn.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone() is None
        conn.execute("DELETE FROM schema_migrations WHERE number = 192")
        conn.commit()
        migrations.run(conn)  # the database existed before this run
        value = conn.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone()[0]
        assert set(value.split(",")) == {"pineart"}


def test_an_old_database_migrating_at_the_same_time_leaves_a_new_one_new(tmp_path, monkeypatch):
    # A restore rehearsal migrates a copy of an old database in the background; a new database starting meanwhile stays new.
    with db.connect(tmp_path / "old.sqlite") as conn:
        conn.execute("DELETE FROM schema_migrations WHERE number = 192")
        conn.commit()
    original, started = migrations.pending, []

    def pending(conn):
        todo = original(conn)
        if not started:  # the new database's run has begun: the old one runs whole, in another thread, before it goes on
            started.append(True)

            def migrate_old():
                with sqlite3.connect(tmp_path / "old.sqlite") as old:
                    migrations.run(old)

            other = threading.Thread(target=migrate_old)
            other.start()
            other.join()
        return todo

    monkeypatch.setattr(migrations, "pending", pending)
    with db.connect(tmp_path / "new.sqlite") as conn:
        assert started
        assert conn.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone() is None
    with sqlite3.connect(tmp_path / "old.sqlite") as old:
        assert set(old.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone()[0].split(",")) == {"pineart"}


