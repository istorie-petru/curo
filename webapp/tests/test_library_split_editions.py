"""Migration 99: one library entry is one edition. An entry with several editions keeps the first; each other edition becomes
an entry of its own, and the handle, note links and note text that cited it follow it."""

from __future__ import annotations

import json
from contextlib import closing

import pytest

from src import db
from tests import legacy_layout


@pytest.fixture()
def conn(tmp_path):
    with closing(legacy_layout.opened(tmp_path / "cache.sqlite")) as c:  # migration 99 ran where the tables were then
        yield c


def _work_with_two_editions(conn):
    conn.execute("INSERT INTO citations (uid, type, title, authors_json, year, created_at) VALUES ('w1', 'book', 'Capital', ?, '1867', '2026-01-01')",
                 (json.dumps([{"family": "Marx", "given": "Karl"}]),))
    conn.execute("INSERT INTO citation_editions (uid, citation_uid, year, publisher, created_at) VALUES ('e1', 'w1', '1976', 'Penguin', '2026-01-01')")
    conn.execute("INSERT INTO citation_editions (uid, citation_uid, year, publisher, created_at) VALUES ('e2', 'w1', '1990', 'Vintage', '2026-01-02')")
    conn.execute("INSERT INTO citation_handles (handle, citation_uid, edition_uid, created_at) VALUES ('marx1990', 'w1', 'e2', '2026-01-03')")
    conn.execute("INSERT INTO notebook_documents (uid, title, content_md) VALUES ('n1', 'Note', ?)",
                 ('<sup data-footnote-data="{&quot;citation&quot;:{&quot;uid&quot;:&quot;w1@e2&quot;}}">1</sup>',))
    conn.execute("INSERT INTO notebook_citations (notebook_uid, citation_uid, edition_uid, position, created_at) VALUES ('n1', 'w1', 'e2', 0, '2026-01-03')")
    conn.commit()


