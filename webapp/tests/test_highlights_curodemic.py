"""Highlights are Curodemic's (István 2026-12-25): a reader highlights whether Curodemic is on or not, but the book's highlights
note, "send to note", citing and the Highlights page are there only while Curodemic's citation system is on."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src import book_annotations, book_highlight_notes, db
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
        assert "In its note" in page and "Open its note" in page and "Groundwork" in page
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
    monkeypatch.setattr("src.routers.media.paged_source", lambda conn, uid, edition: {"edition": "e", "format": "EPUB", "converted": False, "kind": "book"})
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
