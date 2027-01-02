"""A list of values as one SQL parameter, so a query stays one query however long the list is (Curo 7, QA-2).

`WHERE uid IN ({", ".join("?" * n)})` needs a statement per 500 values (SQLite's parameter limit), so a page's query count grew with the
library: 5,000 tasks were ten queries where 120 were one. `WHERE uid {ONE_OF}` with `one_of(uids)` sends the list as a JSON array that
SQLite reads with json_each: always one query.
"""

from __future__ import annotations

import json
from typing import Iterable

ONE_OF = "IN (SELECT value FROM json_each(?))"


def one_of(values: Iterable[str | int]) -> str:
    """The parameter that goes with ONE_OF."""
    return json.dumps(list(values), ensure_ascii=False)
