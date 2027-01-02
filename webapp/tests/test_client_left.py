"""A browser that leaves while an answer is sent is not an error (CQ-10): Logs showed ERROR "Unhandled error on GET /static/..."
for every closed tab or skipped song (anyio.EndOfStream through the middlewares)."""

from __future__ import annotations

import logging

import anyio
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch, tmp_path):
    for name, value in (("CC_DB_PATH", tmp_path / "c.sqlite"), ("CC_BACKUP_DIR", tmp_path / "bk"), ("CC_FILES_DIR", tmp_path / "files"), ("CC_SKIP_AUTH", "1")):
        monkeypatch.setenv(name, str(value))
    from src.main import create_app

    with TestClient(create_app()) as made:
        yield made


def _raising(client, path, exc):
    def boom():
        raise exc

    client.app.add_api_route(path, boom)
    return TestClient(client.app, raise_server_exceptions=False)


def test_a_client_that_left_is_logged_as_information(client, caplog):
    quiet = _raising(client, "/left-early", anyio.EndOfStream())
    with caplog.at_level(logging.INFO):
        assert quiet.get("/left-early").status_code == 499
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert any("Client left" in r.getMessage() for r in caplog.records)


def test_a_real_error_is_still_an_error(client, caplog):
    loud = _raising(client, "/really-broken", ValueError("broken"))
    with caplog.at_level(logging.INFO):
        assert loud.get("/really-broken").status_code == 500
    assert any(r.levelno >= logging.ERROR and "Unhandled error" in r.getMessage() for r in caplog.records)
