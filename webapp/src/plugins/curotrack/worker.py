"""Curotrack's worker: a process of its own that Curo starts while Curotrack is on and stops with it (module_workers).

It takes the jobs the web app queued in Curotrack's database (curotrack_jobs), one at a time, so a long Calibre import, a Library care
run or a music scan never runs inside the web app's process. A watcher thread passes the bell's Stop (the job row's flag) to the run,
which sees it between two steps as it always did (notifications.check), and keeps the row's `ref` on the run the bell shows.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ... import config, db, modules, notifications
from . import jobs as curotrack_jobs
from ...log import get_logger

logger = get_logger(__name__)


def _library(conn, job: dict[str, Any]) -> str:
    from . import media_calibre_audit

    name = str(job["args"].get("job", ""))
    if name not in media_calibre_audit.JOBS and name not in media_calibre_audit.BACKGROUND:  # a music scan queued before Curo 7 (MG-10)
        return "Not a Tracker job"
    media_calibre_audit.run_job(conn, name)
    return ""


def _care(conn, job: dict[str, Any]) -> str:
    from . import plack_care

    uids = job["args"].get("uids")
    return plack_care.run(conn, uids, lambda done, total, note="": curotrack_jobs.progress(conn, job["id"], done, total, note))


def _pull(conn, job: dict[str, Any]) -> str:
    from . import media_books

    media_books.pull(conn, force=bool(job["args"].get("force")))
    return ""


def _links(conn, job: dict[str, Any]) -> str:
    from . import seasons_links

    return seasons_links.check(conn, lambda done, total, note="": curotrack_jobs.progress(conn, job["id"], done, total, note))


HANDLERS: dict[str, Callable[[Any, dict[str, Any]], str]] = {"library": _library, "care": _care, "pull": _pull, "links": _links}


def _watch(path: Path, ident: int, done: threading.Event, pause: float) -> None:
    """Until the job ends: passes a Stop asked on its row to the run in this process, and notes which run the bell shows."""
    ref = ""
    while not done.wait(pause):
        try:
            with db.connect(path, reuse_schema=True) as conn:
                running = next(iter(notifications._stops), "")
                if running and running != ref:
                    curotrack_jobs.set_ref(conn, ident, running)
                    ref = running
                if curotrack_jobs.stop_asked(conn, ident):
                    for event in list(notifications._stops.values()):
                        event.set()
        except Exception:  # noqa: BLE001  the watcher must never take the job down
            logger.exception("Tracker worker: watching job %s", ident)


def run_one(path: Path, pause: float = 1.0) -> bool:
    """Takes and runs the oldest queued job; False when there was none."""
    with db.connect(path, reuse_schema=True) as conn:
        modules.load_stored(conn)
        job = curotrack_jobs.take(conn)
        if job is None:
            return False
        handler = HANDLERS.get(job["kind"])
        if handler is None:
            curotrack_jobs.finish(conn, job["id"], "failed", f"Unknown job {job['kind']}")
            return True
        done = threading.Event()
        watcher = threading.Thread(target=_watch, args=(path, job["id"], done, pause), daemon=True, name="curotrack-watch")
        watcher.start()
        try:
            message = handler(conn, job)
            curotrack_jobs.finish(conn, job["id"], "stopped" if curotrack_jobs.stop_asked(conn, job["id"]) else "done", message or "")
        except notifications.Stopped:
            curotrack_jobs.finish(conn, job["id"], "stopped", notifications.STOPPED)
        except Exception as exc:  # noqa: BLE001  a failed job is reported on its row and in the log, the worker goes on
            logger.exception("Tracker job %s (%s) failed", job["id"], job["kind"])
            curotrack_jobs.finish(conn, job["id"], "failed", str(exc))
        finally:
            done.set()
            watcher.join(timeout=pause * 2)
        return True


def main(pause: float = 1.0) -> None:
    path = config.load_settings().db_path
    parent = os.getppid()
    try:  # at the app's start the database may be busy with its migrations: a failure here must not end the worker
        with db.connect(path) as conn:
            curotrack_jobs.fail_interrupted(conn)
            curotrack_jobs.prune(conn)
    except Exception:
        logger.exception("Tracker worker: the jobs cut off by a restart could not be marked failed")
    while os.getppid() == parent:
        try:
            busy = run_one(path, pause)
        except Exception:
            logger.exception("Tracker worker")
            busy = False
        if not busy:
            time.sleep(pause)


WORKER = modules.register_worker(modules.Worker(curotrack_jobs.MODULE, (sys.executable, "-m", f"{__package__}.worker"),
                                       cwd=str(Path(__file__).resolve().parents[3])))


if __name__ == "__main__":
    main()
