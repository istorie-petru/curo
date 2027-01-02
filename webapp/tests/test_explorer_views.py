"""DL-5: each Explorer folder keeps its own view and sort on the server, or follows every folder's."""

import pytest
from fastapi.testclient import TestClient

from src import db, explorer_views, modules

SORTS = {"updated", "title", "tag"}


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


def test_a_folder_keeps_its_pick_and_the_others_follow_every_folders(client):
    with _conn(client) as conn:
        assert explorer_views.shows(conn, "files", "", "", SORTS) == {"view": "", "sort": "", "own": False}
        assert explorer_views.shows(conn, "files", "grid", "title", SORTS) == {"view": "grid", "sort": "title", "own": True}
        assert explorer_views.shows(conn, "files", "", "", SORTS)["sort"] == "title"  # kept, not only for one visit
        # "own" asks for the folder's own order by name, and is kept as a choice too
        assert explorer_views.shows(conn, "files", "", "own", SORTS) == {"view": "grid", "sort": "", "own": True}
        explorer_views.shows(conn, "files", "", "title", SORTS)
        explorer_views.shows(conn, "notebook", "list", "", SORTS)
        explorer_views.everywhere(conn, "files", "grid", "title")
        # every folder's own choice went; each now shows as the one it was made from
        assert explorer_views.shows(conn, "notebook", "", "", SORTS) == {"view": "grid", "sort": "title", "own": False}
        assert explorer_views.shows(conn, "music:albums", "", "", SORTS)["view"] == "grid"
        assert explorer_views.shows(conn, "notebook", "list", "", SORTS)["own"]
        explorer_views.follow(conn, "notebook")
        assert explorer_views.shows(conn, "notebook", "", "", SORTS) == {"view": "grid", "sort": "title", "own": False}
        # a sort the folder does not have is left out
        assert explorer_views.shows(conn, "x", "", "", {"updated"})["sort"] == ""


def test_the_panel_row_posts_and_comes_back_to_the_folder(client):
    page = client.get("/explorer?folder=files&view=grid&sort=title").text
    assert 'action="/explorer/view"' in page and 'name="how" value="everywhere"' in page and 'value="follow"' in page
    got = client.post("/explorer/view", data={"key": "files", "how": "everywhere", "view": "grid", "sort": "title", "back": "/explorer?folder=files"},
                      follow_redirects=False)
    assert got.status_code == 303 and got.headers["location"] == "/explorer?folder=files"
    assert 'value="follow"' not in client.get("/explorer?folder=files").text  # it follows every folder's now
    assert client.post("/explorer/view", data={"how": "follow", "key": "files", "back": "https://elsewhere.example/"}, follow_redirects=False).headers["location"] == "/explorer"
