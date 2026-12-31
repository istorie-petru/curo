"""scripts/seed_preview_large.py (Curo 7, TR-1): the made-up Tracker library of thousands that the speed check and the
browser measures run on. Runs it for real on a small size, so a schema change that breaks it shows up here."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from src import db

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "seed_preview_large.py"


def _run(*args):
    return subprocess.run([sys.executable, str(_SCRIPT), *args], capture_output=True, text=True)


def test_fills_a_tracker_library_with_covers_and_collections_once(tmp_path):
    path = tmp_path / "large.sqlite"
    first = _run(str(path), "--entries", "120")
    assert first.returncode == 0, first.stderr
    assert "120 entries" in first.stdout
    with db.connect(path) as conn:
        from src.plugins.curotrack import media_db, plack_web

        library = plack_web.library(conn)
        assert len(library["items"]) == 120
        assert {i["type"] for i in library["items"]} <= {"book", "manga", "comic", "film", "tv", "anime", "game"}
        assert len(library["collections"]) == 50
        smart = [c for c in library["collections"] if c["rules"]]
        assert len(smart) == 10 and any(c["entries"] for c in smart)
        assert len(list(media_db.covers_dir(conn).glob("large-*.webp"))) > 60
    again = _run(str(path), "--entries", "120")
    assert again.returncode == 0 and "already there" in again.stdout


def test_refuses_a_database_outside_tmp():
    found = _run("/srv/curo/curo.sqlite")
    assert found.returncode != 0 and "refusing" in found.stderr
