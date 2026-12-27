"""Fills a scratch Curo database with what core/sdk's ContractTest asks of a server, and writes the JSON it reads.

Run by tools/contract_server.sh (never by hand against real data): a seeded preview database (webapp/scripts/seed_preview.py)
gains a book with a PDF edition and a twin to be refused as a duplicate, two habits (h1 daily, h2 three times a week), the tags
Study and Home in two spaces, a repeating event, two songs and one token per phone app with that app's own scopes.

    PYTHONPATH=src python ../android/tools/contract_seed.py <db> <out.json>
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from src import access_tokens, db, music, tags
from src.db import citation_library

PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Count 0/Kids[]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def songs(folder: Path) -> None:
    """Two short songs with real tags and a cover, made by ffmpeg."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, title, genre in (("a.mp3", "Morning", "Jazz"), ("b.mp3", "Evening", "Pop")):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                        "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1", "-frames:v", "1", "-map", "0:a", "-map", "1:v",
                        "-c:v", "mjpeg", "-disposition:v", "attached_pic", "-id3v2_version", "3",
                        "-metadata", f"title={title}", "-metadata", "artist=Mira", "-metadata", "album=Days",
                        "-metadata", f"genre={genre}", str(folder / name)], check=True)


def main(path: str, out: str) -> None:
    with db.connect(Path(path)) as conn:
        seed(conn, out)


def seed(conn, out: str) -> None:
    tags.add_tag(conn, "Study", "Personal")
    tags.add_tag(conn, "Home", "Hobbies")
    for uid, title, rule, per in (("h1", "Read", "FREQ=DAILY", 1), ("h2", "Run", "FREQ=WEEKLY", 3)):
        db.upsert_task(conn, {"uid": uid, "title": title, "description": "", "status": "active", "tags": [], "is_habit": 1,
                              "recurrence": rule, "habits_per_period": per, "target_per_day": 1, "created_at": now()})
    book = db.upsert_citation(conn, {"type": "book", "title": "The phone book", "authors": [{"family": "Pop", "given": "Ana"}], "year": "2001"})
    db.upsert_citation(conn, {"type": "book", "title": "A book", "authors": [{"family": "Pop", "given": "Ana"}], "year": "2001"})
    edition = citation_library.save_edition(conn, book, {"publisher": "Edi", "isbn": "9780000000002", "year": "2001"})
    problem = citation_library.set_edition_file(conn, edition, PDF, "book.pdf")
    assert problem is None, problem
    for week in range(6):  # a series kept as one row per date, as Curo keeps classes and seminars
        day = (date.today() + timedelta(weeks=week)).isoformat()
        db.upsert_event(conn, {"uid": f"seminar-{week}", "series_uid": "seminar", "title": "Seminar", "description": "", "start_at": f"{day}T10:00",
                               "end_at": f"{day}T11:00", "all_day": 0, "location": "", "status": "confirmed", "tags": [], "created_at": now()})
    root = music.folder()
    songs(root)
    music.scan(conn, root, music.reader())
    tokens = {key: secret for key, (_uid, secret) in access_tokens.create_all_app_tokens(conn).items()}
    conn.commit()
    Path(out).write_text(json.dumps({**tokens, "book": book, "edition": edition}, indent=1))
    print(f"seeded: tokens for {', '.join(tokens)}, book {book}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
