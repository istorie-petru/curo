"""New files made in the explorer from the Templates folder, and the page's right-click menu."""

import pytest
from cd_tags import tag
from fastapi.testclient import TestClient

from src import main

ORIGIN = {"Origin": "http://testserver"}


@pytest.fixture
def client(monkeypatch, tmp_path):
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files")}.items():
        monkeypatch.setenv(name, value)
    with TestClient(main.create_app()) as c:
        c.get("/explorer?folder=files")
        from src import db, files_tree

        with db.connect(tmp_path / "c.sqlite") as conn:
            files_tree.sync(conn)
        c.root = tmp_path / "files"
        yield c


def _new(client, **form):
    return client.post("/explorer/files/new", data=form, headers=ORIGIN, follow_redirects=False)


def test_new_offers_one_blank_file_per_kind_and_the_old_starters_leave(client):
    """István 2026-12-26: templates by extension, two Markdown entries at most. The old starters, untouched, go to the Bin."""
    from src import files_tree

    folder = client.root / "Templates"
    assert not [p for p in folder.iterdir() if p.name in files_tree.OLD_STARTERS]
    menu = _new_menu(client.get("/explorer?folder=files%3ACollections%2FNotes%2FDocuments").text)
    for label in ("New folder", "New file", "Note", "Text file", "Table", "Bibliography", "LaTeX document", "Upload files"):
        assert label in menu, label
    assert "Meeting notes" not in menu and "Reading notes" not in menu and "Markdown file" not in menu  # in α the note is the Markdown file


def test_an_old_starter_someone_changed_stays_a_template_of_theirs(tmp_path):
    from src import files_tree

    (tmp_path / "Templates").mkdir()
    (tmp_path / "Templates" / "Letter.txt").write_text("My own letter\n")
    (tmp_path / "Templates" / "Checklist.txt").write_text(files_tree.OLD_STARTERS["Checklist.txt"])
    files_tree.ensure_templates(tmp_path)
    assert (tmp_path / "Templates" / "Letter.txt").is_file() and not (tmp_path / "Templates" / "Checklist.txt").exists()
    binned = list((tmp_path / "System" / "Bin").glob("*/Checklist.txt"))
    origin = "Templates/" + "Checklist.txt"
    assert binned and (binned[0].parent / ".origin").read_text() == origin
    (tmp_path / "Templates" / "Checklist.txt").write_text(files_tree.OLD_STARTERS["Checklist.txt"])  # put back: it stays
    files_tree.ensure_templates(tmp_path)
    assert (tmp_path / "Templates" / "Checklist.txt").is_file()


def test_a_blank_file_of_a_kind_opens_in_its_editor(client):
    response = _new(client, path="Collections/Notes/Documents", kind="csv", name="Marks")
    assert response.status_code == 303 and response.headers["location"] == "/explorer/open/Collections/Notes/Documents/Marks.csv"
    assert (client.root / "Collections" / "Notes" / "Documents" / "Marks.csv").read_text() == "Name,Notes\n,\n"
    _new(client, path="Collections/Notes/Documents", kind="bib", name="Sources")
    assert (client.root / "Collections" / "Notes" / "Documents" / "Sources.bib").read_text() == ""
    assert "error=" in _new(client, path="Collections/Notes/Documents", kind="exe", name="x").headers["location"]


def test_a_table_and_a_bibliography_open_in_their_visual_editors(client):
    docs = client.root / "Collections" / "Notes" / "Documents"
    (docs / "Marks.csv").write_text("a,b\n1,2\n")
    (docs / "Sources.bib").write_text("@book{k, title={T}}\n")
    table = client.get("/explorer/files/view", params={"path": "Collections/Notes/Documents/Marks.csv"}).text
    assert "data-table-editor" in table and "Edit as text" in table and "data-code-editor" not in table
    as_text = client.get("/explorer/files/view", params={"path": "Collections/Notes/Documents/Marks.csv", "as_text": 1}).text
    assert "data-code-editor" in as_text and "Edit as a table" in as_text
    bib = client.get("/explorer/files/view", params={"path": "Collections/Notes/Documents/Sources.bib"}).text
    assert "data-bib-editor" in bib and "Bibliography" in bib
    plain = client.get("/explorer/files/view", params={"path": "Collections/Notes/Documents/Sources.bib", "as_text": 1}).text
    assert "data-code-editor" in plain and "Edit as a list of sources" in plain


def test_a_new_file_copies_its_template_and_never_overwrites(client):
    (client.root / "Templates" / "Plan.md").write_text("# Mine\n")
    for _ in range(2):
        assert _new(client, path="Collections/Notes/Documents", template="Plan.md", name="Plan").status_code == 303
    made = client.root / "Collections" / "Notes" / "Documents"
    assert (made / "Plan.md").read_text() == "# Mine\n" and (made / "Plan (2).md").is_file()


def test_templates_of_your_own_are_offered_too_but_not_the_notebooks(client):
    (client.root / "Templates" / "Code").mkdir()
    (client.root / "Templates" / "Code" / "Script.py").write_text("print()\n")
    (client.root / "Templates" / "Notes").mkdir(exist_ok=True)
    (client.root / "Templates" / "Notes" / "Lecture.md").write_text("# Lecture\n")
    menu = _new_menu(client.get("/explorer?folder=files%3ACollections%2FNotes").text)
    assert "<span>Script</span>" in menu and "Lecture" not in menu
    _new(client, path="Collections/Notes", template="Code/Script.py", name="run.py")
    assert (client.root / "Collections" / "Notes" / "run.py").read_text() == "print()\n"


def test_a_new_file_stays_in_the_users_folders(client):
    assert "error=" in _new(client, path="Collections/Library", kind="txt", name="x").headers["location"]
    assert "error=" in _new(client, path="Collections/Notes", template="../Collections/x", name="x").headers["location"]
    _new(client, path="Collections/Notes", kind="txt", name="../../out")
    assert not (client.root.parent / "out.txt").exists()


def test_every_explorer_folder_has_the_page_menu(client):
    for url in ("/explorer", "/explorer?folder=files", "/explorer?folder=files%3ASystem"):
        page = client.get(url).text
        assert 'id="explorer-new-menu"' in page and 'data-explorer-cmd="refresh"' in page


def test_a_tree_written_before_templates_gets_the_folder_when_looked_at(client):
    import shutil

    shutil.rmtree(client.root / "Templates")
    assert "Bibliography" in client.get("/explorer?folder=files%3ACollections%2FNotes").text
    assert (client.root / "Templates").is_dir()


def test_a_book_card_shows_the_book_and_its_path(client):
    from src import db, files_tree

    with db.connect(client.root.parent / "c.sqlite") as conn:
        db.upsert_citation(conn, {"uid": "c1", "type": "book", "title": "A very very long name of a book", "year": "2020",
                                  "authors": [{"family": "Aciman", "given": "A"}], "created_at": "2026-01-01", "updated_at": "2026-01-01"})
        files_tree.sync(conn)
        card = conn.execute("SELECT path FROM file_tree WHERE source = 'entry'").fetchone()[0]
    pane = client.get("/explorer/info", params={"type": "file", "uid": card}).text
    assert 'data-type="entry"' in pane and 'data-uid="c1"' in pane and "2020" in pane
    assert f'class="explorer-clip" title="{card}"' in pane


def test_files_and_folders_are_copied_under_a_free_name(client):
    docs = client.root / "Collections" / "Notes" / "Documents"
    (docs / "a.txt").write_text("x")
    (docs / "Sub").mkdir()
    for _ in range(2):
        assert client.post("/explorer/files/copy", json={"paths": ["Collections/Notes/Documents/a.txt"], "to": "Collections/Notes/Documents/Sub"}, headers=ORIGIN).status_code == 200
    assert (docs / "Sub" / "a.txt").read_text() == "x" and (docs / "Sub" / "a (2).txt").is_file() and (docs / "a.txt").is_file()
    assert client.post("/explorer/files/copy", json={"paths": ["Collections/Notes/Documents"], "to": "Collections/Notes/Documents/Sub"}, headers=ORIGIN).status_code == 400
    assert client.post("/explorer/files/copy", json={"paths": ["Collections/Notes/Documents/a.txt"], "to": "Collections/Library"}, headers=ORIGIN).status_code == 400


def test_the_bin_is_a_folder_under_system(client):
    (client.root / "Collections" / "Notes" / "Documents" / "old.txt").write_text("x")
    client.post("/explorer/delete", json={"items": [{"type": "file", "uid": "Collections/Notes/Documents/old.txt"}]}, headers=ORIGIN)
    page = client.get("/explorer?folder=files%3ASystem%2FBin").text
    assert 'data-type="binned"' in page and "old.txt" in page
    uid = page.split('data-type="binned" data-uid="')[1].split('"')[0]
    pane = client.get("/explorer/info", params={"type": "binned", "uid": uid}).text
    assert "Collections/Notes/Documents" in pane and "explorer-info-actions" not in pane  # the actions are in the right-click menu
    assert 'data-explorer-cmd="bin-restore"' in page and 'data-explorer-cmd="bin-purge"' in page
    got = client.post(f"/explorer/files/bin/{uid}/restore", headers={**ORIGIN, "X-Requested-With": "fetch"})
    assert got.json() == {"ok": True} and (client.root / "Collections" / "Notes" / "Documents" / "old.txt").is_file()


def test_the_sidebar_tree_is_the_folders_as_they_are(client):
    (client.root / "Collections" / "Notes" / "Documents" / "Work" / "Deep").mkdir(parents=True)
    import json

    page = client.get("/explorer?folder=files%3ACollections%2FNotes%2FDocuments").text
    tree = page.split("sidebar-explorer-tree", 1)[1].split("</nav>")[0]
    assert 'data-current="Collections/Notes/Documents"' in tree
    nodes = json.loads(tree.split("data-tree-nodes>", 1)[1].split("</script>")[0])
    assert [n["name"] for n in nodes] == ["α", "Bin"]  # the volumes, then the Bin; no Templates, System or Applications
    home = next(n for n in nodes if n["rel"] == "Collections/Notes")
    documents = next(n for n in home["children"] if n["name"] == "Documents")
    assert home["volume"] and [c["name"] for c in documents["children"]] == ["Work"]  # the way to the current folder is filled in
    work = documents["children"][0]
    assert work["has"] and work["children"] == []  # fetched when opened
    assert [n["name"] for n in client.get("/explorer/tree.json", params={"path": "Collections/Notes/Documents/Work"}).json()["nodes"]] == ["Deep"]
    assert client.get("/explorer/tree.json", params={"path": "../.."}).json()["nodes"] == []


def _new_menu(page: str) -> str:
    return tag(page, "cd-menu", id="explorer-new-menu").inner


def test_a_folder_row_says_what_can_be_made_in_it_for_its_own_menu(client):
    import html
    import json
    import re

    page = client.get("/explorer", params={"folder": "files:Collections"}).text
    found = {m.group(1): json.loads(html.unescape(m.group(2))) for m in re.finditer(r'data-title="([^"]+)" data-new=\'([^\']*)\'', page)}
    assert "Contacts" not in found and "Finance" not in found
    assert [o["label"] for o in found["Pictures"]] == ["Folder", "Upload pictures"]  # a plain folder of yours now that Pineart is its own app
    assert [o["label"] for o in found["Books"]][:1] == ["Folder"]


TABLE = [  # folder key, its path, what a right click may offer to make there (labels), in order
    ("files", "", []),
    ("files:Collections", "Collections", ["Note", "Add to the library", "Upload songs", "Upload videos"]),
    ("files:Collections/Notes", "Collections/Notes", ["Folder", "Note", "Text file", "Table", "Bibliography", "LaTeX document", "Markdown file", "Upload files"]),  # α takes notes and any file
    ("files:Collections/Notes/Work", "Collections/Notes/Work", ["Folder", "Note", "Text file", "Table", "Bibliography", "LaTeX document", "Markdown file", "Upload files"]),
    ("files:Collections/Library", "Collections/Library", []),
    ("files:Collections/Books", "Collections/Books", ["Folder", "Add to the library", "Upload book files"]),
    ("files:Collections/Books/Fantasy", "Collections/Books/Fantasy", ["Folder", "Add to the library", "Upload book files"]),
    ("files:Collections/Pictures", "Collections/Pictures", ["Folder", "Upload pictures"]),
    ("files:Collections/Pictures/Trips", "Collections/Pictures/Trips", ["Folder", "Upload pictures"]),
    ("files:Collections/Music", "Collections/Music", ["Folder", "Upload songs"]),
    ("files:Collections/Music/Artist", "Collections/Music/Artist", ["Folder", "Upload songs"]),
    ("files:Collections/Photos", "Collections/Photos", ["Folder", "Upload photos"]),
    ("files:Collections/Photos/2026", "Collections/Photos/2026", ["Folder", "Upload photos"]),
    ("files:Collections/Videos", "Collections/Videos", ["Folder", "Upload videos"]),
    ("files:Collections/Videos/Film", "Collections/Videos/Film", ["Folder", "Upload videos"]),
    ("files:Collections/Notes/Docs", "Collections/Notes/Docs", ["Folder", "Note", "Text file", "Table", "Bibliography", "LaTeX document", "Markdown file", "Upload files"]),
    ("files:System", "System", []),
    ("music", "", ["Upload songs"]),
    ("music:albums", "", ["Upload songs"]),
    ("journal", "", ["This week's journal"]),
    ("terms", "", ["Glossary entry"]),
    ("notebook", "", ["Note", "This week's journal"]),
    ("library", "", ["Add to the library"]),
    ("contacts", "", ["Contact"]),
    ("finance", "", ["Transaction", "Finance account"]),
    ("finance:acct:abc", "", ["Transaction", "Finance account"]),
]


@pytest.mark.parametrize("folder, rel, expected", TABLE)
def test_each_folder_offers_only_what_it_holds(monkeypatch, folder, rel, expected):
    from src import explorer_files, explorer_new, modules

    monkeypatch.setattr(modules, "is_enabled", lambda key: True)
    got = explorer_new.offers(folder, "", "", "", rel, bool(rel) and explorer_files.writable(rel), bool(rel) and explorer_files.custom_area(rel),
                              ({"path": "Templates/Markdown file.md", "name": "Markdown file", "icon": "file-text"},))
    assert [o["label"] for o in got] == expected


@pytest.mark.parametrize("rel", ["Collections", "Collections/Music", "Collections/Music/Artist", "Collections/Videos", "Collections/Photos", "Collections/Pictures", "Collections/Books"])
def test_no_markdown_or_plain_file_entries_outside_the_folders_for_plain_files(monkeypatch, rel):
    from src import explorer_new, modules

    monkeypatch.setattr(modules, "is_enabled", lambda key: True)
    got = explorer_new.offers("files:" + rel, "", "", "", rel, True, True, ({"path": "Templates/Markdown file.md", "name": "Markdown file", "icon": "file-text"},))
    assert not [o for o in got if "/explorer/files/new?" in o.get("href", "") or o["label"] == "Upload files"], rel


@pytest.mark.parametrize("folder, wanted, unwanted", [("files:Collections/Music", "Upload songs", "/explorer/files/new?"), ("files:Collections/Videos", "Upload videos", "/explorer/files/new?"),
                                                      ("files:Collections", "Upload songs", "/tasks/new")])
def test_the_page_menu_of_a_collection_matches_what_it_holds(client, folder, wanted, unwanted):
    menu = _new_menu(client.get("/explorer", params={"folder": folder}).text)
    assert wanted in menu and unwanted not in menu


def test_markdown_entries_stop_at_two(monkeypatch):
    from src import explorer_new, modules

    monkeypatch.setattr(modules, "is_enabled", lambda key: True)
    many = tuple({"path": f"Mine {n}.md", "name": f"Mine {n}", "icon": "file-text"} for n in range(15))
    for rel, alpha in (("Collections/Notes/Work", True), ("Volumes/Shared", False)):
        got = explorer_new._plain_files(rel, True, many, alpha)
        markdown = [o for o in got if o["label"] in ("Note", "Markdown file") or o["label"].startswith("Mine")]
        assert len(markdown) == explorer_new.MARKDOWN_MOST, rel
