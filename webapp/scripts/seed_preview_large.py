#!/usr/bin/env python3
"""Fill a preview database with a large made-up Tracker library, to measure speed at a real size (Curo 7, TR-1 and TR-2).

About 5,000 entries across books, comics, manga, films, series, anime, and games, 1,000 made-up authors, statuses,
scores, dates, genres, 50 collections (hand-picked and smart) and a small cover for most entries. Every name is invented
from syllables: no real title, author or person.

Usage, from webapp/:

    PYTHONPATH=src uv run python scripts/seed_preview_large.py DB_PATH [--entries N] [--force]

It refuses a database that is not a preview's (/tmp/...) unless --force is given, and adds its library once (app_meta).
"""

from __future__ import annotations

import io
import logging
import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

from src import db
from src.plugins.curotrack import media_db, plack_collections

MARK = "preview_large_library_seeded"
KINDS = [("book", 0.43), ("manga", 0.12), ("comic", 0.06), ("film", 0.14), ("tv", 0.10), ("anime", 0.10), ("game", 0.05)]
STATUSES = ["planned", "current", "finished", "finished", "finished", "paused", "dropped"]
GENRES = ["Adventure", "Comedy", "Drama", "Fantasy", "History", "Horror", "Mystery", "Romance", "Science fiction", "Thriller"]
SYL = ["ka", "lo", "mi", "ren", "sa", "tor", "vi", "del", "an", "bru", "cel", "dor", "e", "fin", "gal", "har", "is", "jo", "mar", "nor",
       "os", "pel", "qui", "ros", "tem", "ul", "var", "wen", "yl", "zo"]
WORDS = ["river", "house", "winter", "letters", "garden", "stone", "night", "road", "salt", "glass", "harbour", "song", "map", "lantern",
         "city", "orchard", "bridge", "silence", "clock", "island", "archive", "mirror", "wind", "tower", "field"]


def name(rng: random.Random) -> str:
    return "".join(rng.choice(SYL) for _ in range(rng.randint(2, 3))).capitalize()


def title(rng: random.Random) -> str:
    shape = rng.randint(0, 3)
    a, b = rng.choice(WORDS), rng.choice(WORDS)
    return [f"The {a} of {b}", f"{a.capitalize()} and {b}", f"A {a} in the {b}", f"{name(rng)}'s {a}"][shape]


def cover(rng: random.Random) -> bytes:
    """A cover about the size and weight of a looked-up one (600x900, ~100 KB): a coloured field with grain, which does not
    compress away, so cover timings mean what they would on a real library."""
    tint = Image.new("RGB", (600, 900), tuple(rng.randint(40, 200) for _ in range(3)))
    grain = Image.effect_noise((600, 900), 48).convert("RGB")
    picture = Image.blend(tint, grain, 0.35)
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=85)
    return out.getvalue()


def fill(conn, entries: int = 5000, seed: int = 7, covers: bool = True) -> int:
    """Adds `entries` made-up Tracker entries with covers, genres and 50 collections to an open database. Also used by the
    speed check (scripts/measure.py --check, without cover files), so Tracker's routes are held to their budget at a real size."""
    rng = random.Random(seed)
    authors = [{"given": name(rng), "family": name(rng)} for _ in range(1000)]
    kinds = [k for k, _ in KINDS]
    weights = [w for _, w in KINDS]
    today = date.today()
    folder = media_db.covers_dir(conn)
    folder.mkdir(parents=True, exist_ok=True)
    uids: list[str] = []
    rows = []
    for i in range(entries):
        kind = rng.choices(kinds, weights)[0]
        status = rng.choice(STATUSES)
        added = today - timedelta(days=rng.randint(0, 900))
        uid = f"large-{i:05d}"
        rows.append((uid, kind, title(rng), [rng.choice(authors) for _ in range(rng.randint(1, 2))], str(rng.randint(1950, 2026)), status,
                     rng.choice([None, None, rng.randint(40, 100)]), added.isoformat(), rng.sample(GENRES, rng.randint(0, 3))))
        uids.append(uid)
    for uid, kind, name_, people, year, status, score, added, genres in rows:
        db.upsert_citation(conn, {"uid": uid, "type": kind, "title": name_, "authors": people, "year": year, "status": status,
                                  "score": score, "created_at": added + "T10:00:00+00:00",
                                  "progress": rng.randint(0, 20) if status == "current" else 0,
                                  "started_on": added if status != "planned" else "",
                                  "finished_on": (date.fromisoformat(added) + timedelta(days=rng.randint(1, 60))).isoformat() if status == "finished" else ""})
        db.set_citation_genres(conn, uid, genres)
    # covers: most entries have one, like a library that was looked up
    for uid in uids:
        if rng.random() < 0.85 and covers:
            file = f"{uid}-fetched-{rng.getrandbits(40):010x}.jpg"
            (folder / file).write_bytes(cover(rng))
            conn.execute("UPDATE citations SET cover_fetched = ? WHERE uid = ?", (file, uid))
    conn.commit()
    for n in range(40):
        plack_collections.save(conn, {"name": f"{rng.choice(WORDS).capitalize()} shelf {n + 1}", "entries": rng.sample(uids, min(len(uids), rng.randint(10, 300)))})
    for genre in GENRES:
        plack_collections.save(conn, {"name": f"All {genre.lower()}", "rules": {"genre": genre}})
    db.set_app_meta(conn, MARK, "1")
    conn.commit()
    return entries


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv[1:]
    entries = int(sys.argv[sys.argv.index("--entries") + 1]) if "--entries" in sys.argv else 5000
    args = [a for a in args if a != str(entries)]
    if not args:
        sys.exit("Give the preview database's path.")
    path = Path(args[0]).resolve()
    if not str(path).startswith("/tmp/") and not force:
        sys.exit(f"{path} is not a preview database under /tmp; refusing (pass --force to seed it anyway).")
    for key in ("CC_FILES_DIR", "CURODAV_FILES_DIR", "CURODAV_DB_PATH"):
        os.environ.pop(key, None)
    os.environ["CC_DB_PATH"] = str(path)
    os.environ["CC_SKIP_AUTH"] = "1"
    logging.getLogger("httpx").setLevel(logging.WARNING)
    from fastapi.testclient import TestClient

    from src.main import create_app

    with db.connect(path) as conn:
        db.init_schema(conn)
        if db.get_app_meta(conn, MARK) and not force:
            print("Large Tracker library already there.")
            return
    with TestClient(create_app(), base_url="http://localhost", client=("127.0.0.1", 50000)) as c:  # the app makes every plugin's tables
        with db.connect(c.app.state.settings.db_path) as conn:
            fill(conn, entries)
    print(f"Large Tracker library: {entries} entries, 1000 authors, 50 collections.")


if __name__ == "__main__":
    main()
