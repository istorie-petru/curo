"""Tests for deps.py's `relative_date` Jinja filter (`_relative_date`) --
one way to write a date on every list (DL-1, audit 2, 2026-12-27): whole words, "Tomorrow" and "Yesterday", as Home's pills
write them; the short "Tmw"/"Yest" of 2026-09-24 are gone. Covers the filter directly rather
than through a rendered page, since it's a pure function of the stored
value and today's date."""

from __future__ import annotations

from datetime import date, timedelta

from src.deps import _relative_date


def test_today_is_unchanged():
    assert _relative_date(date.today().isoformat()) == "Today"


def test_tomorrow_is_shortened_to_tmw():
    tomorrow = date.today() + timedelta(days=1)
    assert _relative_date(tomorrow.isoformat()) == "Tomorrow"


def test_yesterday_is_shortened_to_yest():
    yesterday = date.today() - timedelta(days=1)
    assert _relative_date(yesterday.isoformat()) == "Yesterday"


def test_the_named_cases_are_whole_words():
    today = date.today()
    assert [_relative_date((today + timedelta(days=d)).isoformat()) for d in (0, 1, -1)] == ["Today", "Tomorrow", "Yesterday"]


def test_other_dates_fall_back_to_day_month_unchanged():
    far_future = date.today() + timedelta(days=10)
    result = _relative_date(far_future.isoformat())
    assert result not in ("Tomorrow", "Yesterday", "Today")
    same_year = far_future.year == date.today().year  # a date in another year also names its year
    assert result == f"{far_future.day} {far_future.strftime('%b')}" + ("" if same_year else f" {far_future.year}")


def test_full_iso_timestamp_and_unparseable_value_still_degrade_correctly():
    tomorrow = date.today() + timedelta(days=1)
    assert _relative_date(tomorrow.isoformat() + "T10:00:00") == "Tomorrow"
    assert _relative_date("not-a-date") == "not-a-date"
    assert _relative_date(None) is None


def test_a_windows_rows_use_whole_words():
    from src.deps import _day

    today = date.today()
    assert [_day((today + timedelta(days=n)).isoformat()) for n in (-1, 0, 1)] == ["Yesterday", "Today", "Tomorrow"]
    assert _day(None) is None and _day("not-a-date") == "not-a-date"
