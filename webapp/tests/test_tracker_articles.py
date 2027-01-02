"""Articles beside Books in Tracker (Curo 7, István 2027-01-02): one PDF is one article, told by its DOI (Crossref fills its journal)
or, with Library care's rule on, by its pages; a kind set by hand (the page, the API, the AI connector) is never moved again."""

from __future__ import annotations

import shutil

import pytest
from fastapi.testclient import TestClient

from src import api_library, db, main, mcp_server
from src.plugins.curotrack import api as api_plack
from src.plugins.curotrack import articles, media_db, media_metadata
from tests.test_book_search import make_pdf
from tests.web_api import as_web_app

ORIGIN = {"Origin": "http://testserver"}
needs_poppler = pytest.mark.skipif(not (shutil.which("pdftotext") and shutil.which("pdfinfo")), reason="poppler-utils is not installed")
CROSSREF = {"provider": "crossref", "id": "10.1234/hist.2019.42", "title": "Memory and the Village", "subtitle": "", "type": "article-journal",
            "authors": [{"family": "Pop", "given": "Ana"}, {"family": "Ionescu", "given": "Dan"}], "year": "2019", "publisher": "", "isbn": "",
            "doi": "10.1234/hist.2019.42", "container_title": "Journal of Rural History", "volume": "12", "issue": "3", "pages": "211-238",
            "url": "", "total": 0, "summary": "", "cover_url": ""}


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_FILES_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setenv("CC_MODULES", "library")
    monkeypatch.setattr(api_plack, "_warm_starter", lambda db_path: None)
    with TestClient(main.create_app()) as c:
        yield as_web_app(c, "plack")


def _conn(client):
    return db.connect(client.app.state.settings.db_path, reuse_schema=True)


def _pdf(tmp_path, name, pages):
    path = tmp_path / name
    make_pdf(path, pages)
    return path.read_bytes()


def _send(client, name, data):
    return client.post("/api/v1/media/incoming", files={"file": (name, data, "application/pdf")}, headers=ORIGIN).json()


def _add(client, read):
    chosen = {k: read[k] for k in ("title", "authors", "year", "total", "doi", "container_title", "volume", "issue", "pages") if read.get(k)}
    return client.post("/api/v1/media/add", json={"chosen": chosen, "kind": read["kind"], "status": "planned", "token": read["token"]}, headers=ORIGIN)


@needs_poppler
def test_a_pdf_with_a_doi_becomes_an_article_with_its_journal_and_its_file(client, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(media_metadata, "crossref_work", lambda doi: asked.append(doi) or (dict(CROSSREF), True))
    data = _pdf(tmp_path, "paper.pdf", ["Journal of Rural History 12 (3) doi:10.1234/hist.2019.42", "Second page", "Third page"])
    read = _send(client, "scan_0042.pdf", data)
    assert asked == ["10.1234/hist.2019.42"]
    assert read["kind"] == "article-journal" and read["total"] == 3 and read["title"] == "Memory and the Village"
    assert read["authors"] == ["Ana Pop", "Dan Ionescu"] and read["container_title"] == "Journal of Rural History" and read["pages"] == "211-238"
    made = _add(client, read)
    assert made.status_code == 201, made.text
    uid = made.json()["uid"]
    with _conn(client) as conn:
        c = db.get_citation_raw(conn, uid)
        assert c["type"] == "article-journal" and c["container_title"] == "Journal of Rural History" and c["issue"] == "3"
        assert c["pages"] == "211-238" and c["doi"] == "10.1234/hist.2019.42" and c["progress_total"] == 3
        editions = db.list_editions(conn, uid)
        assert len(editions) == 1 and db.edition_file_path(conn, editions[0]["uid"]).read_bytes() == data  # one article, its one PDF
    item = next(i for i in client.get("/api/v1/media/library").json()["items"] if i["uid"] == uid)
    assert item["readable"] and item["type"] == "article-journal"


@needs_poppler
def test_a_book_doi_or_crossref_saying_book_keeps_it_a_book(client, tmp_path, monkeypatch):
    monkeypatch.setattr(media_metadata, "crossref_work", lambda doi: ({**CROSSREF, "type": "book"}, False))
    assert _send(client, "a.pdf", _pdf(tmp_path, "a.pdf", ["https://doi.org/10.5555/something.1"]))["kind"] == "book"
    with _conn(client) as conn:
        db.set_app_meta(conn, media_db.SOURCE_OFF_PREFIX + "crossref", "1")  # asked nothing: an ISBN in the DOI is a book's or a chapter's
        assert "crossref" in db.sources_off(conn)
    monkeypatch.setattr(media_metadata, "crossref_work", lambda doi: pytest.fail("Crossref is switched off"))
    assert _send(client, "b.pdf", _pdf(tmp_path, "b.pdf", ["DOI 10.1007/978-3-030-12345-6_4"]))["kind"] == "book"
    assert _send(client, "c.pdf", _pdf(tmp_path, "c.pdf", ["DOI 10.1017/S0010417500012345"]))["kind"] == "article-journal"


@needs_poppler
def test_without_a_doi_the_page_rule_decides_and_it_is_off_until_turned_on(client, tmp_path):
    short = _pdf(tmp_path, "s.pdf", ["A short paper", "page two"])
    assert _send(client, "short.pdf", short)["kind"] == "book"
    assert client.get("/api/v1/media/care/articles").json() == {"items": [], "rule": {"on": False, "pages": 60}}
    rule = client.post("/api/v1/media/care/articles-rule", json={"on": True, "pages": 30}, headers=ORIGIN).json()
    assert rule == {"on": True, "pages": 30}
    assert _send(client, "short.pdf", short)["kind"] == "article-journal"
    assert _send(client, "long.pdf", _pdf(tmp_path, "l.pdf", [f"page {n}" for n in range(31)]))["kind"] == "book"
    for bad in ({"pages": 0}, {"pages": 5000}, {"pages": "many"}):
        assert client.post("/api/v1/media/care/articles-rule", json=bad, headers=ORIGIN).status_code == 422


def test_library_care_lists_short_books_and_moves_them_with_one_undo(client):
    with _conn(client) as conn:
        short = db.upsert_citation(conn, {"type": "book", "title": "On Bells", "authors": [{"family": "Pop", "given": "Ana"}], "progress_total": 14})
        typed = db.upsert_citation(conn, {"type": "book", "title": "A Note", "pages": "9"})
        long_ = db.upsert_citation(conn, {"type": "book", "title": "Long Novel", "progress_total": 400})
        manga = db.upsert_citation(conn, {"type": "manga", "title": "Thin Manga", "progress_total": 20})
        uncounted = db.upsert_citation(conn, {"type": "book", "title": "No Count"})
    client.post("/api/v1/media/care/articles-rule", json={"on": True}, headers=ORIGIN)
    listed = client.get("/api/v1/media/care/articles").json()
    assert [(x["uid"], x["pages"]) for x in listed["items"]] == [(typed, 9), (short, 14)] and listed["items"][1]["authors"] == ["Ana Pop"]
    assert not {long_, manga, uncounted} & {x["uid"] for x in listed["items"]}
    moved = client.post("/api/v1/media/care/make-articles", json={"uids": [short, typed]}, headers=ORIGIN).json()
    assert moved["moved"] == 2
    with _conn(client) as conn:
        assert {db.get_citation_raw(conn, u)["type"] for u in (short, typed)} == {"article-journal"}
    assert client.get("/api/v1/media/care/articles").json()["items"] == []
    client.post(f"/api/v1/media/care/undo/{moved['change_uid']}", headers=ORIGIN)
    with _conn(client) as conn:
        assert {db.get_citation_raw(conn, u)["type"] for u in (short, typed)} == {"book"}
    assert len(client.get("/api/v1/media/care/articles").json()["items"]) == 2  # the rule's move was undone, not a choice by hand
    assert client.post("/api/v1/media/care/make-articles", json={"uids": [short], "kind": "film"}, headers=ORIGIN).status_code == 422


def test_a_kind_set_by_hand_on_the_page_is_never_listed_again(client):
    with _conn(client) as conn:
        kept = db.upsert_citation(conn, {"type": "book", "title": "Slim Essay", "progress_total": 20})
        paper = db.upsert_citation(conn, {"type": "book", "title": "Slim Paper", "progress_total": 12})
    client.post("/api/v1/media/care/articles-rule", json={"on": True}, headers=ORIGIN)
    assert client.patch(f"/api/v1/media/items/{kept}", json={"type": "book"}, headers=ORIGIN).status_code == 200  # "Keep it a book"
    got = client.patch(f"/api/v1/media/items/{paper}", json={"type": "article-journal", "container_title": "Past & Present", "issue": "7", "doi": "10.1/x"},
                       headers=ORIGIN)
    assert got.status_code == 200 and got.json()["container_title"] == "Past & Present" and got.json()["issue"] == "7"
    assert client.get("/api/v1/media/care/articles").json()["items"] == []
    with _conn(client) as conn:
        assert db.get_citation_raw(conn, paper)["type"] == "article-journal" and {kept, paper} <= api_library.kinds_set_by_hand(conn)
    assert client.patch(f"/api/v1/media/items/{paper}", json={"type": "nonsense"}, headers=ORIGIN).status_code == 422


def test_the_ai_connector_changes_the_kind_and_that_counts_as_by_hand(client):
    with _conn(client) as conn:
        uid = db.upsert_citation(conn, {"type": "book", "title": "Village Memory", "progress_total": 18})
        other = db.upsert_citation(conn, {"type": "book", "title": "Town Memory", "progress_total": 18})
        token = {"uid": "tok", "scopes": "read:media write:media write:library read:library"}
        edited = mcp_server.call_tool(conn, "plack_edit_details", {"uid": uid, "type": "article-journal", "container_title": "Rural History"}, token)
        assert not edited.get("isError"), edited
        saved = mcp_server.call_tool(conn, "plack_save_item", {"uid": other, "entry": {"type": "article-journal"}}, token)
        assert not saved.get("isError"), saved
        assert {db.get_citation_raw(conn, u)["type"] for u in (uid, other)} == {"article-journal"}
        assert {uid, other} <= api_library.kinds_set_by_hand(conn)
        assert articles.make_articles(conn, [uid], "book")["moved"] == 1
        assert uid not in api_library.kinds_set_by_hand(conn) and db.get_citation_raw(conn, uid)["type"] == "book"


def test_articles_are_searched_in_crossref_only_when_picked(client, monkeypatch):
    asked = []
    monkeypatch.setattr(media_metadata, "search", lambda kind, q, *a, **k: asked.append(kind) or [dict(CROSSREF)])
    found = client.get("/api/v1/media/search", params={"kind": "article-journal", "q": "village memory"}).json()
    assert asked == ["article-journal"] and found["items"][0]["container_title"] == "Journal of Rural History"
    made = client.post("/api/v1/media/add", json={"chosen": found["items"][0], "kind": "article-journal", "status": "planned"}, headers=ORIGIN).json()
    with _conn(client) as conn:
        c = db.get_citation_raw(conn, made["uid"])
    assert c["type"] == "article-journal" and c["volume"] == "12" and c["pages"] == "211-238" and c["doi"] == "10.1234/hist.2019.42"
    assert "Search finds them" in client.get("/api/v1/media/browse", params={"kind": "article-journal"}).json()["note"]
