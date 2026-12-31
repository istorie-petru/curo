"""An empty Entries or Templates view of the Notebook says what is missing and offers to make one of those, not a note (sweep
2026-12-31: both said "No notes yet" with New note)."""

import pytest
from fastapi.testclient import TestClient

from src import modules


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    monkeypatch.setattr(modules, "is_enabled", lambda key: True)
    from src.main import create_app

    with TestClient(create_app(), base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
        yield c


def _empty(page: str) -> str:
    return page.split('class="nbp-list"', 1)[0].rsplit("</h2>", 1)[-1]


def test_empty_entries_offer_a_new_entry(client):
    shown = _empty(client.get("/notebook?view=terms").text)
    assert "No entries yet" in shown and 'href="/notebook/glossary/new"' in shown
    assert "No notes yet" not in shown


def test_empty_templates_offer_a_new_template(client):
    shown = _empty(client.get("/notebook?view=templates").text)
    assert "No templates yet" in shown and 'action="/notebook/templates"' in shown
    assert "No notes yet" not in shown


def test_an_empty_notebook_still_offers_a_new_note(client):
    assert "No notes yet" in client.get("/notebook").text
