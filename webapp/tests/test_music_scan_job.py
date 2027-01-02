"""Music's own background scan (MG-10): one at a time, quiet when nothing changed, a restart noticed, and no Tracker involved."""

import time

import pytest

from src import db, notifications
from src.plugins.curosound import music, scan_job


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    with db.connect(tmp_path / "c.sqlite") as c:
        yield c


def test_a_scan_left_running_by_a_restart_can_be_started_again(conn):
    scan_job._set(conn, "running")
    assert scan_job.state(conn)["state"] == "failed" and not scan_job.reading(conn)


def test_a_scan_that_finds_nothing_leaves_no_trace_in_the_bell(conn, monkeypatch):
    results = iter([scan_job.QUIET, "2 added, 0 changed, 0 removed"])
    monkeypatch.setattr(scan_job, "scan", lambda c: next(results))
    scan_job.run(conn)
    assert notifications.processes(conn) == [] and notifications.summary(conn)["ended"] is None
    assert scan_job.state(conn)["state"] == "done"
    scan_job.run(conn)
    assert notifications.summary(conn)["ended"]["message"] == "2 added, 0 changed, 0 removed"


def test_an_unchanged_music_folder_scans_quietly(conn, tmp_path, monkeypatch):
    root = tmp_path / "Music"
    (root / "A").mkdir(parents=True)
    (root / "A" / "01 Song.mp3").write_bytes(b"x")
    monkeypatch.setattr(music, "folder", lambda: root)
    monkeypatch.setattr(music, "reader", lambda: (lambda p: {"title": "Song"}))
    assert scan_job.scan(conn) != scan_job.QUIET
    assert scan_job.scan(conn) == scan_job.QUIET


def test_a_folder_not_ready_is_a_failed_scan_not_an_error(conn, monkeypatch):
    monkeypatch.setattr(music, "folder", lambda: None)
    scan_job.run(conn)
    assert scan_job.state(conn)["state"] == "failed"


def test_scans_asked_for_during_one_run_once_more_after_it(conn, monkeypatch):
    ran = []

    def slow(c):
        time.sleep(0.2)
        ran.append(1)
        return scan_job.QUIET

    monkeypatch.setattr(scan_job, "scan", slow)
    assert scan_job.start(conn) and scan_job.start(conn) and scan_job.start(conn)
    job = scan_job._jobs[scan_job._path(conn)]
    for _ in range(100):
        if not job["running"]:
            break
        time.sleep(0.05)
    assert ran == [1, 1] and not job["running"]
