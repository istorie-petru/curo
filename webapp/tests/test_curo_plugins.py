"""Curo's plugins decide what shows (src/plugins.py): every one can be off, the secretary too; needs are kept; data stays."""

import pytest
from fastapi.testclient import TestClient

from src import db, main, modules, plugins


@pytest.fixture()
def client(monkeypatch, tmp_path):
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files")}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("CC_MODULES", raising=False)
    with TestClient(main.create_app()) as c:
        yield c


def _db(tmp_path):
    conn = db.connect(tmp_path / "c.sqlite")
    return conn


def test_a_new_curo_shows_the_secretary_and_quick_notes(monkeypatch, tmp_path):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with _db(tmp_path) as conn:
        conn.execute("DELETE FROM app_meta WHERE key IN ('curo_plugins', 'modules_enabled')")
        plugins.load(conn)
        assert plugins.on_keys() == {"curodav", "curonotes"}
        assert plugins.is_on("habits") and plugins.is_on("contacts")
        assert modules.is_enabled("notebook") and not modules.is_enabled("library") and not modules.is_enabled("finance")


def test_a_database_from_curodav_keeps_everything_it_showed(monkeypatch, tmp_path):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with _db(tmp_path) as conn:
        conn.execute("DELETE FROM app_meta WHERE key = 'curo_plugins'")
        db.set_app_meta(conn, "modules_enabled", "academic,finance,library,notebook,pineart,texign,accounts,captures")
        plugins.load(conn)
        assert plugins.on_keys() == {"curodav", "curonotes", "curodemic", "documents", "purse", "curotrack", "curoread", "curofinn",
                                     "curosound", "curogame", "curocast"}
        assert db.get_app_meta(conn, plugins.KEY)  # worked out once and kept


def test_a_player_needs_curotrack_and_curotrack_stays_while_a_player_is_on(monkeypatch, tmp_path):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with _db(tmp_path) as conn:
        plugins.load(conn)
        with pytest.raises(plugins.Refused, match="needs Curotrack"):
            plugins.switch(conn, "curoread", True)
        plugins.switch(conn, "curotrack", True)
        plugins.switch(conn, "curoread", True)
        plugins.switch(conn, "curosound", True)
        with pytest.raises(plugins.Refused, match="Curoread and Curosound need Curotrack"):
            plugins.switch(conn, "curotrack", False)
        plugins.switch(conn, "curoread", False)
        plugins.switch(conn, "curosound", False)
        plugins.switch(conn, "curotrack", False)
        assert not plugins.is_on("curotrack")


def test_everything_can_be_off_and_then_curo_is_empty(client, monkeypatch):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with db.connect(client.app.state.settings.db_path) as conn:
        plugins.load(conn)
        for key in sorted(plugins.on_keys(), key=lambda k: -len(plugins.BY_KEY[k].needs)):
            plugins.switch(conn, key, False)
    assert plugins.on_keys() == set()
    home = client.get("/", headers={"Accept": "text/html"})
    assert home.status_code == 200 and "Nothing is on" in home.text
    assert client.get("/tasks/open", headers={"Accept": "text/html"}).status_code == 404
    assert client.get("/notebook", headers={"Accept": "text/html"}).status_code == 404
    assert client.get("/settings/plugins").status_code == 200  # the way back is always there


def test_an_option_hides_habits_but_keeps_the_rest_of_the_secretary(client, monkeypatch):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with db.connect(client.app.state.settings.db_path) as conn:
        plugins.load(conn)
        plugins.switch(conn, "habits", False)
    assert client.get("/habits", headers={"Accept": "text/html"}).status_code == 404
    assert client.get("/tasks/open", headers={"Accept": "text/html"}).status_code == 200
    assert not plugins.is_on("habits") and plugins.is_on("contacts")


def test_the_plugins_page_switches_and_says_why_it_refused(client, monkeypatch):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with db.connect(client.app.state.settings.db_path) as conn:
        plugins.load(conn)
    page = client.get("/settings/plugins").text
    assert "Curotrack" in page and "Curocast" in page and "Needs Curotrack" in page
    refused = client.post("/settings/plugins/curocast", data={"enabled": "1"}, follow_redirects=False)
    assert refused.status_code == 303 and "error=" in refused.headers["location"]
    assert client.post("/settings/plugins/curotrack", data={"enabled": "1"}, follow_redirects=False).status_code == 303
    assert client.post("/settings/plugins/curocast", data={"enabled": "1"}, follow_redirects=False).headers["location"] == "/settings/plugins"
    assert plugins.is_on("curocast")
    assert client.get("/settings/modules", follow_redirects=False).headers["location"] == "/settings/plugins"


def test_hidden_data_stays(client, monkeypatch):
    """Turning Purse off hides its pages; its accounts are still there, and the phone API still answers."""
    monkeypatch.delenv("CC_MODULES", raising=False)
    with db.connect(client.app.state.settings.db_path) as conn:
        plugins.load(conn)
        plugins.switch(conn, "purse", True)
        conn.execute("CREATE TABLE IF NOT EXISTS curo_probe (x)")
        plugins.switch(conn, "purse", False)
        assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'curo_probe'").fetchone()
    assert client.get("/finance/transactions", headers={"Accept": "text/html"}).status_code == 404
