"""A note as a PDF, built by Documents on the server (Curo 6, István 2026-12-27: "easy pdf export via the server as backend").

The server builds the note it already has (the Notes folder syncs both ways), with the citations, the bibliography and the
theme set on the web; the PDF comes back and is saved beside the note, as <note>.pdf, then opened. Offline there is no PDF:
the caller says so. `api` is the one seam: a later local texign answers build, job and file_content the same way.
canon: 16. Documents (Texign)
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

from .store import Note

SETTLE_S = 15  # Syncthing sends a change after about ten seconds: a note saved just now waits that long before the build
WAIT_S = 300  # a long thesis with figures takes a minute or two; past this the build is left running on the server
POLL_S = 1.5


class BuildFailed(Exception):
    """Documents answered, and the build did not end in a PDF: the message is the server's."""


def spec(note: Note) -> dict:
    """One note as an article. The server finds it by its uid when the note has one, else by its title."""
    uid = str(note.meta.get("uid") or "").strip()
    return {"doc_class": "article", "title": note.title, "sources": [{"note": uid or note.title}]}


def target(note: Note) -> Path:
    return note.path.with_suffix(".pdf")


def build(api: Any, note: Note, sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
          wait_s: float = WAIT_S, now: Callable[[], float] = time.time) -> Path:
    """Asks the server to build the note, waits for the job, saves the PDF beside the note and answers its path."""
    try:
        fresh = SETTLE_S - (now() - note.path.stat().st_mtime)
    except OSError:
        fresh = 0
    if fresh > 0:  # the server builds the copy it has: give the last save time to reach it
        sleep(fresh)
    job = api.build(body=spec(note))
    end = clock() + wait_s
    while job.get("state") in ("queued", "running"):
        if clock() >= end:
            raise BuildFailed("Still building on the server; the PDF will be in Documents")
        sleep(POLL_S)
        job = api.job(str(job["id"]))
    if job.get("state") != "done" or not job.get("file"):
        raise BuildFailed(str(job.get("error") or "The build did not finish"))
    data = api.file_content(path=job["file"])
    if not isinstance(data, (bytes, bytearray)) or not bytes(data[:5]) == b"%PDF-":
        raise BuildFailed("The server did not send a PDF")
    out = target(note)
    tmp = out.with_name(f".{out.name}.part")
    tmp.write_bytes(bytes(data))
    tmp.replace(out)
    return out
