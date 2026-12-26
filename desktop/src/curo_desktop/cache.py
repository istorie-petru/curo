"""The local copy: every task, event, contact and habit last seen on the server, plus the outbox of edits made here that the
server hasn't taken yet. One SQLite file in the data folder. The server is the source of truth; the cache lets everything work
and show while it is away, and the outbox sends the edits, in order, once it is back."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from . import paths

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (kind TEXT NOT NULL, uid TEXT NOT NULL, data TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT '',
                                  PRIMARY KEY (kind, uid));
CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, op TEXT NOT NULL, uid TEXT NOT NULL,
                                   body TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, tries INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bridge (kind TEXT NOT NULL, uid TEXT NOT NULL, digest TEXT NOT NULL, PRIMARY KEY (kind, uid));
"""
LOCAL_PREFIX = "local-"  # uid of an item made here and not yet on the server


BASE = "_base"  # kept beside a change in the outbox, never sent


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Cache:
    def __init__(self, path: Path | None = None):
        self.path = path or paths.data_dir() / "cache.sqlite"
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)

    # items -----------------------------------------------------------------------------------------------------------
    def items(self, kind: str) -> list[dict[str, Any]]:
        with self._lock:
            return [json.loads(r["data"]) for r in self.conn.execute("SELECT data FROM items WHERE kind = ? ORDER BY uid", (kind,))]

    def get(self, kind: str, uid: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute("SELECT data FROM items WHERE kind = ? AND uid = ?", (kind, uid)).fetchone()
        return json.loads(row["data"]) if row else None

    def put(self, kind: str, item: dict[str, Any]) -> None:
        with self._lock, self.conn:
            self.conn.execute("INSERT OR REPLACE INTO items (kind, uid, data, updated_at) VALUES (?, ?, ?, ?)",
                              (kind, item["uid"], json.dumps(item, ensure_ascii=False), item.get("updated_at") or ""))

    def drop(self, kind: str, uid: str) -> None:
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM items WHERE kind = ? AND uid = ?", (kind, uid))

    def replace_all(self, kind: str, fresh: list[dict[str, Any]]) -> dict[str, int]:
        """Takes the server's full list for a kind. Items with an edit still waiting keep the local version (the edit is sent
        on top of the server's later), and items made here stay until the server has them."""
        pending = self.pending_uids(kind)
        seen = {i["uid"] for i in fresh}
        added = changed = removed = 0
        with self._lock, self.conn:
            old = {r["uid"]: r["data"] for r in self.conn.execute("SELECT uid, data FROM items WHERE kind = ?", (kind,))}
            for item in fresh:
                if item["uid"] in pending:
                    continue
                data = json.dumps(item, ensure_ascii=False)
                if old.get(item["uid"]) != data:
                    added += item["uid"] not in old
                    changed += item["uid"] in old
                    self.conn.execute("INSERT OR REPLACE INTO items (kind, uid, data, updated_at) VALUES (?, ?, ?, ?)",
                                      (kind, item["uid"], data, item.get("updated_at") or ""))
            for uid in old:
                if uid not in seen and uid not in pending and not uid.startswith(LOCAL_PREFIX):
                    self.conn.execute("DELETE FROM items WHERE kind = ? AND uid = ?", (kind, uid))
                    removed += 1
        return {"added": added, "changed": changed, "removed": removed}

    # outbox ----------------------------------------------------------------------------------------------------------
    def queue(self, kind: str, op: str, uid: str, body: dict[str, Any] | None = None) -> None:
        with self._lock, self.conn:
            self.conn.execute("INSERT INTO outbox (kind, op, uid, body, created_at) VALUES (?, ?, ?, ?, ?)",
                              (kind, op, uid, json.dumps(body or {}, ensure_ascii=False), now()))

    def outbox(self) -> list[dict[str, Any]]:
        with self._lock:
            out = []
            for r in self.conn.execute("SELECT * FROM outbox ORDER BY id"):
                body = json.loads(r["body"])
                out.append(dict(r, body=body, base=body.pop(BASE, None) or {}))
            return out

    def done(self, entry_id: int) -> None:
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM outbox WHERE id = ?", (entry_id,))

    def failed(self, entry_id: int, error: str) -> None:
        with self._lock, self.conn:
            self.conn.execute("UPDATE outbox SET tries = tries + 1, error = ? WHERE id = ?", (error, entry_id))

    def pending_uids(self, kind: str) -> set[str]:
        with self._lock:
            return {r["uid"] for r in self.conn.execute("SELECT uid FROM outbox WHERE kind = ?", (kind,))}

    def rename(self, kind: str, old_uid: str, item: dict[str, Any]) -> None:
        """An item made here got its server uid: later edits and the bridge follow it."""
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM items WHERE kind = ? AND uid = ?", (kind, old_uid))
            self.conn.execute("UPDATE outbox SET uid = ? WHERE kind = ? AND uid = ?", (item["uid"], kind, old_uid))
            self.conn.execute("UPDATE bridge SET uid = ? WHERE kind = ? AND uid = ?", (item["uid"], kind, old_uid))
            self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (f"renamed:{old_uid}", item["uid"]))
        self.put(kind, item)

    # local edits -----------------------------------------------------------------------------------------------------
    def create(self, kind: str, fields: dict[str, Any]) -> dict[str, Any]:
        item = {"uid": LOCAL_PREFIX + uuid.uuid4().hex[:12], "updated_at": "", **fields}
        self.put(kind, item)
        self.queue(kind, "create", item["uid"], fields)
        return item

    def change(self, kind: str, uid: str, fields: dict[str, Any]) -> dict[str, Any] | None:
        item = self.get(kind, uid)
        if item is None:
            return None
        base = {"updated_at": item.get("updated_at") or "", "fields": {k: item.get(k) for k in fields}}
        item.update(fields)
        self.put(kind, item)
        self.queue(kind, "change", uid, {**fields, BASE: base})  # what it was made from: a stale edit merges field by field
        return item

    def tick_habit(self, uid: str, done: bool, day: str = "") -> dict[str, Any] | None:
        """Marks a habit done (or not) for a day, today by default; sent as one day's value."""
        from datetime import date

        habit = self.get("habits", uid)
        if habit is None:
            return None
        day = day or date.today().isoformat()
        if day == habit.get("today"):
            habit.update(done_today=done, today_value=habit.get("target", 1) if done else 0)
            self.put("habits", habit)
        self.queue("habits", "day", uid, {"day": day, "value": habit.get("target", 1) if done else 0})
        return habit

    def habit_value(self, uid: str, value: float, day: str = "") -> dict[str, Any] | None:
        """Logs an amount for a habit counted in units (glasses, pages, minutes); today by default."""
        from datetime import date

        habit = self.get("habits", uid)
        if habit is None:
            return None
        day = day or date.today().isoformat()
        value = max(0, value)
        if day == habit.get("today"):
            target = habit.get("target", 1) or 1
            habit.update(today_value=value, done_today=value >= target, partial_today=0 < value < target)
            self.put("habits", habit)
        self.queue("habits", "day", uid, {"day": day, "value": value})
        return habit

    def pause_habit(self, uid: str, end: str | None) -> dict[str, Any] | None:
        """Pauses a habit until `end` (a date), or resumes it with None. Nothing is due while it is paused."""
        habit = self.get("habits", uid)
        if habit is None:
            return None
        habit.update(paused_until=end, paused_today=bool(end))
        self.put("habits", habit)
        self.queue("habits", "pause" if end else "resume", uid, {"end": end} if end else {})
        return habit

    def delete(self, kind: str, uid: str) -> None:
        self.drop(kind, uid)
        self.queue(kind, "delete", uid)

    # meta + bridge ---------------------------------------------------------------------------------------------------
    def meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self._lock, self.conn:
            self.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))

    def bridge_digests(self, kind: str) -> dict[str, str]:
        with self._lock:
            return {r["uid"]: r["digest"] for r in self.conn.execute("SELECT uid, digest FROM bridge WHERE kind = ?", (kind,))}

    def set_bridge(self, kind: str, uid: str, digest: str | None) -> None:
        with self._lock, self.conn:
            if digest is None:
                self.conn.execute("DELETE FROM bridge WHERE kind = ? AND uid = ?", (kind, uid))
            else:
                self.conn.execute("INSERT OR REPLACE INTO bridge (kind, uid, digest) VALUES (?, ?, ?)", (kind, uid, digest))

    def close(self) -> None:
        self.conn.close()


def iter_pages(fetch, **query) -> Iterator[dict[str, Any]]:
    """Every item of a paged /api/v1 list ({"items": [...], "next": cursor})."""
    cursor = None
    while True:
        page = fetch(cursor=cursor, **query) if cursor else fetch(**query)
        yield from page.get("items", [])
        cursor = page.get("next")
        if not cursor:
            return
