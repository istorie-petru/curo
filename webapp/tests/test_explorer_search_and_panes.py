"""The explorer's search looks below the folder, folders have their own information pane, a note's file shows the note, and
names sort the way people count (report-2 before report-10)."""

from fastapi.testclient import TestClient

from src import db, files_tree, main


def _client(monkeypatch, tmp_path):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "c.sqlite"))
    monkeypatch.setenv("CC_BACKUP_DIR", str(tmp_path / "bk"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    return TestClient(main.create_app())


def _titles(html: str) -> list[str]:
    return [part.split("<", 1)[0] for part in html.split('class="explorer-item-title">')[1:]]


def test_a_search_finds_files_and_folders_in_every_folder_below(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
        docs = tmp_path / "files" / "Collections" / "Notes" / "Documents"
        (docs / "Rome" / "Empire").mkdir(parents=True)
        (docs / "Rome" / "Empire" / "lecture on rome.txt").write_text("x")
        (docs / "Rome" / ".hidden rome.txt").write_text("x")
        (docs / "Greece.txt").write_text("x")
        found = client.get("/explorer", params={"folder": "files", "q": "rome lecture"}).text
        assert _titles(found) == ["lecture on rome.txt"]
        assert "Collections/Notes/Documents/Rome/Empire" in found  # where it is shows beside it
        folders = _titles(client.get("/explorer", params={"folder": "files:Collections/Notes", "q": "rome"}).text)
        assert folders == ["Rome", "lecture on rome.txt"]
        assert _titles(client.get("/explorer", params={"folder": "files:Collections/Notes/Documents/Rome", "q": "greece"}).text) == []


def test_a_folder_has_its_own_information_pane(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
        (tmp_path / "files" / "Collections" / "Notes" / "Documents" / "a.txt").write_text("x")
        pane = client.get("/explorer/info", params={"type": "file", "uid": "Collections/Notes/Documents"})
        assert pane.status_code == 200
        assert "Documents" in pane.text and "Your folder" in pane.text and "Collections/Notes/Documents" in pane.text
        assert client.get("/explorer/info", params={"type": "file", "uid": "Collections/Notes/Nowhere"}).status_code == 404


def test_a_note_file_shows_the_note_in_the_pane(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            db.upsert_notebook_document(conn, {"uid": "n1", "title": "Roman roads", "blocks": [], "document_type": "note", "note_type": "note",
                                             "created_at": "2026-11-28T00:00:00", "updated_at": "2026-11-28T00:00:00"})
            files_tree.sync(conn)
        pane = client.get("/explorer/info", params={"type": "file", "uid": "Collections/Notes/Unfiled/Roman roads.md"}).text
        assert 'data-type="note"' in pane and "Collections/Notes/Unfiled/Roman roads.md" in pane


def test_names_sort_by_their_numbers(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
        docs = tmp_path / "files" / "Collections" / "Notes" / "Documents"
        for n in (10, 2, 1):
            (docs / f"report-{n}.txt").write_text("x")
        assert _titles(client.get("/explorer", params={"folder": "files:Collections/Notes/Documents"}).text) == ["report-1.txt", "report-2.txt", "report-10.txt"]
        by_name = client.get("/explorer", params={"folder": "files:Collections/Notes/Documents", "sort": "title"}).text
        assert _titles(by_name) == ["report-1.txt", "report-2.txt", "report-10.txt"]
        assert "By first tag" not in by_name  # files have no tags to sort by


def test_a_note_file_is_listed_as_the_note(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            db.upsert_notebook_document(conn, {"uid": "n1", "title": "Roman roads", "blocks": [], "document_type": "note", "note_type": "note",
                                             "created_at": "2026-11-28T00:00:00", "updated_at": "2026-11-28T00:00:00"})
            files_tree.sync(conn)
        (tmp_path / "files" / "Collections" / "Notes" / "Unfiled" / "loose.md").write_text("x")
        listed = client.get("/explorer", params={"folder": "files:Collections/Notes/Unfiled", "view": "list"}).text
        titles = _titles(listed)
        assert "Roman roads" in titles and "Roman roads.md" not in titles  # the note's title, not its file name
        assert "loose.md" in titles  # a Markdown file that is no note stays a file


def test_the_search_filters_pick_a_kind_a_tag_and_where_to_look(monkeypatch, tmp_path):
    """István 2026-12-27 (the mock-up he picked): the address bar's search is a filter station. Kind, Tags, Edited and Look in
    pick from everything below the folder, words or none; a picked one is a chip whose × takes it away."""
    with _client(monkeypatch, tmp_path) as client:
        with db.connect(tmp_path / "c.sqlite") as conn:
            db.upsert_notebook_document(conn, {"uid": "n1", "title": "Roman roads", "blocks": [], "document_type": "note", "note_type": "note",
                                             "created_at": "2026-11-28T00:00:00", "updated_at": "2026-11-28T00:00:00"})
            db.set_object_labels(conn, "notebook", "n1", ["Rome"])
            files_tree.sync(conn)
        docs = tmp_path / "files" / "Collections" / "Notes" / "Documents"
        (docs / "Rome").mkdir(parents=True)
        (docs / "Rome" / "roman map.pdf").write_bytes(b"%PDF-1.4")
        (docs / "Rome" / "roman list.txt").write_text("x")
        notes = {"folder": "files:Collections/Notes"}
        assert _titles(client.get("/explorer", params={**notes, "fkind": "pdfs"}).text) == ["roman map.pdf"]
        only_folders = _titles(client.get("/explorer", params={**notes, "fkind": "folders"}).text)
        assert "Rome" in only_folders and "roman map.pdf" not in only_folders
        assert _titles(client.get("/explorer", params={**notes, "fkind": "documents", "q": "roman"}).text) == ["roman list.txt"]
        tagged = client.get("/explorer", params={**notes, "ftag": "Rome"}).text
        assert _titles(tagged) == ["Roman roads"]  # a note carries tags; the files beside it cannot
        assert 'class="header-filter-chip"' in tagged and "data-explorer-filters" in tagged
        assert _titles(client.get("/explorer", params={"folder": "files:Collections/Notes/Unfiled", "fkind": "pdfs", "look": "all"}).text) == ["roman map.pdf"]
        assert _titles(client.get("/explorer", params={**notes, "fkind": "pdfs", "edited": "week"}).text) == ["roman map.pdf"]
        (docs / "Rome" / "old map.pdf").write_bytes(b"%PDF-1.4")
        __import__("os").utime(docs / "Rome" / "old map.pdf", (1_700_000_000, 1_700_000_000))  # edited in 2023, by its file's time
        assert _titles(client.get("/explorer", params={**notes, "q": "map", "edited": "year"}).text) == ["roman map.pdf"]
