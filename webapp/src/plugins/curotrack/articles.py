"""Articles beside Books (Curo 7, István 2027-01-02): a journal or conference paper is its own kind in Tracker, kept with its PDF.

The kind is set by hand first (the entry's Kind row, or the AI connector), and a person's choice is never moved again
(api_library.kinds_set_by_hand). A PDF dropped into Tracker tells what it is by itself: a DOI on its first pages makes it an
article and Crossref fills its journal, volume, issue and page range; without one, Library care's rule (off by default) makes
one shorter than its page limit an article. The same rule lists the books already held that are that short, for one Undo.
TR-3 stays for web articles, which live in Feeds.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sqlite3
from pathlib import Path
from typing import Any

from ... import api_library, db
from ...log import get_logger
from . import media_metadata

log = get_logger("media")

ARTICLE = "article-journal"
RULE_KEY = "tracker_articles_rule"
DEFAULT_PAGES = 60
MOST_PAGES = 2000
FIRST_PAGES = 2  # a paper prints its DOI on its first page, sometimes the second
DOI = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>,;]+)", re.I)
# A DOI that carries an ISBN is a book's or a chapter's (Springer, De Gruyter): never an article by its DOI alone.
BOOK_DOI = re.compile(r"^10\.\d{4,9}/97[89][\d-]{10,}", re.I)


# ---- the rule in Library care
def rule(conn: sqlite3.Connection) -> dict[str, Any]:
    try:
        got = json.loads(db.get_app_meta(conn, RULE_KEY) or "{}")
    except ValueError:
        got = {}
    got = got if isinstance(got, dict) else {}
    pages = got.get("pages")
    return {"on": bool(got.get("on")), "pages": pages if isinstance(pages, int) and 1 <= pages <= MOST_PAGES else DEFAULT_PAGES}


def set_rule(conn: sqlite3.Connection, changes: dict[str, Any]) -> dict[str, Any]:
    now = rule(conn)
    if changes.get("on") is not None:
        now["on"] = bool(changes["on"])
    if changes.get("pages") is not None:
        pages = changes["pages"]
        if not isinstance(pages, int) or isinstance(pages, bool) or not 1 <= pages <= MOST_PAGES:
            raise ValueError(f"The page limit is a whole number from 1 to {MOST_PAGES}")
        now["pages"] = pages
    db.set_app_meta(conn, RULE_KEY, json.dumps(now))
    return now


def pages_of(c: dict[str, Any], total: int = 0) -> int:
    """How many pages an entry has: its count (the reader's or one typed), else a plain number in its pages detail."""
    if total:
        return total
    text = str(c.get("pages") or "").strip()
    return int(text) if text.isdigit() else 0


def short_books(conn: sqlite3.Connection) -> dict[str, Any]:
    """The books shorter than the rule's limit that nobody set by hand, for Library care's Articles; none while the rule is off."""
    now = rule(conn)
    if not now["on"]:
        return {"items": [], "rule": now}
    by_hand = api_library.kinds_set_by_hand(conn)
    out = []
    for c in db.list_citations(conn):
        if c["type"] != "book" or c["uid"] in by_hand:
            continue
        pages = pages_of(c, int(c.get("progress_total") or 0))
        if 0 < pages < now["pages"]:
            out.append({"uid": c["uid"], "title": c["title"], "authors": [" ".join(x for x in (a.get("given", ""), a.get("family", "")) if x) for a in c.get("authors") or []],
                        "pages": pages})
    out.sort(key=lambda x: (x["pages"], x["title"].lower()))
    return {"items": out, "rule": now}


def make_articles(conn: sqlite3.Connection, uids: list[str], kind: str = ARTICLE) -> dict[str, Any]:
    """Moves the entries to Articles (or back to Books with kind "book"), one Undo for all; the rule's move is not a choice
    by hand, so Undo lists them again."""
    from . import plack_care

    if kind not in (ARTICLE, "book"):
        raise ValueError("An entry moves between Books and Articles here")
    uids = [u for u in dict.fromkeys(uids) if db.get_citation_raw(conn, u) is not None]
    if not uids:
        raise ValueError("Nothing to move")

    def change() -> None:
        for uid in uids:
            api_library.save_entry(conn, entry={"type": kind}, uid=uid, allow_duplicate=True)
            api_library.kind_set_by_hand(conn, uid, False)

    label = "articles" if kind == ARTICLE else "books"
    summary = f"{len(uids)} entries made {label}" if len(uids) > 1 else f"Made {label[:-1]}: {db.get_citation_raw(conn, uids[0])['title']}"
    return {"moved": len(uids), "change_uid": plack_care._run(conn, summary, uids, change)}


# ---- a dropped PDF
def pdf_pages(path: Path) -> int:
    tool = shutil.which("pdfinfo")
    if not tool:
        return 0
    try:
        run = subprocess.run([tool, str(path)], capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 0
    found = re.search(rb"^Pages:\s+(\d+)", run.stdout, re.M)
    return min(int(found.group(1)), 1_000_000) if found else 0


def pdf_doi(path: Path) -> str:
    """The first DOI printed on the opening pages; "" when there is none or pdftotext is missing."""
    tool = shutil.which("pdftotext")
    if not tool:
        return ""
    try:
        run = subprocess.run([tool, "-enc", "UTF-8", "-l", str(FIRST_PAGES), str(path), "-"], capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    found = DOI.search(run.stdout.decode("utf-8", "replace")[:60_000])
    return found.group(1).rstrip(".)]") if found else ""


def read_pdf(conn: sqlite3.Connection | None, path: Path) -> dict[str, Any]:
    """What a PDF says it is: {"total", "doi", "kind"} and, when Crossref knows the DOI, the article's details (title, authors,
    year, container_title, volume, issue, pages). Nothing is written."""
    total, doi = pdf_pages(path), pdf_doi(path)
    out: dict[str, Any] = {"total": total, "doi": doi, "kind": "book"}
    if doi:
        out["kind"] = "book" if BOOK_DOI.match(doi) else ARTICLE
        off = db.sources_off(conn) if conn is not None else frozenset()
        if "crossref" not in off:
            try:
                found, article = media_metadata.crossref_work(doi)
            except media_metadata.LookupError_ as exc:
                log.info("Crossref did not answer for %s: %s", doi, exc)
            else:
                out["kind"] = ARTICLE if article else "book"
                names = [" ".join(x for x in (a.get("given", ""), a.get("family", "")) if x) for a in found["authors"]]
                out.update({k: found[k] for k in ("title", "year", "container_title", "volume", "issue", "pages", "summary") if found.get(k)})
                if names:
                    out["authors"] = names
    if out["kind"] == "book" and not doi and conn is not None and total:
        now = rule(conn)
        if now["on"] and total < now["pages"]:
            out["kind"] = ARTICLE
    return out
