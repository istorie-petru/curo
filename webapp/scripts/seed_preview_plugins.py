#!/usr/bin/env python3
"""Give a preview's plugins something to show, so scripts/measure_windows.js can open their windows (István 2026-12-31): two feeds
(articles and webtoon-like pictures) and a collection in Feeds; a book, a series and a collection in Tracker; three songs and a playlist
in Music. Nothing is fetched: the feeds are read from text written here, and the songs are empty files whose tags are made up.

Usage, from webapp/ (./run.sh preview runs it on every start; it adds its things once, marked in app_meta):

    PYTHONPATH=src uv run python scripts/seed_preview_plugins.py DB_PATH [--force]

It refuses a database that is not a preview's (/tmp/...) unless --force is given.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

_args = [a for a in sys.argv[1:] if a != "--force"]
FORCE = "--force" in sys.argv[1:]
if not _args:
    sys.exit("Give the preview database's path.")
DB = Path(_args[0]).resolve()
if not str(DB).startswith("/tmp/") and not FORCE:
    sys.exit(f"{DB} is not a preview database under /tmp; refusing (pass --force to seed it anyway).")
for key in ("CC_FILES_DIR", "CURODAV_FILES_DIR", "CURODAV_DB_PATH", "CC_MUSIC_DIR"):
    os.environ.pop(key, None)  # files go beside the preview database, never into a real data folder
os.environ["CC_DB_PATH"] = str(DB)
os.environ["CC_SKIP_AUTH"] = "1"

from fastapi.testclient import TestClient

logging.getLogger("httpx").setLevel(logging.WARNING)

from src import db
from src.main import create_app
from src.plugins.curocast import feeds
from src.plugins.curosound import music

MARK = "preview_plugins_seeded"
FETCH = {"X-Requested-With": "fetch"}


def _rss(title: str, site: str, items: list[tuple[str, str]], pictures: bool = False) -> bytes:
    body = "".join(
        f"<item><title>{t}</title><link>{site}/{n}</link><guid>{site}/{n}</guid><pubDate>Wed, {20 + n} Dec 2026 09:00:00 GMT</pubDate>"
        f"<description><![CDATA[{'<img src=\"' + site + '/p' + str(n) + '.jpg\"/>' if pictures else ''}<p>{s}</p>]]></description></item>"
        for n, (t, s) in enumerate(items))
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>{title}</title><link>{site}</link>{body}</channel></rss>'.encode()


FEEDS = {
    "https://history.example.org/feed.xml": _rss("Istorie pe scurt", "https://history.example.org", [
        ("Marea Unire, pe zile", "Ce s-a întâmplat între 27 noiembrie și 1 decembrie 1918."),
        ("Cum citim o sursă primară", "Patru întrebări pentru orice document."),
        ("Atena și Sparta, altfel", "Două cetăți, două feluri de a fi cetățean.")]),
    "https://comics.example.org/rss": _rss("Benzi de duminică", "https://comics.example.org", [
        ("Episodul 12", "O nouă pagină."), ("Episodul 13", "Încă una.")], pictures=True),
}


def _fake_get(url: str, headers: dict[str, str]):
    if url in FEEDS:
        return 200, FEEDS[url], {"content-type": "application/rss+xml"}, url
    return 404, b"", {}, url


def _reader():
    tags = {"Apus.flac": ("Apus", "Ana Pop", "Lumini"), "Zori.flac": ("Zori", "Ana Pop", "Lumini"), "Drum.mp3": ("Drum", "Vânt", "Drum lung")}
    return lambda path: dict(zip(("title", "artist", "album"), tags.get(path.name, (path.stem, "", ""))), tracknumber="1", duration=181.0)


def main() -> None:
    with db.connect(DB) as conn:
        if conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (MARK,)).fetchone():
            return
    feeds.http_get = _fake_get  # the feeds come from FEEDS, never from the web
    music.reader = _reader
    with TestClient(create_app()) as c:
        def ok(r):
            if r.status_code >= 400:
                raise SystemExit(f"{r.request.method} {r.request.url.path}: {r.status_code} {r.text[:300]}")
            return r.json()

        # Feeds: two feeds and a collection holding both
        have = {f["url"]: f["uid"] for f in ok(c.get("/curocast/data/feeds", headers=FETCH))["items"]}  # a run cut short keeps what it made
        made = [have.get(url) or ok(c.post("/curocast/data/feeds", json={"url": url}, headers=FETCH))["uid"] for url in FEEDS]
        ok(c.patch(f"/curocast/data/feeds/{made[0]}", json={"keyword": "Istorie"}, headers=FETCH))
        r = c.post("/curocast/data/collections", json={"name": "Dimineața", "sources": made}, headers=FETCH)
        if r.status_code != 409:  # made by a run cut short
            ok(r)

        # Tracker: a book being read, a series planned, and a collection (marked alone, so a run cut short later adds them once)
        with db.connect(DB) as conn:
            if not conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (MARK + "_tracker",)).fetchone():
                from src import api_library, mcp_more

                book = api_library.save_entry(conn, entry={"type": "book", "title": "Istoria românilor", "authors": ["Neagu Djuvara"], "year": 1999})
                show = api_library.save_entry(conn, entry={"type": "tv", "title": "Chernobyl", "year": 2019})
                api_library.set_tracking(conn, uid=book["uid"], status="current", progress=120, progress_total=380, fill_dates=False)
                api_library.set_tracking(conn, uid=show["uid"], status="planned", fill_dates=False)
                mcp_more.save_collection(conn, {"name": "De citit iarna", "entries": [book["uid"], show["uid"]]})
                conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (MARK + "_tracker", time.strftime("%Y-%m-%d")))
                conn.commit()

        # Music: three songs in the music folder, read by the made-up reader, and a playlist of two
        root = music.folder()
        for rel in ("Ana Pop/Lumini/Apus.flac", "Ana Pop/Lumini/Zori.flac", "Vânt/Drum lung/Drum.mp3"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(b"\0" * 2048)
        with db.connect(DB) as conn:
            music.scan(conn, root, _reader())
            from src.plugins.curosound import listening

            listening.save_playlist(conn, {"name": "Seara", "tracks": ["Ana Pop/Lumini/Apus.flac", "Vânt/Drum lung/Drum.mp3"]})
            conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (MARK, time.strftime("%Y-%m-%d")))
            conn.commit()
    print("Plugin preview data: 2 feeds and a collection in Feeds, a book, a series and a collection in Tracker, 3 songs and a playlist in Music.")


if __name__ == "__main__":
    main()
