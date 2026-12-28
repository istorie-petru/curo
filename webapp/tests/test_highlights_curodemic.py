"""Highlights are Curodemic's (István 2026-12-25): a reader highlights whether Curodemic is on or not, but the book's highlights
note, "send to note", citing and the highlights on Notebook > Sources are there only while Curodemic's citation system is on.
Highlights and sources are in one place (István 2026-12-26): a highlight makes its book's source and shows attached to it."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.plugins.curodemic import book_annotations, book_highlight_notes, sources
from src import db
from src.deps import get_db
from src.main import app

PDF = "/library/{uid}/read"


@pytest.fixture()
def conn(tmp_path):
    with db.connect(tmp_path / "curo.sqlite") as c:
        yield c


def _book(conn, title="Groundwork"):
    return db.upsert_citation(conn, {"title": title, "type": "book"})


def _client(conn):
    app.dependency_overrides[get_db] = lambda: conn
    return TestClient(app)


@pytest.fixture()
def curodemic_off(monkeypatch):
    """Curotrack and its players on, Curodemic off."""
    monkeypatch.setenv("CC_MODULES", "library")


def test_without_curodemic_a_reader_highlights_but_nothing_goes_into_a_note(conn, curodemic_off):
    cuid = _book(conn)
    try:
        made = _client(conn).post(f"/library/{cuid}/annotations", data={"quote": "Act only according to that maxim", "color": "green"},
                                  headers={"X-Requested-With": "fetch"}).json()
    finally:
        app.dependency_overrides.clear()
    assert made["uid"] and made["in_note"] is False
    assert book_annotations.listing(conn, cuid)[0]["quote"] == "Act only according to that maxim"  # the highlight is kept
    assert book_highlight_notes.note_uid(conn, cuid) == ""  # no "Highlights: Groundwork" note
    assert book_highlight_notes.info(conn, cuid)["curodemic"] is False
    with pytest.raises(PermissionError):
        book_highlight_notes.send(conn, made["uid"])


def test_without_curodemic_its_pages_and_send_to_note_are_not_found(conn, curodemic_off):
    cuid = _book(conn)
    a = book_annotations.add(conn, cuid, 0, "Kingdom of ends")
    try:
        client = _client(conn)
        assert client.get("/notebook/highlights").status_code == 404
        assert client.post(f"/notebook/highlights/{a}/send").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_a_highlight_made_while_curodemic_was_off_can_be_sent_once_it_is_on(conn, monkeypatch):
    cuid = _book(conn)
    monkeypatch.setenv("CC_MODULES", "library")
    a = book_annotations.add(conn, cuid, 0, "Kingdom of ends")
    assert book_highlight_notes.add_highlight(conn, cuid, a, "Kingdom of ends") == ""
    monkeypatch.setenv("CC_MODULES", "notebook,library")  # Curodemic back on: the highlight is still there, not in a note yet
    assert not book_highlight_notes.marked(conn, book_annotations.listing(conn, cuid))[0]["in_note"]
    try:
        client = _client(conn)
        page = client.get("/notebook/highlights?show=waiting").text
        assert "Kingdom of ends" in page and f'data-hl-send="{a}"' in page
        note = client.post(f"/notebook/highlights/{a}/send").json()["note_uid"]
        assert client.post(f"/notebook/highlights/{a}/send").json()["note_uid"] == note  # twice: still once in the note
        page = client.get("/notebook/highlights").text
        assert "In its note" in page and "Open its highlights note" in page and "Groundwork" in page
        assert "Kingdom of ends" not in client.get("/notebook/highlights?show=waiting").text
    finally:
        app.dependency_overrides.clear()
    assert db.get_notebook_document(conn, note)["content_md"].count("Kingdom of ends") == 1
    assert book_highlight_notes.marked(conn, book_annotations.listing(conn, cuid))[0]["in_note"]


def test_sending_one_ignores_the_books_opt_out_but_new_ones_respect_it(conn):
    cuid = _book(conn)
    book_highlight_notes.set_enabled(conn, cuid, False)
    a = book_annotations.add(conn, cuid, 0, "Quiet")
    assert book_highlight_notes.add_highlight(conn, cuid, a, "Quiet") == ""
    assert book_highlight_notes.send(conn, a)  # asked for by hand


def test_the_reader_shows_citing_and_the_note_only_with_curodemic(conn, monkeypatch):
    cuid = _book(conn)
    monkeypatch.setattr("src.plugins.curotrack.media_router.paged_source", lambda conn, uid, edition: {"edition": "e", "format": "EPUB", "converted": False, "kind": "book"})
    monkeypatch.setattr(db, "get_edition", lambda conn, uid: {"language": ""})
    try:
        client = _client(conn)
        on = client.get(PDF.format(uid=cuid)).text
        monkeypatch.setenv("CC_MODULES", "library")
        off = client.get(PDF.format(uid=cuid)).text
    finally:
        app.dependency_overrides.clear()
    assert "data-curodemic" in on and 'data-act="cite"' in on and 'data-act="to-note"' in on and "data-reader-highlight-note" in on
    assert "data-curodemic" not in off and 'data-act="cite"' not in off and 'data-act="copy"' in off
    assert "data-reader-highlight-note" not in off and 'data-reader-tab="about"' not in off
    assert 'data-reader-tab="highlights"' in off  # the reader still highlights


def test_the_page_searches_by_title_and_filters_by_colour(conn):
    a, b = _book(conn, "Meditations"), _book(conn, "Letters")
    book_annotations.add(conn, a, 0, "You have power over your mind", color="green")
    book_annotations.add(conn, b, 0, "Time is the thing we lose", color="blue")
    try:
        client = _client(conn)
        assert "power over" in client.get("/notebook/highlights?q=medit").text
        assert "Time is" not in client.get("/notebook/highlights?q=medit").text
        blue = client.get("/notebook/highlights?color=blue").text
        assert "Time is" in blue and "power over" not in blue
        assert f"/library/{a}/read?highlight=" in client.get("/notebook/highlights").text
    finally:
        app.dependency_overrides.clear()


def test_a_highlight_makes_its_books_source_and_shows_in_its_window(conn):
    cuid = _book(conn, "The Prince")
    try:
        client = _client(conn)
        made = client.post(f"/library/{cuid}/annotations", data={"quote": "It is better to be feared than loved"},
                           headers={"X-Requested-With": "fetch"}).json()
        ref = sources.linked(conn)[cuid]
        window = client.get(f"/notebook/sources/{ref}").text
        listing = client.get("/notebook/sources").text
    finally:
        app.dependency_overrides.clear()
    rec = sources.get(conn, ref)
    assert rec["title"] == "The Prince" and rec["plack_uid"] == cuid  # made from the Curotrack entry, linking back
    assert "It is better to be feared than loved" in window and f"highlight={made['uid']}" in window
    assert "The Prince" in listing and 'title="Highlights made in it"' in listing  # the row counts them
    book_annotations.add(conn, cuid, 1, "A second one")
    book_highlight_notes.add_highlight(conn, cuid, "x2", "A second one")
    assert len([s for s in sources.listing(conn) if s["title"] == "The Prince"]) == 1  # the second highlight makes no second source


def test_an_opted_out_book_still_becomes_a_source(conn):
    cuid = _book(conn, "Leviathan")
    book_highlight_notes.set_enabled(conn, cuid, False)
    a = book_annotations.add(conn, cuid, 0, "Nasty, brutish, and short")
    assert book_highlight_notes.add_highlight(conn, cuid, a, "Nasty, brutish, and short") == ""
    assert cuid in sources.linked(conn) and book_highlight_notes.note_uid(conn, cuid) == ""


def test_books_highlighted_while_curodemic_was_off_become_sources_when_sources_open(conn, monkeypatch):
    cuid = _book(conn, "Discourses")
    monkeypatch.setenv("CC_MODULES", "library")
    a = book_annotations.add(conn, cuid, 0, "Some things are up to us")
    book_highlight_notes.add_highlight(conn, cuid, a, "Some things are up to us")
    assert cuid not in sources.linked(conn)  # Curodemic was off: nothing of it was made
    monkeypatch.setenv("CC_MODULES", "notebook,library")
    try:
        page = _client(conn).get("/notebook/sources?show=highlights").text
    finally:
        app.dependency_overrides.clear()
    assert cuid in sources.linked(conn)
    assert "Discourses" in page and "Some things are up to us" in page and f'data-hl-send="{a}"' in page


def test_highlights_live_on_sources(conn):
    cuid = _book(conn, "Essays")
    book_annotations.add(conn, cuid, 0, "Que sais-je?")
    try:
        client = _client(conn)
        moved = client.get("/notebook/highlights?q=sais&color=yellow", follow_redirects=False)
        page = client.get("/notebook/sources").text
        plain = client.get("/notebook/sources?q=essays").text
    finally:
        app.dependency_overrides.clear()
    assert moved.status_code == 303 and moved.headers["location"] == "/notebook/sources?show=highlights&q=sais&color=yellow"
    assert 'href="/notebook/highlights"' not in page  # no Highlights tab of its own: Sources holds them
    assert "Que sais-je?" not in plain and "Essays" in plain  # all sources: rows only, the highlights under Show
