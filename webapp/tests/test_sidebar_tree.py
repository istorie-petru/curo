"""The spaces as Home's views (deps.py::home_views, since 2026-12-26 instead of the sidebar's spaces) and the sidebar around them.
Before: the nav rail's Groups tree and Pinned section (base.html). Originally the collapsible
Spaces/Projects tree (2026-08-29 sidebar redesign slice 13a); rewritten for
labels-as-modules slice c (2026-09-25): every group (the text label_group)
gets an entry linking to /groups/<name>, its chevron reveals its members
that have "Pin to sidebar" on, and pinned labels with no group are listed
flat under "Pinned". The rail-wide expand toggle is present on every page.

Uses a request with a fake app because deps.py's sidebar helpers open their
own connection off request.app.state.settings.db_path."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from cd_tags import tag
from starlette.requests import Request

from src import db
from src.routers import contacts as contacts_router
from src.routers import label_pages
from src.routers import labels as labels_router
from src.routers import projects as projects_router
from src.routers import spaces as spaces_router


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@pytest.fixture()
def conn(tmp_path):
    db_path = tmp_path / "cache.sqlite"
    with db.connect(db_path) as c:
        yield c


def _request(path, conn):
    db_path = Path(conn.execute("PRAGMA database_list").fetchone()[2])
    fake_app = SimpleNamespace(state=SimpleNamespace(settings=SimpleNamespace(db_path=db_path)))
    req = Request(
        {
            "type": "http",
            "method": "GET",
            "path": path,
            "query_string": b"",
            "scheme": "http",
            "server": ("testserver", 80),
            "root_path": "",
            "headers": [],
        }
    )
    req.scope["app"] = fake_app
    return req


def _label(conn, name, **extra):
    row = {"name": name, "created_at": _now()}
    row.update(extra)
    db.upsert_label_config(conn, row)


def _tag(conn, name, space, **extra):
    db.ensure_group(conn, space)
    _label(conn, name, label_group=space, **extra)


def _page(conn, path="/tasks"):
    return label_pages.group_page("Uni", _request("/groups/Uni", conn), conn=conn).body.decode() if path == "/groups/Uni" else \
        labels_router.manage_labels(_request("/settings/labels", conn), conn=conn).body.decode()


class TestSpacesAreHomeViews:
    """István 2026-12-26: the sidebar has no spaces; the spaces chosen for it are views in Home's header switch."""

    def test_the_sidebar_has_no_spaces(self, conn):
        _tag(conn, "CS101", "Uni")
        body = _page(conn)
        assert ">Spaces</div>" not in body and "tab-btn-space" not in body and 'href="/groups/Uni" class="tab-btn' not in body

    def test_a_space_page_lights_home_and_switches_between_home_views(self, conn):
        _tag(conn, "CS101", "Uni")
        db.ensure_group(conn, "Work")
        conn.commit()
        body = _page(conn, "/groups/Uni")
        bar = body.split('id="mobile-nav-drawer"', 1)[1].split("</nav>", 1)[0]
        assert 'data-tab="dashboard" class="tab-btn tab-btn-app active"' in bar
        assert '<a slot="views" class="header-view" href="/">All</a>' in body
        assert '<a slot="views" class="header-view active" href="/groups/Uni" aria-current="page">Uni</a>' in body
        assert 'href="/groups/Work">Work</a>' in body and "?view=agenda" not in body

    def test_a_space_that_is_not_a_view_keeps_its_own_switch(self, conn):
        _tag(conn, "CS101", "Uni")
        db.set_group_sidebar(conn, "Uni", False, 0)
        conn.commit()
        body = _page(conn, "/groups/Uni")
        assert 'href="/groups/Uni?view=agenda"' in body and '<a slot="views" class="header-view" href="/">All</a>' not in body

    def test_there_is_no_pinned_section(self, conn):
        _tag(conn, "CS101", "Uni", sidebar_pin=1)
        assert ">Pinned</div>" not in _page(conn)


class TestExpandToggle:
    """The button that opens the full sidebar sits in the page's header bar (István 2026-12-10), not on the ribbon."""

    def test_the_header_bar_opens_the_main_sidebar(self, conn):
        for _ in range(2):  # without spaces, and with one
            body = _page(conn)
            assert tag(body, "cd-header-bar")["side"] == "main" and 'id="sidebar-expand-toggle"' not in body
            _tag(conn, "CS101", "Uni")


class TestSidebarQuickAdd:

    def test_contacts_page_points_quick_add_at_contact_tab(self, conn):
        # 2026-09-14 (direct request, "the quick add should support both
        # contacts and labels"): quick_add.html grew a Contact tab, so the
        # sidebar's global "+" no longer special-cases Contacts into its
        # own standalone /contacts/new modal -- it opens the same merged
        # /quick/add modal as every other page, just pre-focused on
        # Contact via `default_tab`.
        resp = contacts_router.list_contacts(_request("/contacts", conn), conn=conn)
        body = resp.body.decode()
        assert 'class="header-add" href="/quick/add?default_tab=contact"' in body

    def test_a_settings_page_has_no_add_in_its_header(self, conn):
        resp = labels_router.manage_labels(_request("/settings/labels", conn), conn=conn)
        body = resp.body.decode()
        # The header's look is FR-1's (the usual bar with Up); what matters here is that it has no Add.
        head = tag(body, "cd-header-bar").inner
        assert 'slot="add"' not in head and 'class="header-add"' not in body


def test_home_views_can_be_hidden_and_reordered(conn):
    from src import deps

    for name, space in (("Work", "Work space"), ("Home", "Home space")):
        _tag(conn, name, space)
    db.set_group_sidebar(conn, "Work space", True, 2)
    db.set_group_sidebar(conn, "Home space", True, 1)
    views = deps.home_views(_request("/", conn))
    assert [(v["label"], v["url"], v["active"]) for v in views] == [
        ("All", "/", True), ("Home space", "/groups/Home%20space", False), ("Work space", "/groups/Work%20space", False)]
    db.set_group_sidebar(conn, "Home space", False, 1)
    assert [v["label"] for v in deps.home_views(_request("/", conn), "work space")] == ["All", "Work space"]
    assert deps.home_views(_request("/", conn), "Work space")[1]["active"]
    db.set_group_sidebar(conn, "Work space", False, 2)
    assert deps.home_views(_request("/", conn)) is None  # no space is a view: Home keeps a bare header


def _search_spec(body):
    """What the header search was handed (header_bar's <template slot="search-spec" data-hb=...>)."""
    import html
    import json
    import re
    return json.loads(html.unescape(re.search(r'slot="search-spec" data-hb=\'([^\']*)\'', body).group(1)))


def test_a_space_view_is_home_cut_to_the_space(conn):
    """István 2026-12-26 ("a bit of an update"): a space's view has Home's layout and no Journal; its tags narrow it from the header
    search's Filters (István 2026-12-27: no chips row in the page, no colour dots on the views)."""
    _tag(conn, "CS101", "Uni", color="red")
    _tag(conn, "Art", "Uni")
    conn.commit()
    body = _page(conn, "/groups/Uni")
    spec = _search_spec(body)
    tags = next(f for f in spec["filters"] if f["name"] == "scope")
    assert [o[0] for o in tags["options"]] == ["Art", "CS101"] and spec["station"] and spec["filter-action"] == "/groups/Uni"
    assert 'class="sec-chips"' not in body
    assert "/notebook/journal/week" not in body and "ov-heading" not in body
    assert "header-view-dot" not in body  # the views are words only, a red tag's space too
    db.set_group_sidebar(conn, "Uni", False, 0)
    conn.commit()
    assert '"station": true' not in _page(conn, "/groups/Uni")  # not a view: the space keeps its own page and plain search


def test_home_has_at_most_three_space_views_picked_in_settings(conn):
    """István 2026-12-26: Home has at most four views, itself and three spaces, picked in Settings > Appearance."""
    from src import deps
    from src.routers import settings_sidebar

    for n in range(5):
        _tag(conn, f"T{n}", f"S{n}")
    conn.commit()
    assert [v["label"] for v in deps.home_views(_request("/", conn))] == ["All", "S0", "S1", "S2"]  # all shown by default: the first three
    settings_sidebar.set_home_view(slot=1, space="S4", x_requested_with=None, conn=conn)
    assert [g["name"] for g in db.home_view_spaces(conn)] == ["S4", "S1", "S2"]
    settings_sidebar.set_home_view(slot=3, space="S4", x_requested_with=None, conn=conn)  # moves it from the first slot
    assert [g["name"] for g in db.home_view_spaces(conn)] == ["S1", "S4"]
    settings_sidebar.set_home_view(slot=2, space="", x_requested_with=None, conn=conn)
    assert [g["name"] for g in db.home_view_spaces(conn)] == ["S1"]
    assert settings_sidebar.set_home_view(slot=4, space="S0", x_requested_with=None, conn=conn).status_code == 400



@pytest.fixture()
def app_client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from src import main
    for name, value in {"CC_DB_PATH": str(tmp_path / "c.sqlite"), "CC_BACKUP_DIR": str(tmp_path / "bk"), "CC_SKIP_AUTH": "1",
                        "CC_FILES_DIR": str(tmp_path / "files")}.items():
        monkeypatch.setenv(name, value)
    with TestClient(main.create_app()) as c:
        yield c


@pytest.mark.parametrize("path", ["/tasks", "/search?q=a", "/finance/transactions"])
def test_pages_with_filters_open_them_from_the_search(app_client, path):
    """István 2026-12-27: the search is the page's filter station; a page that hands it filters opens them when it is focused."""
    spec = _search_spec(app_client.get(path).text)
    assert spec["station"] is True and spec["filters"]


@pytest.mark.parametrize("path", ["/sound", "/pineart", "/curocast", "/habits", "/contacts"])
def test_the_apps_searches_are_filter_stations_too(app_client, path):
    """István 2026-12-27 (coordinator: "everywhere"): the apps' own Filters open from their search as well; Habits has none to
    pick, so typing narrows its habits in place."""
    spec = _search_spec(app_client.get(path).text)
    assert spec["station"] is True
    if path == "/habits":
        assert spec["narrow"] == {"items": ".habit-card", "groups": ".habits-section", "text": ".habit-card-title"}
    if path == "/curocast":
        assert spec["filters-attr"] == "data-cst-filters"


def test_the_task_board_takes_the_lists_when_and_words(app_client):
    """The board hands the search the list's When and keeps its words (?q=), and only the tasks they pick are on it; Enter in
    the header opens the search page on Tasks (FR-4) while a picked When stays on the board."""
    import datetime
    today = datetime.date.today().isoformat() + "T12:00"
    for title, due in (("Board due today", today), ("Board due later", "")):
        app_client.post("/tasks", data={"title": title, "due_at": due})
    page = app_client.get("/tasks/board?date_filter=today").text
    spec = _search_spec(page)
    assert spec["station"] is True and spec["action"] == "/search" and spec["keep"] == [["type", "task"]]
    assert spec["filter-action"] == "/tasks/board"
    assert [f["value"] for f in spec["filters"] if f["name"] == "date_filter"] == ["today"]
    assert "Board due today" in page and "Board due later" not in page
    page = app_client.get("/tasks/board?q=later").text
    assert "Board due later" in page and "Board due today" not in page


def _all_on(app_client):
    """Money, Documents and Scholar on, as their pages and search sections need."""
    from src import db, plugins

    with db.connect(app_client.app.state.settings.db_path) as conn:
        for key in ("curonotes", "curodemic", "documents", "purse"):
            assert plugins.switch(conn, key, True) in ("", None) or plugins.is_on(key), key


def test_enter_in_a_pages_search_opens_the_search_page_on_its_kind(app_client):
    """FR-4 (István 2026-12-31): the header search of Tasks, Habits, Notebook and Contacts opens /search on that kind, not the
    page filtered in place; the page's own Filters still go to the page, and the kind is one the search page knows."""
    from src import search_page

    _all_on(app_client)
    kinds = dict(search_page.kinds())
    for page, kind, filtered in (("/tasks", "task", "/tasks"), ("/habits", "habit", None), ("/notebook", "note", "/notebook"),
                                 ("/contacts", "contact", "/contacts"), ("/finance/transactions", "money", "/finance/transactions"),
                                 ("/finance/accounts", "money", "/finance/accounts"), ("/documents", "document", None),
                                 ("/notebook/sources", "source", "/notebook/sources"), ("/notebook/glossary", "glossary", None)):
        spec = _search_spec(app_client.get(page).text)
        assert spec["action"] == "/search" and spec["keep"] == [["type", kind]] and kind in kinds, page
        assert (spec["filter-action"] or "").split("?")[0] == (filtered or ""), page  # the page's own choices (a month) ride along
        assert spec["placeholder"] != "Search everything", page


def test_the_search_page_finds_what_the_modules_pages_held(app_client):
    """The kinds Money, Documents, Sources and Glossary add (FR-4) are sections of the search page: a transaction and an entry are
    found there, under their own heading and not again under Pages and more, and each section leaves with its plugin."""
    from src import db, modules

    from src.plugins.purse import finance

    _all_on(app_client)
    with db.connect(app_client.app.state.settings.db_path) as conn:
        account, _ = finance.validate_account(conn, dict(name="Cash", type="cash", currency="RON", opening_balance="0", opening_date="2027-01-01"))
        finance.save_account(conn, account)
        clean, error = finance.validate_transaction(conn, dict(date="2027-01-02", type="expense", amount="12", description="Zanzibar coffee",
                                                               account_uid=finance.list_accounts(conn)[0]["uid"], tags=[]))
        assert error is None, error
        finance.save_transaction(conn, clean)
        db.upsert_glossary_term(conn, {"term": "Zanzibar treaty", "definition": "An entry."})
        conn.commit()
    page = app_client.get("/search?q=zanzibar").text
    assert 'data-search-kind="money"' in page and 'data-search-kind="glossary"' in page
    assert "Zanzibar coffee" in page and "Zanzibar treaty" in page
    assert 'data-search-kind="other"' not in page
    one = app_client.get("/search?q=zanzibar&type=money").text
    assert "Zanzibar coffee" in one and "Zanzibar treaty" not in one
    assert "money" in {s.kind for s in modules.search_sections()}
