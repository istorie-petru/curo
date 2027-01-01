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
    assert f'href="/finance/accounts/{cash}/balance?from=/finance/accounts/{cash}" data-modal' in body
    assert f"/finance/transactions?account={cash}&amp;month=2026-10" in body


def test_the_transaction_window_shows_money_as_written_and_a_menu(conn):
    cash, food, _ = _tagged(conn)
    ctx = router.transaction_form_context(_request(), conn, finance.get_transaction(conn, food), "/x")
    assert ctx["amount_shown"] == "10.00 RON"
    assert ctx["tag_looks"] == [{"name": "Food", "color": "orange", "icon": "utensils"}]
    hrefs = [m["href"] for m in ctx["menu"]]
    assert any(h.startswith(f"/finance/accounts/{cash}?") for h in hrefs) and "/finance/transactions?month=2026-10" in hrefs
    assert "/finance/transactions?tag=Food&month=2026-10" in hrefs
    assert router.transaction_form_context(_request(), conn, None, "/x")["menu"] == []


def test_windows_walk_back_to_the_window_they_came_from(conn):
    cash, food, _ = _tagged(conn)
    ctx = router.transaction_form_context(_request(), conn, finance.get_transaction(conn, food), "/x")
    assert f"/finance/accounts/{cash}?from=%2Ffinance%2Ftransactions%2F{food}%2Fedit" in [m["href"] for m in ctx["menu"]]
    body = router.account_view(cash, _request(), conn=conn).body.decode()
    assert f"/finance/transactions/{food}/edit?from=/finance/accounts/{cash}" in body
    back = _request()
    back.scope["query_string"] = f"from=/finance/accounts/{cash}".encode()
    assert router._back(back) == f"/finance/accounts/{cash}"
    for outside in (b"from=https://evil.example/", b"from=/finance//evil.example/x", b"from=/tasks/1"):
        req = _request()
        req.scope["query_string"] = outside
        assert router._back(req) == ""


def test_set_balance_starts_at_todays_balance(conn):
    cash, _, _ = _tagged(conn)
    body = router.set_balance_modal(cash, _request(), conn=conn).body.decode()
    assert 'value="70.00"' in body  # 100.00 opening, less two 10.00 expenses and a 10.00 transfer


def test_a_level_line_sits_in_the_middle_and_a_still_account_has_no_chart(conn):
    from src.plugins.purse import stats as finance_stats
    assert finance_stats.spark([5, 5, 5], width=10, height=20) == "2.0,10.0 5.0,10.0 8.0,10.0"
    still = account(conn, name="Still", opening="5.00", on="2026-03-01")
    body = router.account_view(still, _request(), conn=conn).body.decode()
    assert "fin-chart-months" not in body


def test_the_chart_starts_at_the_month_the_account_opened(conn):
    young = account(conn, name="Young", opening="5.00", on="2026-08-10")
    txn(conn, young, day="2026-09-03")
    panel = __import__("src.plugins.purse.pages", fromlist=["x"]).account_panel(conn, young, __import__("datetime").date(2026, 10, 15))
    assert [m["month"] for m in panel["chart_months"]] == ["2026-08", "2026-09", "2026-10"]
