"""Curotrack's own database and worker (István 2026-12-26): its tables leave Curo's database for plugins/curotrack/curotrack.sqlite
(migration 194, safe to run twice, checked before anything is dropped, with a dry run and a way back), and its background jobs run in
a worker process of its own."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import closing

import pytest

from src.plugins.curotrack import db as curotrack_db, jobs as curotrack_jobs, move as curotrack_move, worker as curotrack_worker, media_calibre_audit
from src import db, migrations, notifications, plugin_db
from tests import legacy_layout


def _main_tables(path) -> set[str]:
    with closing(sqlite3.connect(path)) as conn:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _fill(path) -> None:
    """A database as Curodav left it: entries with editions, a highlight, a collection, videos (one deleted) and the book store."""
    with closing(legacy_layout.connect(path)) as c:
        for i in range(30):
            c.execute("INSERT INTO citations (uid, type, title, authors_json, status, created_at) VALUES (?, 'book', ?, ?, 'current', '2026-01-01')",
                      (f"c{i}", f"Dune {i}", json.dumps([{"family": "Herbert", "given": "Frank"}])))
            c.execute("INSERT INTO citation_editions (uid, citation_uid, edition, publisher, created_at) VALUES (?, ?, '2nd', 'Chilton', '2026-01-01')",
                      (f"e{i}", f"c{i}"))
        c.execute("DELETE FROM citations WHERE uid = 'c3'")
        c.execute("INSERT INTO book_annotations (uid, citation_uid, quote, created_at) VALUES ('a1', 'c1', 'spice', '2026-01-01')")
        c.execute("INSERT INTO plack_collections (uid, name, created_at, updated_at, part) VALUES ('p1', 'Desert', '2026-01-01', '2026-01-01', 'curoread')")
        c.execute("INSERT INTO plack_collection_entries VALUES ('p1', 'c1', 0)")
        for name in ("a.mkv", "b.mkv"):
            c.execute("INSERT INTO video_files (path, size, mtime, kind, title, added_at) VALUES (?, 1, 1, 'film', ?, '2026-01-01')", (name, name))
        c.execute("DELETE FROM video_files WHERE path = 'a.mkv'")
        c.execute("INSERT INTO book_store (uuid, path, title) VALUES ('u1', 'Herbert/Dune', 'Dune')")
        c.execute("INSERT INTO book_store_files VALUES ('u1', 'EPUB', 'Dune.epub', 10)")
        c.commit()


@pytest.fixture()
def old(tmp_path):
    path = legacy_layout.make(tmp_path / "curo.sqlite")
    _fill(path)
    return path


def test_a_new_curo_keeps_curotracks_tables_only_in_curotracks_own_database(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        assert curotrack_db.attached(conn)
        assert conn.execute("SELECT count(*) FROM citations").fetchone()[0] == 0  # found through the attached file
    assert not set(curotrack_db.TABLES) & _main_tables(path)
    track = tmp_path / "plugins" / "curotrack" / "curotrack.sqlite"
    assert set(curotrack_db.TABLES) <= _main_tables(track)
    with closing(sqlite3.connect(track)) as conn:
        assert [r[0] for r in conn.execute("SELECT number FROM curotrack_migrations ORDER BY number")] == [m[0] for m in curotrack_db.MIGRATIONS]


def test_two_databases_in_one_folder_never_share_curotracks(tmp_path):
    assert curotrack_db.path_for(tmp_path / "curo.sqlite") != curotrack_db.path_for(tmp_path / "copy.sqlite")
    with db.connect(tmp_path / "curo.sqlite") as a, db.connect(tmp_path / "copy.sqlite") as b:
        db.upsert_citation(a, {"uid": "only-a", "title": "A"})
        a.commit()
        assert b.execute("SELECT count(*) FROM citations").fetchone()[0] == 0


def test_the_first_start_moves_every_row_and_drops_the_old_tables(old):
    with db.connect(old) as conn:
        assert conn.execute("SELECT count(*) FROM citations").fetchone()[0] == 29
        assert conn.execute("SELECT count(*) FROM citation_editions").fetchone()[0] == 30
        assert conn.execute("SELECT quote FROM book_annotations").fetchone()[0] == "spice"
        assert conn.execute("SELECT c.title FROM citations c JOIN plack_collection_entries e ON e.citation_uid = c.uid").fetchone()[0] == "Dune 1"
        assert db.page_citations(conn, q="chilton")["total"] == 29  # the search index came along, editions included
        assert db.page_citations(conn, q="herbert")["total"] == 29
        assert conn.execute("SELECT title FROM book_store").fetchone()[0] == "Dune"
        conn.execute("INSERT INTO video_files (path, size, mtime, kind, title, added_at) VALUES ('c.mkv', 1, 1, 'film', 'C', '2026-01-02')")
        assert conn.execute("SELECT id FROM video_files WHERE path = 'c.mkv'").fetchone()[0] == 3  # the numbering goes on, a deleted number is not reused
        assert conn.execute("SELECT uid FROM video_files WHERE path = 'c.mkv'").fetchone()[0] != ""
        conn.commit()
    assert not set(curotrack_db.TABLES) & _main_tables(old)
    assert "citations_fts" not in _main_tables(old)
    assert list(old.parent.glob("curo.sqlite.before-migration-0194-*")), "Curodesk's database is copied before the move"


def test_moving_twice_moves_nothing_more(old):
    with db.connect(old) as conn:
        before = conn.execute("SELECT count(*) FROM citations").fetchone()[0]
        assert curotrack_move.move(conn) == {}
        assert conn.execute("SELECT count(*) FROM citations").fetchone()[0] == before


def test_rows_left_by_a_rolled_back_move_give_way_to_curos(old):
    """curo-ctl update puts Curo's database back when a new release fails its health check; Curotrack's file then still holds the
    rows of that move. Curo's database is the truth while it holds the tables."""
    track = curotrack_db.path_for(old)
    curotrack_db.migrate(track)
    with closing(sqlite3.connect(track)) as t:
        rowid = sqlite3.connect(old).execute("SELECT rowid FROM citations WHERE uid = 'c0'").fetchone()[0]
        t.execute("INSERT INTO citations (rowid, uid, title) VALUES (?, 'stale', 'Not Dune')", (rowid,))
        t.commit()
    with db.connect(old) as conn:
        assert conn.execute("SELECT title FROM citations WHERE uid = 'c0'").fetchone()[0] == "Dune 0"
        assert conn.execute("SELECT count(*) FROM citations WHERE uid = 'stale'").fetchone()[0] == 0


def test_a_row_that_did_not_arrive_stops_the_move_and_drops_nothing(old, monkeypatch):
    real = plugin_db._count
    monkeypatch.setattr(plugin_db, "_count", lambda conn, schema, table: real(conn, schema, table) - (schema == "track" and table == "plack_collection_entries"))
    with pytest.raises(migrations.MigrationError, match="did not reach"):
        with db.connect(old):
            pass
    assert set(curotrack_db.TABLES) <= _main_tables(old)
    with closing(sqlite3.connect(old)) as conn:
        assert conn.execute("SELECT count(*) FROM citations").fetchone()[0] == 29
        assert migrations.CUROTRACK_MOVED not in migrations.applied_numbers(conn)


def test_check_says_what_would_move_and_changes_nothing(old):
    before = old.read_bytes()
    text = curotrack_move.check(old)
    assert "would move" in text and "citations                  29" in text and "video_files                1" in text
    assert old.read_bytes() == before
    assert migrations.dry_run(old) == [migrations.CUROTRACK_MOVED]  # the whole update, tried on a copy
    assert "citations" in _main_tables(old) and not curotrack_db.path_for(old).exists()


def test_revert_puts_the_tables_back_for_an_older_curo_and_the_next_start_moves_them_again(old):
    with db.connect(old) as conn:
        conn.execute("UPDATE citations SET status = 'finished' WHERE uid = 'c1'")
        conn.commit()
    back = curotrack_move.revert(old)
    assert back["citations"] == 29
    assert set(curotrack_db.TABLES) <= _main_tables(old)
    assert not curotrack_db.path_for(old).exists() and list(curotrack_db.path_for(old).parent.glob("*.reverted-*"))
    with closing(sqlite3.connect(old)) as conn:
        assert conn.execute("SELECT status FROM citations WHERE uid = 'c1'").fetchone()[0] == "finished"
        assert conn.execute("SELECT count(*) FROM citations_fts WHERE citations_fts MATCH 'chilton'").fetchone()[0] == 29
        assert migrations.CUROTRACK_MOVED not in migrations.applied_numbers(conn)
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with db.connect(old) as conn:
        assert conn.execute("SELECT status FROM citations WHERE uid = 'c1'").fetchone()[0] == "finished"
    assert "citations" not in _main_tables(old)


def test_the_command_line_check_and_revert(old, capsys):
    assert curotrack_move.main(["check", str(old)]) == 0
    assert "would move" in capsys.readouterr().out
    with db.connect(old):
        pass
    assert curotrack_move.main(["revert", str(old)]) == 2  # it asks for --yes: Curo must be stopped first
    assert curotrack_move.main(["revert", str(old), "--yes"]) == 0


def test_an_automatic_backup_holds_curotracks_rows_and_a_restore_brings_them_back(old, tmp_path):
    from src import auto_backups

    with db.connect(old) as conn:
        pass
    backups = tmp_path / "backups"
    name = auto_backups.make(old, backups, "morning").name
    with db.connect(old) as conn:
        conn.execute("DELETE FROM book_annotations")
        conn.execute("DELETE FROM citations WHERE uid = 'c1'")
        conn.commit()
    auto_backups.restore_all(old, backups, name)
    with db.connect(old) as conn:
        assert conn.execute("SELECT count(*) FROM citations").fetchone()[0] == 29
        assert conn.execute("SELECT quote FROM book_annotations").fetchone()[0] == "spice"
    assert "citations" not in _main_tables(old)


# ---------------------------------------------------------------- the worker


@pytest.fixture()
def track(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path):
        pass
    return path


def test_the_worker_runs_a_queued_job_and_ends_it(track, monkeypatch):
    ran = []
    monkeypatch.setitem(curotrack_worker.HANDLERS, "test", lambda conn, job: ran.append(job["args"]) or "Done well")
    with db.connect(track) as conn:
        ident = curotrack_jobs.enqueue(conn, "test", {"n": 1})
    assert curotrack_worker.run_one(track, pause=0.05)
    assert not curotrack_worker.run_one(track, pause=0.05)  # nothing left
    assert ran == [{"n": 1}]
    with db.connect(track) as conn:
        job = curotrack_jobs.latest(conn, "test")
        assert (job["id"], job["state"], job["message"]) == (ident, "done", "Done well")


def test_a_failing_job_is_reported_and_the_worker_goes_on(track, monkeypatch):
    def broken(conn, job):
        raise RuntimeError("no disk")

    monkeypatch.setitem(curotrack_worker.HANDLERS, "test", broken)
    with db.connect(track) as conn:
        curotrack_jobs.enqueue(conn, "test")
        curotrack_jobs.enqueue(conn, "nonsense")
    assert curotrack_worker.run_one(track, pause=0.05) and curotrack_worker.run_one(track, pause=0.05)
    with db.connect(track) as conn:
        assert curotrack_jobs.latest(conn, "test")["state"] == "failed" and "no disk" in curotrack_jobs.latest(conn, "test")["message"]
        assert curotrack_jobs.latest(conn, "nonsense")["state"] == "failed"


def test_stop_in_the_bell_reaches_a_run_in_the_worker(track, monkeypatch):
    started = threading.Event()

    def long_run(conn, job):
        notifications.report(conn, "test:run", "A long run", kind="plack")
        with notifications.stoppable("test:run"):
            started.set()
            for _ in range(200):
                notifications.check("test:run")
                time.sleep(0.02)
        return "ran to the end"

    monkeypatch.setitem(curotrack_worker.HANDLERS, "test", long_run)
    monkeypatch.setenv("CC_MODULES", "library")
    with db.connect(track) as conn:
        curotrack_jobs.enqueue(conn, "test")
    worker = threading.Thread(target=curotrack_worker.run_one, args=(track, 0.05))
    worker.start()
    assert started.wait(5)
    time.sleep(0.2)  # the watcher notes the run's ref on the job
    saved = dict(notifications._stops)
    monkeypatch.setattr(notifications, "_stops", {})  # the web app's process holds no stop event for a run in the worker
    with db.connect(track) as conn:
        ident = conn.execute("SELECT id FROM processes WHERE ref = 'test:run'").fetchone()[0]
        assert notifications.stop(conn, ident)
    monkeypatch.setattr(notifications, "_stops", saved)
    worker.join(10)
    with db.connect(track) as conn:
        assert curotrack_jobs.latest(conn, "test")["state"] == "stopped"


def test_a_restart_fails_the_job_it_cut_off_and_keeps_the_queued_ones(track):
    with db.connect(track) as conn:
        first = curotrack_jobs.enqueue(conn, "test")
        curotrack_jobs.enqueue(conn, "test")
        curotrack_jobs.take(conn)
        assert curotrack_jobs.fail_interrupted(conn) == 1
        states = dict(conn.execute("SELECT id, state FROM track_jobs").fetchall())
        assert states[first] == "failed" and sorted(states.values()) == ["failed", "queued"]


def test_with_the_worker_running_a_library_job_is_queued_for_it(track, monkeypatch):
    monkeypatch.setattr(curotrack_jobs, "worker_up", lambda: True)
    with db.connect(track) as conn:
        assert media_calibre_audit.start_job(conn, "check")
        assert not media_calibre_audit.start_job(conn, "dedupe")  # one at a time
        assert media_calibre_audit.start_job(conn, "sync_books", queue=True)
        assert [j["args"]["job"] for j in curotrack_jobs.open_jobs(conn, "library")] == ["check", "sync_books"]


def test_the_worker_is_curotracks_module_and_runs_this_file():
    worker = curotrack_worker.WORKER
    assert worker.module == curotrack_jobs.MODULE == "library" and worker.command[-1] == "src.plugins.curotrack.worker"
