"""Curotrack's queue of background work, kept in its own database (`track_jobs`) and run by its worker process (curotrack_worker).

The web app only asks: `enqueue` adds a job and returns at once. The worker runs one job at a time, writes its progress on the job's
row and in the bell (notifications), and ends it as done, stopped or failed. Stop in the bell reaches the worker through the row
(`stop` = 1): the worker sees it between two steps, as an in-process run sees its stop event.

Kinds and what runs them (curotrack_worker.HANDLERS):
- library   {"job": name}       a Library job of Settings (Calibre checks and imports, Find details, a music scan): media_calibre_audit
- care      {"uids": [...]|null} Library care, the whole library or the picked entries: plack_care
- pull      {"force": bool}      reading a changed Calibre library: media_books
- links     {}                   AniList's links between held anime, for Seasons to join: seasons_links

While the worker is not running (tests, scripts, a Curo started without it), callers do the work in their own process as before.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from ... import modules, notifications

MODULE = "library"  # Curotrack's module: the worker runs while it is on
OPEN = ("queued", "running")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def worker_up() -> bool:
    """True when this process started Curotrack's worker and it is still running."""
    from ... import module_workers

    return module_workers.is_running(MODULE)


def enqueue(conn: sqlite3.Connection, kind: str, args: dict[str, Any] | None = None) -> int:
    cur = conn.execute("INSERT INTO track_jobs (kind, args, created_at) VALUES (?, ?, ?)", (kind, json.dumps(args or {}), _now()))
    conn.commit()
    return int(cur.lastrowid)


def open_jobs(conn: sqlite3.Connection, kind: str) -> list[dict[str, Any]]:
    """The jobs of a kind not ended yet, oldest first."""
    return [_row(r) for r in conn.execute("SELECT * FROM track_jobs WHERE kind = ? AND state IN ('queued', 'running') ORDER BY id", (kind,))]


def latest(conn: sqlite3.Connection, kind: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM track_jobs WHERE kind = ? ORDER BY id DESC LIMIT 1", (kind,)).fetchone()
    return _row(row) if row else None


def _row(row: sqlite3.Row) -> dict[str, Any]:
    out = dict(row)
    try:
        out["args"] = json.loads(out.get("args") or "{}")
    except ValueError:
        out["args"] = {}
    return out


# ---------------------------------------------------------------- the worker's side


def take(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The oldest queued job, marked running; None when there is nothing to do."""
    conn.execute("BEGIN IMMEDIATE")
    row = conn.execute("SELECT * FROM track_jobs WHERE state = 'queued' ORDER BY id LIMIT 1").fetchone()
    if row is None:
        conn.rollback()
        return None
    conn.execute("UPDATE track_jobs SET state = 'running', started_at = ? WHERE id = ?", (_now(), row["id"]))
    conn.commit()
    return _row(row) | {"state": "running"}


def progress(conn: sqlite3.Connection, ident: int, done: int, total: int, note: str = "") -> None:
    conn.execute("UPDATE track_jobs SET done = ?, total = ?, note = ? WHERE id = ?", (done, total, note, ident))
    conn.commit()


def finish(conn: sqlite3.Connection, ident: int, state: str, message: str = "") -> None:
    conn.execute("UPDATE track_jobs SET state = ?, message = ?, finished_at = ? WHERE id = ?", (state, message, _now(), ident))
    conn.commit()


def stop_asked(conn: sqlite3.Connection, ident: int) -> bool:
    row = conn.execute("SELECT stop FROM track_jobs WHERE id = ?", (ident,)).fetchone()
    return bool(row and row[0])


def fail_interrupted(conn: sqlite3.Connection) -> int:
    """Jobs left running by a worker that ended (a restart, a crash) end as failed; queued ones still run."""
    cur = conn.execute("UPDATE track_jobs SET state = 'failed', message = 'Cut off by a restart', finished_at = ? WHERE state = 'running'", (_now(),))
    conn.commit()
    return cur.rowcount


def prune(conn: sqlite3.Connection, keep: int = 200) -> None:
    conn.execute("DELETE FROM track_jobs WHERE state NOT IN ('queued', 'running') AND id NOT IN "
                 "(SELECT id FROM track_jobs ORDER BY id DESC LIMIT ?)", (keep,))
    conn.commit()


# ---------------------------------------------------------------- Stop in the bell, from the web app


def _stop_in_worker(conn: sqlite3.Connection, ref: str) -> bool:
    """The bell's Stop for a run the worker holds: the job whose process row this is gets its stop flag."""
    if not modules.is_enabled(MODULE):
        return False
    try:
        row = conn.execute("SELECT id FROM track_jobs WHERE state = 'running' AND ref = ? ORDER BY id DESC LIMIT 1", (ref,)).fetchone()
    except sqlite3.OperationalError:  # Curotrack's database is not attached
        return False
    if row is None:
        return False
    conn.execute("UPDATE track_jobs SET stop = 1 WHERE id = ?", (row[0],))
    conn.commit()
    return True


def set_ref(conn: sqlite3.Connection, ident: int, ref: str) -> None:
    """The bell's process ref of the run a job is in (several runs can follow one another in one job)."""
    conn.execute("UPDATE track_jobs SET ref = ? WHERE id = ?", (ref, ident))
    conn.commit()


notifications.register_remote_stop(_stop_in_worker)
