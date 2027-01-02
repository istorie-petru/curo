"""L3.5: a body that cannot be used is refused with 422, `error` and `message`, on every /api/v1 call that takes one."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from src import api_contract, db, main, plugins


@pytest.fixture
def client(monkeypatch, tmp_path):
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files")}.items():
        monkeypatch.setenv(name, value)
    with TestClient(main.create_app(), raise_server_exceptions=False) as c:
        with db.connect(tmp_path / "c.sqlite") as conn:
            for plugin in plugins.PLUGINS:
                plugins.switch(conn, plugin.key, True)
        yield c


def _takes_json(document):
    for path, ways in document["paths"].items():
        for method, spec in ways.items():
            if "application/json" in spec.get("requestBody", {}).get("content", {}):
                yield method, re.sub(r"\{[^}]+\}", "0", path)


def test_every_call_that_takes_a_body_refuses_one_it_cannot_read_with_a_reason(client):
    calls = list(_takes_json(api_contract.document()))
    assert len(calls) > 50
    wrong = []
    for method, path in calls:
        got = client.request(method.upper(), path, content=b"{", headers={"Content-Type": "application/json"})
        detail = got.json().get("detail") if got.headers.get("content-type", "").startswith("application/json") else None
        if got.status_code != 422 or not isinstance(detail, dict) or not detail.get("error") or not detail.get("message"):
            wrong.append(f"{method.upper()} {path}: {got.status_code} {got.text[:80]}")
    assert not wrong, f"{len(wrong)} of {len(calls)}:\n" + "\n".join(wrong)
