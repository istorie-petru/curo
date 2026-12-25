from __future__ import annotations

import sqlite3

from curo import importer
from curo.importer import Report

from helpers import plugin


def _old(tmp_path):
    folder = tmp_path / "old"
    folder.mkdir()
    with sqlite3.connect(folder / "curodav.sqlite") as conn:
        conn.execute("CREATE TABLE tasks (uid TEXT, title TEXT)")
        conn.executemany("INSERT INTO tasks VALUES (?, ?)", [("t1", "Buy bread"), ("t2", "Call mum")])
    conn.close()
    return folder


def _bring(ctx, old):
    report = Report(ctx.key)
    with old.connect() as src, ctx.connect() as dst:
        have = {r[0] for r in dst.execute("SELECT title FROM items")}
        for row in src.execute("SELECT title FROM tasks"):
            if row["title"] in have:
                report.skip("task")
                continue
            dst.execute("INSERT INTO items (title) VALUES (?)", (row["title"],))
            report.count("task")
        try:
            src.execute("DELETE FROM tasks")
        except sqlite3.OperationalError:
            report.problem("old database is read-only")
    return report


def test_dry_run_keeps_nothing_and_real_run_is_repeatable(settings, tmp_path):
    old = _old(tmp_path)
    installed = [plugin("secretary", default_on=True, importer=_bring)]
    dry = importer.run(settings, old, dry_run=True, installed=installed)
    assert dry[0].brought == {"task": 2}
    assert dry[0].problems == ["old database is read-only"]
    from curo.app import prepare

    runtime = prepare(settings, installed)
    with runtime.contexts["secretary"].connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0
    real = importer.run(settings, old, dry_run=False, installed=installed)
    assert real[0].brought == {"task": 2}
    again = importer.run(settings, old, dry_run=False, installed=installed)
    assert again[0].brought == {} and again[0].already == {"task": 2}
    with sqlite3.connect(old / "curodav.sqlite") as conn:
        assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 2


def test_old_files_cannot_leave_the_old_folder(tmp_path):
    old = importer.OldCurodav(_old(tmp_path))
    assert old.file("notes/a.md").name == "a.md"
    import pytest

    with pytest.raises(ValueError):
        old.file("../../etc/passwd")
