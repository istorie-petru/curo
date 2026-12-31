"""The Tasks list names its date sections in the reader's language, while each section keeps its English name as the key a drop
and "Load more" send back (sweep 2026-12-31: Overdue, Today, This week, Later and Completed showed in English on a Romanian page)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from src import clock, db, modules


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setattr(modules, "is_enabled", lambda key: True)
    from src.main import create_app

    with TestClient(create_app(), base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
        yield c


def _task(client, uid, offset=None, status="active"):
    due = (clock.today() + timedelta(days=offset)).isoformat() if offset is not None else None
    with db.connect(client.app.state.settings.db_path) as conn:
        db.upsert_task(conn, {"uid": uid, "title": uid, "description": "", "status": status, "tags": [],
                              "created_at": datetime.now(timezone.utc).isoformat(), "due_at": due})


def test_date_sections_show_in_romanian_and_keep_their_english_keys(client):
    for uid, offset in (("late", -2), ("now", 0), ("far", 30)):
        _task(client, uid, offset)
    _task(client, "fin", status="done")
    client.post("/settings/language/interface", data={"language": "ro"})
    page = client.get("/tasks").text
    for shown in ("Întârziat", "Azi", "Mai târziu", "Terminate"):
        assert shown in page
    assert 'data-name="Later"' in page and 'data-name="Overdue"' in page
    assert ">Later<" not in page and ">Completed<" not in page
