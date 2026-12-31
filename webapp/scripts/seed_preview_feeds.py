#!/usr/bin/env python3
"""Fill a preview database with three made-up feeds, so Feeds has something to show in a preview and in the website's screenshots.

The feeds and their articles are invented (no real site, no real person) and are read from the text below, never fetched: a preview
works offline. Each article is dated a few hours or days before now, so Unread always looks current.

Usage, from webapp/ (./run.sh preview runs it on every start; it adds its feeds once, marked in app_meta):

    PYTHONPATH=src uv run python scripts/seed_preview_feeds.py DB_PATH [--force]

It refuses a database that is not a preview's (/tmp/...) unless --force is given.
"""

from __future__ import annotations

import os
import sys
from datetime import timedelta
from email.utils import format_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_args = [a for a in sys.argv[1:] if a != "--force"]
FORCE = "--force" in sys.argv[1:]
if not _args:
    sys.exit("Give the preview database's path.")
DB = Path(_args[0]).resolve()
if not str(DB).startswith("/tmp/") and not FORCE:
    sys.exit(f"{DB} is not a preview database under /tmp; refusing (pass --force to seed it anyway).")
for key in ("CC_FILES_DIR", "CURODAV_FILES_DIR", "CURODAV_DB_PATH"):
    os.environ.pop(key, None)
os.environ["CC_DB_PATH"] = str(DB)
os.environ["CC_SKIP_AUTH"] = "1"

import logging

from fastapi.testclient import TestClient

logging.getLogger("httpx").setLevel(logging.WARNING)

from src import clock, db
from src.main import create_app
from src.plugins.curocast import feeds

MARK = "preview_feeds_seeded"

# (address, title, keyword, articles [(hours ago, title, summary)])
FEEDS = [
    ("https://field-notes.example/feed.xml", "Field Notes", "History", [
        (11, "What a parish register can tell you", "Births, marriages and burials are only the start. Margins hold weather, prices and gossip."),
        (18, "Reading handwriting from 1600", "Five letter shapes that trip up every beginner, and how to tell them apart."),
        (52, "A map that was never finished", "Why a surveyor stopped halfway, and what the blank half says about the war."),
    ]),
    ("https://slow-kitchen.example/rss", "Slow Kitchen", "Home", [
        (12, "A winter soup for busy weeks", "One pot, four days of lunches."),
        (19, "Bread without a mixer", "Time does the work."),
    ]),
    ("https://classroom-desk.example/feed", "The Classroom Desk", "Teaching", [
        (18, "Starting a lesson with an object", "A coin, a ticket, a shard of pottery: let the class ask the questions first."),
        (40, "Marking less, teaching more", "Short written feedback that pupils actually read."),
    ]),
]


def _rss(address: str, title: str, articles: list[tuple[int, str, str]]) -> bytes:
    now = clock.now()
    site = address.rsplit("/", 1)[0]
    items = "".join(
        f"<item><title>{name}</title><link>{site}/{i}</link><guid>{site}/{i}</guid>"
        f"<pubDate>{format_datetime(now - timedelta(hours=ago))}</pubDate><description>{summary}</description></item>"
        for i, (ago, name, summary) in enumerate(articles))
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>{title}</title><link>{site}</link>{items}</channel></rss>'.encode()


def main() -> None:
    with db.connect(DB) as conn:
        db.init_schema(conn)
        if db.get_app_meta(conn, MARK) and not FORCE:
            print("Feeds preview data already there.")
            return
    pages = {address: _rss(address, title, articles) for address, title, _, articles in FEEDS}

    def offline(url: str, headers: dict[str, str]) -> tuple[int, bytes, dict[str, str], str]:
        if url in pages:
            return 200, pages[url], {"content-type": "application/rss+xml"}, url
        return 404, b"", {}, url

    with TestClient(create_app(), base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
        with db.connect(c.app.state.settings.db_path) as conn:
            for address, title, keyword, _ in FEEDS:
                try:
                    feeds.add_source(conn, address, {"title": title, "keyword": keyword}, get=offline)
                except feeds.FeedsError:  # already followed (a --force run over an earlier seed)
                    continue
            db.set_app_meta(conn, MARK, "1")
            conn.commit()
    print(f"Feeds preview data: {len(FEEDS)} made-up feeds with {sum(len(f[3]) for f in FEEDS)} articles.")


if __name__ == "__main__":
    main()
