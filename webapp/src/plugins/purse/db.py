"""Purse's own database: `plugins/purse/purse.sqlite` beside Curo's, with its own migration series from 1 (plugin_db).

It holds Purse's accounts, transactions, scheduled transactions and monthly limits. Every connection Curo opens attaches it as the
schema `purse`, so the SQL in finance.py, the Purse pages and the API finds these tables without naming a schema, and may still join
them with Curo's own. Curo's database gave them up at the first start of this version (plugin_db.move_waiting); a schema change from
now on is a new migration here, never one of Curo's or a module's.
"""

from __future__ import annotations

import sqlite3

from ... import plugin_db

TABLES = ("finance_accounts", "finance_transactions", "finance_scheduled", "finance_limits")

# The tables as they were when they left Curo's database.
TABLES_SQL = """
CREATE TABLE IF NOT EXISTS finance_accounts (
    uid TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    abbreviation TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL DEFAULT 'bank',
    currency TEXT NOT NULL DEFAULT 'USD',
    opening_balance INTEGER NOT NULL DEFAULT 0,
    opening_date TEXT NOT NULL,
    created_at TEXT
, color TEXT NOT NULL DEFAULT '', closed_at TEXT, goal INTEGER, credit_limit INTEGER);
CREATE TABLE IF NOT EXISTS finance_transactions (
    uid TEXT PRIMARY KEY,
    date TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    account_uid TEXT NOT NULL,
    to_account_uid TEXT,
    type TEXT NOT NULL,
    amount INTEGER NOT NULL,
    created_at TEXT
, to_amount INTEGER);
CREATE TABLE IF NOT EXISTS finance_scheduled (
    uid TEXT PRIMARY KEY,
    date TEXT,
    description TEXT NOT NULL DEFAULT '',
    account_uid TEXT NOT NULL,
    to_account_uid TEXT,
    type TEXT NOT NULL,
    amount INTEGER NOT NULL,
    recurrence TEXT,
    task_uid TEXT,
    label TEXT NOT NULL DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS finance_limits (tag TEXT NOT NULL, currency TEXT NOT NULL, amount INTEGER NOT NULL, created_at TEXT, PRIMARY KEY (tag, currency));
CREATE INDEX IF NOT EXISTS idx_finance_transactions_date ON finance_transactions(date);
CREATE INDEX IF NOT EXISTS idx_finance_transactions_account ON finance_transactions(account_uid);
CREATE INDEX IF NOT EXISTS idx_finance_scheduled_task ON finance_scheduled(task_uid);
"""


def _tables(conn: sqlite3.Connection) -> None:
    conn.executescript(TABLES_SQL)


DB = plugin_db.register(plugin_db.PluginDB("purse", "Money", TABLES, (
    (1, "Purse's tables, as they were when they left Curo's database", _tables),
)))
