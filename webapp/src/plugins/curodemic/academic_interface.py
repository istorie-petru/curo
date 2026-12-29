"""What the rest of Curo may ask Academic (Curodemic) about its periods, classes and readings, so that no other part reads
Academic's tables by SQL (MG-3, table_owners). Moves with Curodemic into its plugin folder in MG-1.
"""

from __future__ import annotations

import sqlite3


def _there(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM pragma_table_list(?)", (table,)).fetchone() is not None


def class_series_and_exam_events(conn: sqlite3.Connection) -> tuple[set[str], set[str]]:
    """The event series of every class on a timetable, and the events of every exam: their dates follow the course sheet."""
    if not _there(conn, "university_slots"):
        return set(), set()
    return ({r[0] for r in conn.execute("SELECT series_uid FROM university_slots")},
            {r[0] for r in conn.execute("SELECT event_uid FROM university_milestones WHERE event_uid IS NOT NULL AND event_uid != ''")})


def slot_of_series(conn: sqlite3.Connection, series_uid: str) -> sqlite3.Row | None:
    """The timetable slot (semester_uid, discipline_tag, kind) whose classes make up this event series."""
    return conn.execute("SELECT semester_uid, discipline_tag, kind FROM university_slots WHERE series_uid = ?", (series_uid,)).fetchone()


def readings_of_entry(conn: sqlite3.Connection, citation_uid: str) -> int:
    """How many course readings name this Curotrack entry."""
    return conn.execute("SELECT count(*) FROM university_readings WHERE citation_id = ?", (citation_uid,)).fetchone()[0]


def entry_merged(conn: sqlite3.Connection, keep: str, gone: str) -> None:
    """Two Curotrack entries became one: the readings of the one that goes name the one kept. Not committed here."""
    try:
        conn.execute("UPDATE university_readings SET citation_id = ? WHERE citation_id = ?", (keep, gone))
    except sqlite3.OperationalError:  # a database without Academic's tables yet
        pass


def is_period_shelf(conn: sqlite3.Connection, label: str) -> bool:
    """True when a period files its disciplines under this tag (its shelf), whatever the letter case."""
    return conn.execute("SELECT 1 FROM university_semesters WHERE shelf_name = ? COLLATE NOCASE", (label,)).fetchone() is not None


def shelf_renamed(conn: sqlite3.Connection, old: str, new: str) -> None:
    """A tag a period files its disciplines under was renamed: the period follows it."""
    if _there(conn, "university_semesters"):
        conn.execute("UPDATE university_semesters SET shelf_name = ? WHERE shelf_name = ? COLLATE NOCASE", (new, old))
