"""Documents's own database: `plugins/documents/documents.sqlite` beside Curo's, with its own migration series from 1 (plugin_db).

It holds the jobs of Documents' PDF engine (Texign). Every connection Curo opens attaches it as the schema `documents`, so the SQL in
texign/ finds these tables without naming a schema, and may still join them with Curo's own. Curo's database gave them up at the first
start of this version (plugin_db.move_waiting); a schema change from now on is a new migration here, never one of Curo's or a module's.
"""

from __future__ import annotations

import sqlite3

from ... import plugin_db

TABLES = ("texign_jobs",)

# The tables as they were when they left Curo's database.
TABLES_SQL = """
CREATE TABLE IF NOT EXISTS texign_jobs (id TEXT PRIMARY KEY, spec TEXT NOT NULL, state TEXT NOT NULL, error TEXT NOT NULL DEFAULT '', file TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'app', created_at TEXT NOT NULL, finished_at TEXT NOT NULL DEFAULT '', checks TEXT NOT NULL DEFAULT '', stage TEXT NOT NULL DEFAULT '');
"""


def _tables(conn: sqlite3.Connection) -> None:
    conn.executescript(TABLES_SQL)


DB = plugin_db.register(plugin_db.PluginDB("documents", "Documents", TABLES, (
    (1, "Documents's tables, as they were when they left Curo's database", _tables),
)))
