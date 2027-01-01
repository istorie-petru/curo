"""How far a date is on the Academic and Teaching pages is said in the reader's language (sweep 2026-12-31: a Romanian page said
"in 13 days", "in 4 weeks" and "overdue")."""

from __future__ import annotations

from datetime import date, timedelta

from src import i18n
from src.plugins.curodemic import study_page

TODAY = date(2026, 12, 31)


def _day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def test_near_dates_in_romanian():
    with i18n.using("ro"):
        assert study_page.when(_day(-1), TODAY) == "întârziat"
        assert study_page.when(_day(0), TODAY) == "azi"
        assert study_page.when(_day(1), TODAY) == "mâine"
        assert study_page.when(_day(2), TODAY) == "peste 2 zile"
        assert study_page.when(None, TODAY) == "Fără dată"


def test_far_dates_in_romanian():
    with i18n.using("ro"):
        assert study_page._away(_day(28), TODAY) == "peste 4 săptămâni"
        assert study_page._away(_day(120), TODAY) == "peste 4 luni"


def test_english_stays_as_it_was():
    with i18n.using("en"):
        assert study_page.when(_day(1), TODAY) == "tomorrow"
        assert study_page.when(_day(6), TODAY) == "in 6 days"
        assert study_page._away(_day(28), TODAY) == "in 4 weeks"
        assert study_page._away(_day(120), TODAY) == "in 4 months"
