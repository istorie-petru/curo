"""Money that can be clicked, not only read (István 2027-01-01): rows open wherever they are clicked, Insights' tags (No tag
too) open their rows through an exact Tag filter, the account window's balance and months open Set balance and that month, and a
transaction's window shows its amount as Money writes it, its tags in their colours, and a ⋯ with its account, month and tag."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src import clock, db, tags
from src.plugins.purse import finance
from src.plugins.purse import router

from tests.test_finance_rework import _request, account, txn


@pytest.fixture()
def conn(tmp_path):
    with db.connect(tmp_path / "cache.sqlite") as c:
        yield c


@pytest.fixture(autouse=True)
def fixed_today():
    clock.set_override(datetime(2026, 10, 15, 12, tzinfo=timezone.utc))
    yield
    clock.set_override(None)


def _tagged(conn):
    tags.add_tag(conn, "Food", color="orange", icon="utensils")
    cash = account(conn)
    food = txn(conn, cash, description="Bread", tags=["Food"])
    plain = txn(conn, cash, description="Something")
    move_to = account(conn, name="Pot", kind="savings")
    txn(conn, cash, kind="transfer", to_account_uid=move_to, description="Aside")
    return cash, food, plain


def test_the_tag_filter_is_exact_and_no_tag_keeps_untagged_income_and_expenses(conn):
    _, food, plain = _tagged(conn)
    assert [t["uid"] for t in finance.list_transactions(conn, {"tag": "food"})] == [food]
    assert [t["uid"] for t in finance.list_transactions(conn, {"tag": finance.NO_TAG})] == [plain]  # the transfer takes no tag


def test_the_transactions_page_filters_by_tag_and_offers_the_tags(conn):
    _tagged(conn)
    body = router.transactions(_request(), month="2026-10", tag="Food", conn=conn).body.decode()
    assert "Bread" in body and "Something" not in body
    items = router._tag_items(conn, "")
    assert [i["value"] for i in items] == ["", finance.NO_TAG, "Food"]


def test_rows_open_wherever_they_are_clicked(conn):
    cash, _, _ = _tagged(conn)
    assert router.transactions(_request(), month="2026-10", conn=conn).body.decode().count("data-row-open") == 3
    assert "data-row-open" in router.accounts_page(_request("/finance/accounts"), conn=conn).body.decode()
    insights = router.insights(_request("/finance/insights"), year="2026", conn=conn).body.decode()
    assert "tag=Food&amp;month=2026-10" in insights and "tag=-&amp;month=2026-10" in insights


def test_the_account_window_opens_set_balance_and_each_month(conn):
    cash, _, _ = _tagged(conn)
    body = router.account_view(cash, _request(), conn=conn).body.decode()
    assert f'href="/finance/accounts/{cash}/balance" data-modal' in body
    assert f"/finance/transactions?account={cash}&amp;month=2026-10" in body


def test_the_transaction_window_shows_money_as_written_and_a_menu(conn):
    cash, food, _ = _tagged(conn)
    ctx = router.transaction_form_context(_request(), conn, finance.get_transaction(conn, food), "/x")
    assert ctx["amount_shown"] == "10.00 RON"
    assert ctx["tag_looks"] == [{"name": "Food", "color": "orange", "icon": "utensils"}]
    hrefs = [m["href"] for m in ctx["menu"]]
    assert f"/finance/accounts/{cash}" in hrefs and "/finance/transactions?month=2026-10" in hrefs
    assert "/finance/transactions?tag=Food&month=2026-10" in hrefs
    assert router.transaction_form_context(_request(), conn, None, "/x")["menu"] == []
