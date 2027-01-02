"""L2.2: "does this table exist" asks pragma_table_list, which sees every attached file, never sqlite_master, which sees one."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
ASKS = re.compile(r"SELECT (1|COUNT\(\*\)) FROM [\w{}.]*sqlite_(master|schema)", re.I)


def test_no_code_asks_sqlite_master_whether_a_table_exists():
    found = [f"{p.relative_to(SRC)}:{n}" for p in sorted(SRC.rglob("*.py"))
             for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if ASKS.search(line)]
    assert not found, f"ask pragma_table_list (schema = 'main' for Curo's own file) instead: {found}"


def test_pragma_table_list_sees_a_table_in_an_attached_file(tmp_path):
    conn = sqlite3.connect(tmp_path / "curo.sqlite")
    conn.execute("ATTACH DATABASE ? AS track", (str(tmp_path / "track.sqlite"),))
    conn.execute("CREATE TABLE track.entries (uid TEXT)")
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'entries'").fetchone()
    assert conn.execute("SELECT schema FROM pragma_table_list WHERE type = 'table' AND name = 'entries'").fetchone() == ("track",)
    assert not conn.execute("SELECT 1 FROM pragma_table_list WHERE schema = 'main' AND type = 'table' AND name NOT LIKE 'sqlite_%'").fetchone()
