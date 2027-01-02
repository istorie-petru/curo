"""Curo's plugins decide what shows (src/plugins.py): every one can be off, the secretary too; needs are kept; data stays."""

import json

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
        assert plugins.on_keys() == {"curodav", "curonotes", "curodemic", "documents", "purse", "curotrack", "curosound", "curocast", "pineart"}
        assert plugins.is_on("curoread") and plugins.is_on("curofinn")  # Tracker's Library and Movies parts (MG-9)
        assert db.get_app_meta(conn, plugins.KEY)  # worked out once and kept


def test_a_player_brings_curotrack_and_goes_with_it(monkeypatch, tmp_path):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with _db(tmp_path) as conn:
        plugins.load(conn)
        plugins.switch(conn, "curotrack", False)
        assert plugins.switch(conn, "curoread", True) == "Tracker is on too: Library is part of it."
        assert plugins.is_on("curotrack") and plugins.is_on("curoread")
        assert plugins.switch(conn, "curoread", False) == "" and plugins.is_on("curotrack")  # Tracker stays without its Library part
        assert plugins.switch(conn, "curosound", True) == ""
        assert plugins.switch(conn, "curotrack", False) == ""  # Music stands alone (MG-10)
        assert plugins.on_keys() >= {"curosound"} and not {"curotrack"} & plugins.on_keys() and not plugins.is_on("curoread")
        monkeypatch.setenv("CC_PLUGINS", "curotrack")
        with pytest.raises(plugins.Refused, match="Tracker"):
            plugins.switch(conn, "curotrack", False)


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
    assert "Tracker" in page and "plugin-curocast-form" in page  # every player has its row in Curotrack's group, on or off
    both = client.post("/settings/plugins/curocast", data={"enabled": "1"}, follow_redirects=False)
    assert both.status_code == 303 and "note=Tracker%20is%20on%20too" in both.headers["location"]
    assert plugins.is_on("curocast") and plugins.is_on("curotrack")
    assert "plugin-curocast-form" in client.get("/settings/plugins").text
    assert client.post("/settings/plugins/curocast", data={"enabled": "1"}, follow_redirects=False).headers["location"] == "/settings/plugins"
    assert client.post("/settings/plugins/curocast", data={"enabled": "maybe"}).status_code == 422
    assert client.post("/settings/plugins/nothing", data={"enabled": "1"}).status_code == 404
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


def test_home_without_the_secretary_opens_the_first_plugin_that_is_on(client, monkeypatch):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with db.connect(client.app.state.settings.db_path) as conn:
        plugins.load(conn)
        for key in list(plugins.on_keys()):
            plugins.switch(conn, key, False)
        plugins.switch(conn, "curoread", True)
    home = client.get("/", headers={"Accept": "text/html"}, follow_redirects=False)
    assert home.status_code == 303 and home.headers["location"] == "/curotrack"  # Curotrack came on with Curoread, and comes first


def test_without_the_secretary_the_header_offers_no_new_task(client):
    client.post("/settings/plugins/curodav", data={"enabled": "0"}, headers={"Origin": "http://testserver"})
    page = client.get("/notebook").text
    assert "/quick/add" not in page, "the + would open a window of a plugin that is off"
    assert client.get("/quick/add?default_tab=task").status_code == 404
    client.post("/settings/plugins/curodav", data={"enabled": "1"}, headers={"Origin": "http://testserver"})
    assert "/quick/add" in client.get("/calendar").text


def test_the_plugins_page_is_in_labelled_groups():
    """István 2026-12-26: Curodav, Curodemic and Curotrack are labels; under each, its parts and plugins with their own switches."""
    from src import plugins

    groups = {g["label"]: [r["key"] for r in g["items"]] for g in plugins.rows()}
    assert list(groups) == ["Secretary", "Scholar", "Tracker", "More"]
    assert groups["Secretary"] == ["tasks", "calendar", "explorer", "habits", "contacts", "curonotes"]
    assert groups["Scholar"] == ["academic", "documents", "lecture_notes", "citations"]
    assert groups["Tracker"] == ["curotrack", "curoread", "curofinn", "curosound", "curocast"]
    assert groups["More"] == ["purse", "pineart"]
    assert {k for keys in groups.values() for k in keys} >= set(plugins.BY_KEY) - {"curodav", "curodemic"}


def test_the_secretary_parts_switch_on_their_own(client, monkeypatch):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with db.connect(client.app.state.settings.db_path) as conn:
        plugins.load(conn)
        plugins.switch(conn, "explorer", False)
        plugins.switch(conn, "calendar", False)
    assert client.get("/explorer", headers={"Accept": "text/html"}).status_code == 404
    assert client.get("/calendar", headers={"Accept": "text/html"}).status_code == 404
    assert client.get("/tasks/open", headers={"Accept": "text/html"}).status_code == 200
    assert plugins.is_on("curodav")
    with db.connect(client.app.state.settings.db_path) as conn:
        for key in ("tasks", "habits", "contacts"):
            plugins.switch(conn, key, False)
        assert not plugins.is_on("curodav")  # its last part went: the secretary is off
        plugins.switch(conn, "calendar", True)  # one part brings it back, showing that part only
        assert plugins.is_on("curodav") and plugins.is_on("calendar") and not plugins.is_on("tasks") and not plugins.is_on("explorer")


def test_curodemic_parts_switch_on_their_own(monkeypatch, tmp_path):
    monkeypatch.delenv("CC_MODULES", raising=False)
    with _db(tmp_path) as conn:
        conn.execute("DELETE FROM app_meta WHERE key IN ('curo_plugins', 'modules_enabled')")
        plugins.load(conn)
        assert not plugins.is_on("curodemic")
        plugins.switch(conn, "citations", True)  # the plugin comes on with only the citation system
        assert plugins.is_on("curodemic") and plugins.is_on("citations") and not plugins.is_on("academic")
        assert modules.is_enabled("citations") and not modules.is_enabled("academic") and not modules.is_enabled("teaching")
        plugins.switch(conn, "academic", True)
        assert modules.is_enabled("academic") and modules.is_enabled("teaching")
        plugins.switch(conn, "citations", False)
        plugins.switch(conn, "academic", False)
        assert not plugins.is_on("curodemic")


def test_the_server_tells_the_phones_which_plugins_and_parts_show(client, monkeypatch):
    """A phone hides what the server hides: Curoread and Curofinn share one older module, so only plugin keys tell them apart."""
    from src import api_service
    with db.connect(client.app.state.settings.db_path) as conn:
        plugins.load(conn)
        plugins.switch(conn, "habits", False)
    shown = api_service.server()["plugins"]
    assert "curodav" in shown and "contacts" in shown and "habits" not in shown and "curofinn" not in shown
    assert "plugins" in api_service.FEATURES


def test_an_option_the_server_forces_says_so_and_refuses_to_go_off(monkeypatch, tmp_path):
    # PL-3 (audit 2): Academic held on by CC_MODULES showed a switch that did nothing; now it says Always on and refuses.
    monkeypatch.setenv("CC_MODULES", "academic")
    with _db(tmp_path) as conn:
        plugins.load(conn)
        rows = {i["key"]: i for g in plugins.rows() for i in g["items"]}
        assert rows["academic"]["forced"] and not rows["tasks"]["forced"]
        with pytest.raises(plugins.Refused):
            plugins.switch(conn, "academic", False)
        plugins.switch(conn, "tasks", False)  # an option nothing forces still goes
        plugins.switch(conn, "tasks", True)


def test_tasks_off_takes_tasks_away_and_keeps_habits_reachable(client, tmp_path):
    # PL-1 (audit 2): with Tasks off, Home has no task section, the Habits page has no List and Board switch, Habits has its own
    # sidebar link, and a habit's window opens (it lives under /habits, not /tasks).
    from src import sidebar_apps
    from src.header_views import header_views

    with _db(tmp_path) as conn:
        db.upsert_task(conn, {"uid": "t-off", "title": "Hidden errand", "description": "", "status": "active", "due_at": "2020-01-01",
                              "created_at": "2020-01-01T00:00:00Z"})
        plugins.switch(conn, "tasks", False)
        assert header_views("tasks", "habits") == []
        keys = [a["key"] for a in sidebar_apps.layout(conn, modules.is_enabled)]
        assert "habits" in keys and "tasks" not in keys
        home = client.get("/", headers={"accept": "text/html"}).text
        assert "Hidden errand" not in home and "Overdue" not in home
        assert client.get("/habits/new", headers={"accept": "text/html"}).status_code == 200
        assert client.get("/tasks/new", headers={"accept": "text/html"}).status_code == 404
        plugins.switch(conn, "tasks", True)
        keys = [a["key"] for a in sidebar_apps.layout(conn, modules.is_enabled)]
        assert "habits" not in keys and "tasks" in keys
        assert [v["key"] for v in header_views("tasks", "list")][:2] == ["list", "board"]


def test_a_page_of_a_plugin_that_is_off_says_so(client, tmp_path):
    # PL-2 (audit 2): not "does not exist, or it was deleted", but what is off and where to turn it on.
    with _db(tmp_path) as conn:
        plugins.switch(conn, "contacts", False)
        page = client.get("/contacts", headers={"accept": "text/html"})
        assert page.status_code == 404 and "Contacts is off" in page.text and 'href="/settings/plugins"' in page.text
        assert plugins.owner_name("/settings/plugins") == "" and plugins.owner_name("/finance/transactions") == "Money"
        plugins.switch(conn, "contacts", True)


def test_curogame_is_gone_and_its_games_stay_in_curotrack(client, monkeypatch, tmp_path):
    """István 2026-12-27 (D35): games are only tracked. A stored choice naming Curogame loads without it, its address leads to
    Curotrack, its collections are Curotrack's and Steam is one of Curotrack's own sources."""
    from src.plugins.curotrack import plack_collections, plack_web

    with _db(tmp_path) as conn:
        db.set_app_meta(conn, plugins.KEY, '{"on": ["curotrack", "curogame"], "off": []}')
        plugins.load(conn)
        assert "curotrack" in plugins.on_keys() and "curogame" not in plugins.on_keys() and "curogame" not in plugins.BY_KEY
    got = client.get("/curogame?open=abc", headers={"accept": "text/html"}, follow_redirects=False)
    assert got.status_code == 301 and got.headers["location"] == "/curotrack?open=abc"
    assert "steam" in plack_web.PLACK_SOURCES
    monkeypatch.setattr(db, "plack_collections", lambda conn: [{"uid": "c1", "name": "Played", "description": "", "part": "game",
                                                                 "rules_json": "", "entries": [], "has_picture": False}])
    assert plack_collections.listing(None, [])[0]["part"] == ""


def test_every_app_opens_by_its_name_today_and_the_names_it_had(client, tmp_path):
    """István 2026-12-31: more ways into an app (/feeds, not only /curocast), and the # either given or not, for every one-page app."""
    with _db(tmp_path) as conn:
        for key in ("purse", "curotrack", "curoread", "curofinn", "curosound", "curocast", "pineart", "curodemic"):
            plugins.switch(conn, key, True)
    html = {"accept": "text/html"}

    def lands(url):
        got = client.get(url, headers=html, follow_redirects=False)
        assert got.status_code in (301, 302, 303, 307), url
        return got.headers["location"]

    assert lands("/feeds/links") == "/curocast#/links" and lands("/curocast/links") == "/curocast#/links"
    assert lands("/podcasts") == "/curocast#/podcasts" and lands("/feeds?show=starred") == "/curocast#/saved"
    assert lands("/curocast/feed/abc?q=x") == "/curocast#/feed/abc?q=x"
    assert lands("/tracker") == "/curotrack" and lands("/library") == "/curotrack" and lands("/library?open=u1") == "/curotrack?open=u1"
    assert lands("/movies/item/3") == "/curotrack#/item/3" and lands("/curoread") == "/curotrack" and lands("/music") == "/sound" and lands("/music/songs") == "/sound#/songs"
    assert lands("/art") == "/pineart" and lands("/money/accounts") == "/finance/accounts" and lands("/money") == "/finance/transactions"
    assert lands("/notes") == "/notebook" and lands("/scholar") == "/academic" and lands("/secretary/tasks/open") == "/tasks/open"
    assert client.get("/library/new", headers=html, follow_redirects=False).status_code == 200  # a page of its own comes first
    assert client.get("/curocast/nothing", headers={"accept": "application/json"}).status_code == 404  # a script's miss stays a miss
    with _db(tmp_path) as conn:
        plugins.switch(conn, "pineart", False)
        page = client.get("/art", headers=html, follow_redirects=False)
        assert page.status_code == 404 and "Art is off" in page.text
        plugins.switch(conn, "pineart", True)


def test_a_choice_from_before_curo_7_keeps_library_and_movies_as_they_were(monkeypatch, tmp_path):
    """MG-9: Library and Movies became Tracker's parts. A choice kept before (no "v") that had them off keeps them hidden; one that
    had them on, or a server that forced them on with the old Library module, keeps them showing. The upgrade is kept once."""
    monkeypatch.delenv("CC_MODULES", raising=False)
    monkeypatch.delenv("CC_PLUGINS", raising=False)
    with _db(tmp_path) as conn:
        db.set_app_meta(conn, plugins.KEY, json.dumps({"on": ["curodav", "curotrack", "curofinn"], "off": []}))
        plugins.load(conn)
        assert plugins.is_on("curotrack") and plugins.is_on("curofinn") and not plugins.is_on("curoread")
        kept = json.loads(db.get_app_meta(conn, plugins.KEY))
        assert kept["v"] == plugins.VERSION and kept["off"] == ["curoread"] and "curofinn" not in kept["on"]
        plugins.load(conn)  # twice changes nothing
        assert json.loads(db.get_app_meta(conn, plugins.KEY)) == kept
        monkeypatch.setenv("CC_MODULES", "library")
        db.set_app_meta(conn, plugins.KEY, json.dumps({"on": ["curodav", "curotrack"], "off": []}))
        plugins.load(conn)
        assert plugins.is_on("curoread") and plugins.is_on("curofinn")


def test_music_works_with_tracker_off(client, tmp_path):
    """MG-10: Music never used Tracker's lists; with Tracker off its page still answers and Tracker's does not."""
    with _db(tmp_path) as conn:
        plugins.switch(conn, "curosound", True)
        plugins.switch(conn, "curotrack", False)
        assert plugins.is_on("curosound") and not plugins.is_on("curotrack")
    html = {"accept": "text/html"}
    try:
        got = client.get("/sound", headers=html)
        assert got.status_code == 200, got.text[:300]
        assert client.get("/curotrack", headers=html).status_code == 404
    finally:
        with _db(tmp_path) as conn:
            plugins.switch(conn, "curotrack", True)


def test_a_plugin_that_is_off_answers_no_api_and_lists_no_mcp_tools(client, monkeypatch):
    """PL-3 (István 2027-01-02, "Both off"): off, Money's /api/v1 part answers 404 with what is off, its MCP tools are not listed and
    refuse when called; the shell's API still answers; on again, all of it answers as before. Its data stays throughout."""
    from src import mcp_server

    monkeypatch.delenv("CC_MODULES", raising=False)
    everything = {"scopes": "read write read:finance write:finance"}

    def money(on: bool):
        with db.connect(client.app.state.settings.db_path) as conn:
            plugins.load(conn)
            plugins.switch(conn, "purse", on)
            return conn

    from src import access_tokens

    with db.connect(client.app.state.settings.db_path) as conn:
        key = {"Authorization": "Bearer " + access_tokens.create_personal_token(conn, "Script", "read read:finance write:finance")[1]}
    money(True)
    assert client.get("/api/v1/finance", headers=key).status_code == 200
    assert "finance_overview" in {t.name for t in mcp_server.visible_tools(everything)}
    money(False)
    got = client.get("/api/v1/finance", headers=key)
    assert got.status_code == 404 and got.json()["detail"] == {"error": "plugin_off", "message": "Money is off on this server."}
    assert client.post("/api/v1/finance/transactions", json={}, headers=key).status_code == 404  # every method, not only reading
    assert not {"finance_overview", "save_transaction"} & {t.name for t in mcp_server.visible_tools(everything)}
    with db.connect(client.app.state.settings.db_path) as conn:
        call = mcp_server.handle(conn, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "finance_overview", "arguments": {}}}, everything)
    assert call["error"]["message"] == "Unknown tool: finance_overview"
    assert client.get("/api/v1/server", headers=key).status_code == 200 and client.get("/api/v1/tags", headers=key).status_code == 200  # the shell's own
    money(True)
    assert client.get("/api/v1/finance", headers=key).status_code == 200


def test_every_api_part_and_mcp_tool_belongs_to_a_switch_that_exists():
    """The owners in API_PARTS and the MCP tools' owners are keys the Plugins page switches (a plugin, an option, or a module one
    switches on), so a typo never leaves a part answering while its plugin is off."""
    from src import mcp_server

    known = {p.key for p in plugins.PLUGINS} | set(plugins.OPTION) | {m for p in plugins.PLUGINS for m in p.modules} \
        | {m for o in plugins.OPTION.values() for m in o.modules}
    owners = {k for _, k in plugins.API_PARTS if k} | set(mcp_server._MODULE_OF.values())
    assert owners <= known, owners - known
    assert all(plugins.owner_name_of(k) for k in owners)
    assert plugins.api_owner("/api/v1/media/music/tracks") == "curosound" and plugins.api_owner("/api/v1/media/items") == "curotrack"
    assert plugins.api_owner("/api/v1/notebook/sources") == "citations" and plugins.api_owner("/api/v1/notebook/notes") == "notebook"
    assert plugins.api_owner("/api/v1/media/now") is None and plugins.api_owner("/api/v1/files/content") is None
    assert plugins.api_owner("/api/v1/mediax") is None
