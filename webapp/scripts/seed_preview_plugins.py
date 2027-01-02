#!/usr/bin/env python3
"""Give a preview's plugins something to show, so scripts/measure_windows.js can open their windows (István 2026-12-31): two feeds
(articles and webtoon-like pictures) and a collection in Feeds; a book, a series and a collection in Tracker; three songs and a playlist
in Music; two accounts, two months of spending and a limit in Money (WS-2, so Transactions, Accounts and Insights are not empty). Nothing is fetched: the feeds are read from text written here, and the songs are empty files whose tags are made up.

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


def _money(conn) -> None:
    """Made through api_finance, the phone's way in, under fixed uids, so the numbers are the same on every preview."""
    import datetime
    import uuid

    from src import api_finance, clock

    uid = lambda name: str(uuid.uuid5(uuid.NAMESPACE_URL, "preview-money/" + name))
    made = clock.now().isoformat(timespec="seconds")
    for name, color, icon in (("Casă", "orange", "home"), ("Mâncare", "green", "shopping-cart"), ("Transport", "blue", "map-pin"),
                              ("Cărți", "slate", "book"), ("Ieșiri", "purple", "coffee"), ("Salariu", "teal", "wallet")):
        if not db.get_label_config(conn, name):  # a transaction keeps only tags that exist
            db.upsert_label_config(conn, {"name": name, "color": color, "icon": icon, "created_at": made})  # no group: Home's tabs stay as they were
    today = clock.today()
    start = (today.replace(day=1) - datetime.timedelta(days=1)).replace(day=1)  # the first of last month
    bank = api_finance.add_account(conn, {"uid": uid("bank"), "name": "ING", "type": "bank", "currency": "RON",
                                          "opening_balance": 420000, "opening_date": start.isoformat()})["uid"]
    cash = api_finance.add_account(conn, {"uid": uid("cash"), "name": "Cash", "type": "cash", "currency": "RON",
                                          "opening_balance": 35000, "opening_date": start.isoformat()})["uid"]
    # (day of the month, what, account, type, amount in bani, tags), repeated for last month and this one up to today
    month = [(1, "Chirie", bank, "expense", 180000, ["Casă"]), (3, "Kaufland", bank, "expense", 31245, ["Mâncare"]),
             (5, "Abonament STB", bank, "expense", 8000, ["Transport"]), (8, "Piață", cash, "expense", 6450, ["Mâncare"]),
             (10, "Salariu", bank, "income", 520000, ["Salariu"]), (11, "Cărturești", bank, "expense", 12990, ["Cărți"]),
             (12, "Retragere numerar", bank, "transfer", 30000, []), (14, "Lidl", bank, "expense", 18720, ["Mâncare"]),
             (17, "Digi", bank, "expense", 5500, ["Casă"]), (20, "Cafea cu Mihai", cash, "expense", 2800, ["Ieșiri"]),
             (23, "Enel", bank, "expense", 21430, ["Casă"]), (26, "Kaufland", bank, "expense", 27810, ["Mâncare"])]
    for first in (start, today.replace(day=1)):
        for day, what, account, kind, amount, tags in month:
            when = first.replace(day=day)
            if when > today:
                continue
            body = {"uid": uid(f"{when}-{what}"), "date": when.isoformat(), "description": what, "account_uid": account, "type": kind,
                    "amount": amount, "tags": tags}
            if kind == "transfer":
                body["to_account_uid"] = cash
            api_finance.add_transaction(conn, body)
    api_finance.set_limit(conn, {"tag": "Mâncare", "amount": 100000, "currency": "RON"})


def _tracker_year(conn) -> None:
    """Tracker, a year of reading and watching (WS-1, for the website's pictures): finished books and films with ratings, a series
    and an anime under way (marked alone)."""
    from src import api_library

    if conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (MARK + "_tracker_year",)).fetchone():
        return
    year = [("book", "The Name of the Rose", ["Umberto Eco"], 1980, "finished", 5, "2026-03-14"),
            ("book", "SPQR", ["Mary Beard"], 2015, "finished", 4, "2026-06-02"),
            ("book", "The Guns of August", ["Barbara W. Tuchman"], 1962, "finished", 4.5, "2026-09-20"),
            ("book", "Pride and Prejudice", ["Jane Austen"], 1813, "current", None, ""),
            ("film", "The Seventh Seal", ["Ingmar Bergman"], 1957, "finished", 5, "2026-02-08"),
            ("film", "Andrei Rublev", ["Andrei Tarkovsky"], 1966, "finished", 4.5, "2026-11-11"),
            ("film", "Paths of Glory", ["Stanley Kubrick"], 1957, "planned", None, ""),
            ("tv", "Rome", [], 2005, "current", None, ""),
            ("anime", "Vinland Saga", [], 2019, "current", None, "")]
    for kind, title, authors, when, status, rating, finished in year:
        uid = api_library.save_entry(conn, entry={"type": kind, "title": title, "authors": authors, "year": when})["uid"]
        api_library.set_tracking(conn, uid=uid, status=status, rating=rating, finished_on=finished or None,
                                 progress=4 if kind in ("tv", "anime") and status == "current" else 210 if status == "current" else None,
                                 progress_total=10 if kind == "tv" else 24 if kind == "anime" else 432 if status == "current" else None, fill_dates=False)
    conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (MARK + "_tracker_year", time.strftime("%Y-%m-%d")))
    conn.commit()


def main() -> None:
    with db.connect(DB) as conn:
        done = conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (MARK,)).fetchone()
        money_done = conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (MARK + "_money",)).fetchone()
        year_done = conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (MARK + "_tracker_year",)).fetchone()
    if done and money_done and year_done:
        return
    feeds.http_get = _fake_get  # the feeds come from FEEDS, never from the web
    music.reader = _reader
    with TestClient(create_app()) as c:
        def ok(r):
            if r.status_code >= 400:
                raise SystemExit(f"{r.request.method} {r.request.url.path}: {r.status_code} {r.text[:300]}")
            return r.json()

        if done:  # a preview seeded before Money (WS-2) or Tracker's year (WS-1) were: add only those
            with db.connect(DB) as conn:
                if not money_done:
                    _money(conn)
                    conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (MARK + "_money", time.strftime("%Y-%m-%d")))
                    conn.commit()
                _tracker_year(conn)
            print("Plugin preview data: Money's spending and Tracker's year added.")
            return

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

        with db.connect(DB) as conn:
            _tracker_year(conn)

        # Money: a bank account and cash in lei, two months of everyday spending, a salary and a limit (marked alone)
        with db.connect(DB) as conn:
            if not conn.execute("SELECT 1 FROM app_meta WHERE key = ?", (MARK + "_money",)).fetchone():
                _money(conn)
                conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (MARK + "_money", time.strftime("%Y-%m-%d")))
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
    print("Plugin preview data: 2 feeds and a collection in Feeds, a book, a series and a collection in Tracker, 3 songs and a playlist in Music, 2 accounts and two months of spending in Money.")


if __name__ == "__main__":
    main()
