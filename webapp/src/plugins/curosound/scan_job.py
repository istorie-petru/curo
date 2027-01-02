"""Reading the music folder again in the background: after a sync, after "Scan the music folder", or when Music opens with songs
waiting to be read. One scan at a time; one asked for during a scan runs once after it. Tracker's job runner ran it until Curo 7;
Music runs its own now, so it works with Tracker off (MG-10)."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from . import music
from ... import clock, db, notifications
from ...log import get_logger

log = get_logger(__name__)

KEY = "music_scan_job"  # app_meta: the last scan's state, read by Music's page (listening.library)
REF = "music:scan"  # the bell's row
LABEL = "Scanning music"
SETTINGS = "/settings/web-apps/sound"
# A scan that found nothing ends without a word, so no toast and no row in the bell (István 2026-12-13: "Scanning music · 0 added,
# 0 changed, 0 removed" came far too often, after every sync).
QUIET = "Nothing new"
_guard = threading.Lock()
_jobs: dict[str, dict[str, bool]] = {}  # per database file: a scan of one never stands in for a scan of another


def _path(conn: sqlite3.Connection) -> str:
    row = conn.execute("PRAGMA database_list").fetchone()
    return row[2] if row and row[2] else ""


def state(conn: sqlite3.Connection) -> dict[str, Any]:
    try:
        kept = json.loads(db.get_app_meta(conn, KEY) or "{}")
    except ValueError:
        return {}
    if kept.get("state") == "running" and not _jobs.get(_path(conn), {}).get("running"):  # Curo restarted in the middle of it
        kept.update(state="failed", message="Interrupted by a restart. Run it again")
    return kept


def reading(conn: sqlite3.Connection) -> bool:
    return state(conn).get("state") == "running"


def _set(conn: sqlite3.Connection, st: str, message: str = "", done: int = 0, total: int = 0, quiet: bool = False) -> None:
    db.set_app_meta(conn, KEY, json.dumps({"state": st, "label": LABEL, "message": message, "done": done, "total": total,
                                           "at": clock.now().isoformat(timespec="seconds")}))
    if quiet:
        notifications.forget(conn, REF)
        return
    notifications.report(conn, REF, LABEL, st, done, total, message=message, kind="library", url=SETTINGS)
    if st == "failed":
        notifications.problem(conn, f"{LABEL} failed", message, SETTINGS)


def scan(conn: sqlite3.Connection) -> str:
    """One scan, reporting how far it is; the answer is what it found, or QUIET."""
    root, read = music.folder(), music.reader()
    if root is None or read is None:
        raise ValueError("The music folder is not ready")
    seen = {"n": -1}

    def report(done: int, total: int) -> None:
        notifications.check(REF)  # the bell's Stop ends the scan here, between two songs
        if done == total or done - seen["n"] >= max(1, total // 100):
            seen["n"] = done
            _set(conn, "running", f"{done} of {total}", done, total)

    r = music.scan(conn, root, read, report)
    music.warm_covers(conn)  # in the background, after every scan: new albums' covers are ready before anyone looks
    if not any(r[k] for k in ("added", "changed", "moved", "removed", "unreadable")):
        return QUIET
    return f"{r['added']} added, {r['changed']} changed, {r['removed']} removed" + (f", {r['unreadable']} unreadable" if r["unreadable"] else "")


def run(conn: sqlite3.Connection) -> None:
    """One scan with its state and bell row; a failure is reported, never raised."""
    try:
        with notifications.stoppable(REF):
            _set(conn, "running")
            message = scan(conn)
        total = state(conn).get("total", 0)
        _set(conn, "done", message, total, total, quiet=message == QUIET)
    except notifications.Stopped:
        kept = state(conn)
        _set(conn, "stopped", notifications.STOPPED, kept.get("done", 0), kept.get("total", 0))
    except Exception as exc:  # noqa: BLE001  a failed scan is reported in the bell and on Music's settings
        log.exception("The music scan failed")
        _set(conn, "failed", str(exc))


def start(conn: sqlite3.Connection) -> bool:
    """Starts a scan in the background; asked during one, it runs once more after. An in-memory database scans at once."""
    path = _path(conn)
    if not path:
        run(conn)
        return True
    with _guard:
        job = _jobs.setdefault(path, {"running": False, "again": False})
        if job["running"]:
            job["again"] = True
            return True
        job["running"] = True
    _set(conn, "running")

    def work() -> None:
        while True:
            try:
                with db.connect(Path(path)) as c:
                    run(c)
            except Exception:  # noqa: BLE001
                log.exception("The music scan could not start")
            with _guard:
                if not job["again"]:
                    job["running"] = False
                    return
                job["again"] = False

    threading.Thread(target=work, daemon=True, name="music-scan").start()
    return True
