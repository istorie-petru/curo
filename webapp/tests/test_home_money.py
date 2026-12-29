"""A space's view of Home with little in it shows the latest transactions from Purse (István 2026-12-27): the space's own (by its
tags) when it has any, else the latest of all; never on a fuller page, never in an empty space's quiet line, never with Purse off."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.requests import Request

from src import clock, db, plugins
from src.plugins.purse import finance
from src.routers import label_pages


@pytest.fixture()
def conn(tmp_path):
    clock.set_override(datetime(2026, 10, 15, 12, tzinfo=timezone.utc))
    with db.connect(tmp_path / "cache.sqlite") as c:
        yield c
    clock.set_override(None)


@pytest.fixture()
def purse(monkeypatch):
    state = {"on": True}
    real = plugins.is_on
    monkeypatch.setattr(plugins, "is_on", lambda key: state["on"] if key == "purse" else real(key))
    return state


def _page(conn, name="Uni"):
    path = Path(conn.execute("PRAGMA database_list").fetchone()[2])
    req = Request({"type": "http", "method": "GET", "path": f"/groups/{name}", "query_string": b"", "scheme": "http",
                   "server": ("testserver", 80), "root_path": "", "headers": []})
    req.scope["app"] = SimpleNamespace(state=SimpleNamespace(settings=SimpleNamespace(db_path=path)))
    return label_pages.group_page(name, req, conn=conn).body.decode()


def _space(conn):
    db.ensure_group(conn, "Uni")
    db.upsert_label_config(conn, {"name": "CS101", "created_at": "2026-10-01T00:00:00+00:00", "label_group": "Uni"})


def _txn(conn, description, day, tags=(), kind="expense", amount="4.50"):
    acc = finance.list_accounts(conn)
    if not acc:
        clean, _ = finance.validate_account(conn, dict(name="Cash", type="cash", currency="RON", opening_balance="100", opening_date="2026-01-01"))
        finance.save_account(conn, clean)
        acc = finance.list_accounts(conn)
    clean, error = finance.validate_transaction(conn, dict(date=day, type=kind, amount=amount, account_uid=acc[0]["uid"],
                                                           description=description, tags=list(tags)))
    assert error is None, error
    finance.save_transaction(conn, clean)


def _task(conn, uid, title, due="2026-10-15"):
    db.upsert_task(conn, {"uid": uid, "title": title, "description": "", "status": "active", "tags": ["CS101"], "due_at": due,
                          "created_at": "2026-10-01T00:00:00+00:00"})


def test_a_thin_space_shows_its_own_transactions_first(conn, purse):
    _space(conn)
    _txn(conn, "Groceries", "2026-10-14")
    _txn(conn, "Course book", "2026-10-10", tags=["CS101"])
    conn.commit()
    body = _page(conn)
    assert 'data-section="money"' in body and "Course book" in body and "Groceries" not in body
    assert "-4.50 RON" in body and "/finance/transactions/" in body


def test_an_empty_space_keeps_its_quiet_line_unless_the_transactions_are_its_own(conn, purse):
    _space(conn)
    _txn(conn, "Groceries", "2026-10-14")
    conn.commit()
    body = _page(conn)
    assert 'data-section="money"' not in body and "Nothing in Uni yet." in body


def test_purse_off_leaves_no_transactions(conn, purse):
    _space(conn)
    _txn(conn, "Course book", "2026-10-10", tags=["CS101"])
    conn.commit()
    assert 'data-section="money"' in _page(conn)
    purse["on"] = False
    assert 'data-section="money"' not in _page(conn)


def test_a_thin_space_with_none_of_its_own_shows_the_latest_of_all_and_a_full_one_none(conn, purse):
    _space(conn)
    _task(conn, "t0", "Essay")
    _txn(conn, "Groceries", "2026-10-14")
    _txn(conn, "Salary", "2026-10-01", kind="income", amount="2000")
    conn.commit()
    body = _page(conn)
    assert "Essay" in body and 'data-section="money"' in body and "Groceries" in body and "+2,000.00 RON" in body
    assert body.index("Essay") < body.index("Groceries")  # the transactions come last
    for i in range(1, 8):
        _task(conn, f"t{i}", f"Task {i}")
    conn.commit()
    assert 'data-section="money"' not in _page(conn)
