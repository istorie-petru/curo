"""A list as one SQL parameter (QA-2): a lookup by many uids stays one query, past SQLite's parameter limit too."""

from __future__ import annotations

import sqlite3

from src.sql_lists import ONE_OF, one_of


def test_a_long_list_is_one_statement_and_finds_every_row():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE t (uid TEXT PRIMARY KEY, n INTEGER)")
    conn.executemany("INSERT INTO t VALUES (?, ?)", [(f"u{n}", n) for n in range(3000)])
    statements = []
    conn.set_trace_callback(statements.append)
    wanted = [f"u{n}" for n in range(0, 3000, 2)] + ["missing", "ţară"]
    found = {r[0] for r in conn.execute(f"SELECT uid FROM t WHERE uid {ONE_OF}", (one_of(wanted),))}
    assert found == {f"u{n}" for n in range(0, 3000, 2)}
    assert len(statements) == 1
    assert list(conn.execute(f"SELECT n FROM t WHERE n {ONE_OF}", (one_of([5, 7]),))) == [(5,), (7,)]
