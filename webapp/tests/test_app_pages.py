"""The apps' own pages beside the explorer (2026-12-09): the sidebar chosen in Settings, Appearance; the Notebook and Feeds pages; the
explorer's volumes and what each folder of Curodav's own volume takes."""

import pytest
from cd_tags import tag
from fastapi.testclient import TestClient

from src import db, modules, sidebar_apps, volumes


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setattr(modules, "is_enabled", lambda key: True)
    from src.main import create_app

    with TestClient(create_app(), base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
        yield c


def _conn(client):
    return db.connect(client.app.state.settings.db_path)


def _tabs(page: str) -> list[str]:
    nav = page.split('id="mobile-nav-drawer"', 1)[1].split("</nav>", 1)[0]
    return [part.split('"', 1)[0] for part in nav.split('data-tab="')[1:]]


def test_the_sidebar_follows_the_order_and_the_apps_chosen(client):
    assert _tabs(client.get("/").text)[:5] == ["dashboard", "calendar", "tasks", "notebook", "contacts"]
    apps = [{"key": "dashboard", "shown": False}, {"key": "contacts", "shown": True}, {"key": "tasks", "shown": False}, {"key": "nonsense"}]
    saved = client.post("/settings/appearance/sidebar", json={"apps": apps}).json()["apps"]
    assert saved[0] == {"key": "dashboard", "shown": True} and all(a["key"] != "nonsense" for a in saved)  # Home always shows
    tabs = _tabs(client.get("/").text)
    assert tabs[:2] == ["dashboard", "contacts"] and "tasks" not in tabs and "calendar" in tabs  # an app the list leaves out keeps showing
    client.post("/settings/appearance/sidebar", json={"apps": [{"key": "spaces", "shown": False}]})  # the spaces left the sidebar (2026-12-26)
    with _conn(client) as conn:
        assert all(a["key"] != "spaces" for a in sidebar_apps.layout(conn))
    assert "Sidebar" in client.get("/settings/appearance").text and 'data-key="contacts"' in client.get("/settings/appearance").text
    client.post("/settings/appearance/sidebar/reset")
    assert _tabs(client.get("/").text)[:3] == ["dashboard", "calendar", "tasks"]
    assert client.post("/settings/appearance/sidebar", json={"apps": []}).status_code == 400


def test_volume_letters():
    assert [volumes.letter(i, "c") for i in range(3)] == ["C:", "D:", "E:"]
    assert [volumes.letter(i, "a") for i in range(2)] == ["A:", "B:"]
    assert [volumes.letter(i, "greek") for i in range(3)] == ["α", "β", "γ"]


def test_each_folder_of_curodavs_volume_takes_only_its_kind():
    assert "Tracker" in volumes.refusal("Collections/Notes/Photos", "clip.mov")  # no video in α, Photos included
    assert volumes.refusal("Collections/Notes/Uni", "paper.pdf") == ""  # α takes any file
    assert volumes.refusal("Collections/Notes", "Idea.md") == ""
    assert volumes.refusal("Collections", "loose.txt")  # nothing loose in the volume itself
    assert volumes.refusal("Volumes/Laptop", "anything.xyz") == "" and volumes.refusal("Collections/Notes", "a.exe") == ""  # a volume of your own takes anything
    assert "in α" in volumes.refusal("Collections", "setup.exe")


def test_volumes_are_always_greek(client):
    with _conn(client) as conn:
        db.set_app_meta(conn, volumes.KEY, "c")  # an older install's choice is no longer read (István 2026-12-27)
        assert volumes.style(conn) == "greek"


def test_a_moved_file_keeps_to_the_kinds(client):
    from src import explorer_files, files_tree

    with _conn(client) as conn:
        files_tree.sync(conn)
        root = files_tree.root_for(conn)
        (root / "Collections" / "Notes" / "song.mp3").write_bytes(b"ID3")
        (root / "Collections" / "Notes" / "cat.png").write_bytes(b"x")
        (root / "Collections" / "Notes" / "Pictures").mkdir()
        assert explorer_files.move(conn, "Collections/Notes/cat.png", "Collections/Notes/Pictures") == "Collections/Notes/Pictures/cat.png"
        with pytest.raises(PermissionError):
            explorer_files.move(conn, "Collections/Notes/song.mp3", "System")  # not a folder of yours
        assert explorer_files.copy(conn, "Collections/Notes/Pictures/cat.png", "Collections/Notes/Documents") == "Collections/Notes/Documents/cat.png"  # α takes any file


def test_the_old_feeds_addresses_open_curocast(client):  # Feeds went into Pineart (2026-12-24), then into Curocast (2026-12-25)
    where = lambda url: client.get(url, follow_redirects=False).headers["location"]
    assert where("/feeds") == "/curocast" and where("/feeds?show=starred") == "/curocast#/saved"
    assert where("/feeds?show=links") == "/curocast#/links" and where("/feeds/article/i1") == "/curocast#/all"
    assert where("/settings/feeds") == "/settings/web-apps/curocast#feeds"

def test_the_notebook_page_opens_notes_in_their_window(client):
    with _conn(client) as conn:
        now = "2026-12-09T10:00:00"
        db.upsert_notebook_document(conn, {"uid": "n1", "title": "Thesis outline", "blocks": [], "document_type": "full",
                                           "note_type": "", "created_at": now, "updated_at": now, "tags": [], "properties": []})
    page = client.get("/notebook").text
    assert 'href="/notebook/n1/window" data-modal' in page and 'data-tab="notebook" class="tab-btn tab-btn-app active"' in page
    assert "Thesis outline" not in client.get("/notebook", params={"q": "nothing like it"}).text


def test_the_explorer_holds_no_cards_of_curos_items(client):
    """MG-7 (István 2026-12-29): the Explorer keeps only the user's own files; an entry of the Library makes no file there."""
    with _conn(client) as conn:
        db.upsert_citation(conn, {"uid": "a1", "type": "article-journal", "title": "On violence", "created_at": "2026-01-01", "updated_at": "2026-01-01"})
        from src import files_tree
        files_tree.sync(conn)
        root = files_tree.root_for(conn)
        assert conn.execute("SELECT COUNT(*) FROM file_tree WHERE uid = 'a1'").fetchone()[0] == 0
    assert not (root / "Collections" / "Articles").exists() and not (root / "Collections" / "Library").exists()
    r = client.post("/explorer/files/upload", data={"path": "Collections/Articles"}, files={"files": ("a.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
                    headers={"Origin": "http://localhost", "X-Requested-With": "fetch"})
    assert r.status_code in (400, 404)
    names = [f["name"] for f in client.get("/explorer/tree.json?path=Collections/Notes").json()["nodes"]]
    assert "Templates" in names and "Articles" not in names and "Books" not in names


def test_templates_show_inside_alpha(client):
    page = client.get("/explorer?folder=files:Templates").text
    assert "Templates" in page
    from src import explorer_files

    assert explorer_files.parent("files:Templates").endswith("Collections%2FNotes")
    with _conn(client) as conn:
        assert [name for name, _ in explorer_files._shown(conn, "Templates/Notes")] == ["α", "Templates", "Notes"]
    assert volumes.refusal("Templates", "anything.xyz") == ""  # any file, as in 5.4.0


def test_curodav_offers_home_to_a_device_by_itself(client, monkeypatch):
    from src import syncthing_service as st

    calls, folders = [], []

    def fake(conn, method, path, body=None):
        calls.append((method, path, body))
        if path == "/rest/config/devices":
            return [{"deviceID": "PHONE"}]
        if path == "/rest/config/folders":
            return folders
        if method == "PUT" and path == "/rest/config/folders/" + st.HOME_ID:
            folders.append({**body})
        return None

    monkeypatch.setattr(st, "_call", fake)
    with _conn(client) as conn:
        st.share_home(conn, "PHONE")
        put = next(c for c in calls if c[0] == "PUT")
        assert put[2]["label"] == "α" and put[2]["path"].endswith("Collections/Notes") and put[2]["devices"] == [{"deviceID": "PHONE"}]
        with pytest.raises(st.SyncthingError):
            st.share_home(conn, "STRANGER")  # only a paired device


def test_the_sidebar_holds_every_app_and_there_is_no_all_apps(client):
    """István 2026-12-24: every app that is on sits in the sidebar on its own colour (the spaces are Home's views since 2026-12-26); no All apps, no pins.
    The web apps (Plack's parts, Sound, Pineart, Captures) are opened from the profile menu."""
    page = client.get("/").text
    expected = [a.key for a in map(sidebar_apps.BY_KEY.get, sidebar_apps.ORDER) if a.key != "teaching"  # Teaching lives in Academic
                and sidebar_apps.listed(a, modules.is_enabled)]
    assert _tabs(page) == expected and 'class="app-square cd-app-color" data-app="calendar"' in page
    assert "cd-all-apps" not in page and "data-all-apps" not in page
    assert client.post("/settings/appearance/sidebar/pin", json={"key": "contacts", "shown": True}).status_code in (404, 405)
    for key in sidebar_apps.WEB_APPS:
        assert f'data-tab="{key}"' not in page
    assert "contacts" in _tabs(client.get("/contacts").text)



def test_the_journal_is_always_listed_and_says_when_it_is_empty(client):
    # NB-1 (audit 2): Journal in Notebook's side list even with no entries; an empty journal says so; This week is a header tool.
    assert 'href="/notebook?view=journal"' in client.get("/notebook").text
    page = client.get("/notebook", params={"view": "journal"}).text
    body = page[page.index('id="nbp-body"'):]
    assert "No entries yet" in body and 'action="/notebook/journal/week"' not in body
    assert 'action="/notebook/journal/week"' in page


def test_all_notes_are_grouped_by_tag(client):
    """István 2027-01-01: the Notebook's default view groups the notes by tag, tags by name, notes with no tag last."""
    with _conn(client) as conn:
        for uid, title, tags, when in (("n1", "Loose idea", [], "2026-12-09T12:00:00"), ("n2", "Dacia", ["History"], "2026-12-09T11:00:00"),
                                       ("n3", "Sonnet", ["Poems"], "2026-12-09T10:00:00"), ("n4", "Rome", ["History"], "2026-12-09T09:00:00")):
            db.upsert_notebook_document(conn, {"uid": uid, "title": title, "blocks": [], "document_type": "full", "note_type": "",
                                               "created_at": when, "updated_at": when, "tags": tags, "properties": []})
    body = client.get("/notebook").text
    body = body[body.index('class="nbp-list"'):]
    order = [body.index(s) for s in ("<span>History</span>", "Dacia", "Rome", "<span>Poems</span>", "Sonnet", "No tag", "Loose idea")]
    assert order == sorted(order)
    assert body.count('class="nbp-group"') == 3
    journal = client.get("/notebook", params={"view": "recent"}).text
    assert 'class="nbp-group"' not in journal  # only the default view is grouped
