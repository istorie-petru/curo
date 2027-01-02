"""Q2 Never lose data (QA-3): a folder that is briefly empty keeps its index.

A disk not mounted yet, or a sync moving files, can make a media folder look empty for a moment. A scan that then drops every
row would lose what the index knows (added dates, filled-in details, links to Tracker), and the files would come back as new.
So when more than half of a folder's files vanish at once, the rows stay and the bell says so; the next scan that finds the
files again goes on as usual. A folder that really lost its files is cleaned once the user removes the rows by hand or most
of the folder is back."""
from __future__ import annotations

import sqlite3

from . import clock, notifications

SMALLEST = 10  # a folder with fewer files is too small to tell a moment's gap from a real clear-out


def held(conn: sqlite3.Connection, part: str, gone: int, known: int, url: str) -> bool:
    """True when `gone` of the `known` files vanished at once and their rows must stay; the bell says so once a day."""
    if known < SMALLEST or gone * 2 <= known:
        return False
    notifications.problem(conn, f"{part}: most files are missing, so nothing was removed",
                          f"{gone} of {known} files were not found in the folder. If a disk is not mounted or a sync is moving files, "
                          "they come back by themselves at the next scan.", url, key=f"vanish:{part}:{clock.now().date().isoformat()}")
    return True
