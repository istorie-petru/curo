"""The app's one source of "now" and "today".

Code that needs the current date or time calls these instead of
`date.today()` / `datetime.now()`, so tests can set the date with
`set_override` instead of depending on the real clock. Existing call sites
move over as the feature areas are reworked (see the testing and backend
conventions); new code uses this module from the start.
"""

from datetime import date, datetime, timedelta, timezone

_override: datetime | None = None


def set_override(moment: datetime | None) -> None:
    """Pin the clock to `moment` (tests only); None restores the real clock."""
    global _override
    _override = moment


def now() -> datetime:
    return _override if _override is not None else datetime.now(timezone.utc)


def today() -> date:
    """Today on the user's calendar: the date in the process's configured time zone, not the UTC date."""
    return now().astimezone().date()


def local_now() -> datetime:
    """A naive datetime in the process's configured time zone."""
    return now().astimezone().replace(tzinfo=None)


def local_hour() -> int:
    if _override is not None:
        return _override.hour
    return now().astimezone().hour


def period(name: str, today: date) -> tuple[date, date]:
    """The first and last day of "week" (Monday to Sunday), "month", "year" or "all" around `today`."""
    if name == "week":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if name == "month":
        start = today.replace(day=1)
        nxt = (start + timedelta(days=32)).replace(day=1)
        return start, nxt - timedelta(days=1)
    if name == "year":
        return today.replace(month=1, day=1), today.replace(month=12, day=31)
    return date(1970, 1, 1), today
