"""UP-1 (István 2026-12-31): + opens a window at once, never a menu; the kinds it makes are tabs along the top of that window
(_kind_tabs.html), each swapping in its sibling's own New window."""

import re

import pytest


@pytest.fixture()
def app_client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from src import main
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files"), "CC_MODULES": "finance"}.items():
        monkeypatch.setenv(name, value)
    with TestClient(main.create_app()) as c:
        yield c


def _tabs(html: str) -> list[tuple[str, bool]]:
    block = re.search(r'<div class="qa-kinds kind-tabs".*?</div>', html, re.S)
    assert block, "no kind tabs"
    return [(href, "is-active" in cls) for cls, href in re.findall(r'<a class="(qa-kind[^"]*)" href="([^"]+)" data-modal data-modal-swap', block.group(0))]


def test_money_plus_opens_its_window_with_three_kinds(app_client):
    page = app_client.get("/finance/transactions").text
    head = page[page.index("<cd-header-bar"):page.index("</cd-header-bar>")]
    assert '<cd-menu slot="add"' not in head and 'href="/finance/transactions/new"' in head
    tabs = _tabs(app_client.get("/finance/transactions/new").text)
    assert [h for h, _ in tabs] == ["/finance/transactions/new", "/finance/transactions/new?type=transfer", "/finance/limits/new"]
    assert [on for _, on in tabs] == [True, False, False]
    assert [on for _, on in _tabs(app_client.get("/finance/transactions/new?type=transfer").text)] == [False, True, False]
    assert [on for _, on in _tabs(app_client.get("/finance/limits/new").text)] == [False, False, True]


def test_habits_plus_opens_new_habit_at_once(app_client):
    page = app_client.get("/habits").text
    head = page[page.index("<cd-header-bar"):page.index("</cd-header-bar>")]
    assert '<cd-menu slot="add"' not in head and 'href="/habits/new"' in head


def test_explorer_plus_opens_the_folder_window_with_its_kinds(app_client):
    """A file folder's + opens New folder; Note, File and Upload are its tabs, and the File window picks the kind or template."""
    page = app_client.get("/explorer?folder=files:Collections/Notes").text
    head = page[page.index("<cd-header-bar"):page.index("</cd-header-bar>")]
    assert '<cd-menu slot="add"' not in head and 'href="/explorer/files/new-folder?path=Collections%2FNotes"' in head
    tabs = _tabs(app_client.get("/explorer/files/new-folder?path=Collections/Notes").text)
    assert [h.split("?")[0] for h, _ in tabs] == ["/explorer/files/new-folder", "/notebook/new", "/explorer/files/new", "/explorer/files/upload"]
    assert [on for _, on in tabs] == [True, False, False, False]
    assert [on for _, on in _tabs(app_client.get("/notebook/new?folder=Collections/Notes").text)] == [False, True, False, False]
    assert [on for _, on in _tabs(app_client.get("/explorer/files/upload?path=Collections/Notes").text)] == [False, False, False, True]
    file_window = app_client.get("/explorer/files/new?path=Collections/Notes&kind=csv").text
    assert [on for _, on in _tabs(file_window)] == [False, False, True, False]
    picks = re.findall(r'<cd-option value="[^"]+"[^>]*>', file_window.replace("&amp;", "&"))
    assert len(picks) >= 2 and [re.search(r'value="([^"]+)"', t).group(1) for t in picks if " checked" in t] == ["/explorer/files/new?path=Collections%2FNotes&kind=csv"]
    assert "kind-tabs" not in app_client.get("/notebook/new").text  # the Notebook's own New note stays one window
