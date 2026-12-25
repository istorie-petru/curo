"""The plugin contract (curo.contract): switches, needs, guards, own data, and the static rules."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from curo import contract, contract_check, migrations
from curo.app import create_app, prepare
from curo.config import Settings
from curo.contract import PluginError

from helpers import plugin

pytestmark = pytest.mark.core

SERVER = Path(__file__).resolve().parent.parent / "server"


def test_keys_and_needs_are_checked():
    with pytest.raises(PluginError):
        contract.validate([plugin("Bad-Key")])
    with pytest.raises(PluginError):
        contract.validate([plugin("a"), plugin("a")])
    with pytest.raises(PluginError, match="not installed"):
        contract.validate([plugin("read", needs=("track",))])
    with pytest.raises(PluginError, match="circle"):
        contract.validate([plugin("a", needs=("b",)), plugin("b", needs=("a",))])


def test_with_no_plugins_curo_is_empty(settings):
    client = TestClient(create_app(settings, []))
    assert client.get("/api/v1/shell/plugins").json() == []
    assert client.get("/api/v1/shell/health").json() == {"ok": True, "plugins_on": []}


def test_default_on_plugins_start_on_and_others_off(settings):
    runtime = prepare(settings, [plugin("secretary", default_on=True), plugin("notes")])
    assert runtime.enabled() == {"secretary"}


def test_routes_answer_404_while_off_and_data_survives(settings):
    client = TestClient(create_app(settings, [plugin("notes")], start_workers=False))
    assert client.get("/api/v1/notes/items").status_code == 404
    assert client.put("/api/v1/shell/plugins/notes", json={"on": True}).json()["on"] is True
    client.post("/api/v1/notes/items", params={"title": "first"})
    assert client.get("/api/v1/notes/items").json() == ["first"]
    client.put("/api/v1/shell/plugins/notes", json={"on": False})
    assert client.get("/api/v1/notes/items").status_code == 404
    client.put("/api/v1/shell/plugins/notes", json={"on": True})
    assert client.get("/api/v1/notes/items").json() == ["first"]


def test_needs_decide_the_order_of_switching(settings):
    client = TestClient(create_app(settings, [plugin("track"), plugin("read", needs=("track",))], start_workers=False))
    refused = client.put("/api/v1/shell/plugins/read", json={"on": True})
    assert refused.status_code == 409 and "Track" in refused.json()["detail"]
    assert client.put("/api/v1/shell/plugins/track", json={"on": True}).status_code == 200
    assert client.put("/api/v1/shell/plugins/read", json={"on": True}).status_code == 200
    refused = client.put("/api/v1/shell/plugins/track", json={"on": False})
    assert refused.status_code == 409 and "Read" in refused.json()["detail"]
    assert client.put("/api/v1/shell/plugins/nothing", json={"on": True}).status_code == 404


def test_each_plugin_has_its_own_database_and_folder(settings):
    runtime = prepare(settings, [plugin("a", default_on=True), plugin("b", default_on=True)])
    a, b = runtime.contexts["a"], runtime.contexts["b"]
    assert a.db_path != b.db_path and a.db_path.parent == settings.data_dir / "plugins" / "a"
    assert a.files.is_dir() and a.files != b.files
    with a.connect() as conn:
        assert migrations.applied(conn) == {1}


def test_a_plugin_is_migrated_when_first_turned_on(settings):
    runtime = prepare(settings, [plugin("late")])
    assert not runtime.contexts["late"].db_path.exists()
    runtime.switch("late", True)
    with runtime.contexts["late"].connect() as conn:
        assert migrations.applied(conn) == {1}


def test_forced_plugins_come_on_with_what_they_need(tmp_path):
    settings = Settings(data_dir=tmp_path / "d", forced_plugins=frozenset({"read"}))
    runtime = prepare(settings, [plugin("track"), plugin("read", needs=("track",))])
    assert runtime.enabled() == {"track", "read"}


def test_installed_plugins_keep_the_contract():
    installed = contract.discover()
    needs = {p.key: p.needs for p in installed}
    contract.validate(installed)
    assert contract_check.check(SERVER, needs) == []


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_the_static_check_finds_breaches(tmp_path):
    _write(tmp_path, "curo/__init__.py", "")
    _write(tmp_path, "curo/app.py", "from .plugins.notes import manifest\nNAME = 'notes'\n")
    _write(tmp_path, "curo/plugins/__init__.py", "")
    _write(tmp_path, "curo/plugins/notes/__init__.py", "")
    _write(tmp_path, "curo/plugins/notes/x.py", "from curo.plugins.track import store\n")
    _write(tmp_path, "curo/plugins/read/x.py", "from curo.plugins.track.interface import tracked\nfrom ..track import store\n")
    _write(tmp_path, "curo/plugins/track/__init__.py", "")
    problems = contract_check.check(tmp_path, {"notes": (), "track": (), "read": ("track",)})
    text = "\n".join(problems)
    assert "the shell imports plugin notes" in text
    assert "the shell names plugin 'notes'" in text
    assert "plugin notes imports curo.plugins.track.store" in text
    assert "plugin read imports curo.plugins.track.store" in text
    assert "track.interface" not in text.replace("curo.plugins.<need>.interface", "")
    assert len(problems) == 4
