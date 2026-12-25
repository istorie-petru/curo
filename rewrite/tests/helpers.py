"""Small plugins built in code for the tests."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter

from curo.contract import Context, Plugin
from curo.migrations import Migration


def notes_table(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT NOT NULL)")


def items_router(ctx: Context) -> APIRouter:
    router = APIRouter(prefix=f"/api/v1/{ctx.key}")

    @router.get("/items")
    def items() -> list[str]:
        with ctx.connect() as conn:
            return [r["title"] for r in conn.execute("SELECT title FROM items ORDER BY id")]

    @router.post("/items")
    def add(title: str) -> dict:
        with ctx.connect() as conn:
            conn.execute("INSERT INTO items (title) VALUES (?)", (title,))
        return {"ok": True}

    return router


def plugin(key: str, needs: tuple[str, ...] = (), default_on: bool = False, **kw) -> Plugin:
    return Plugin(key=key, name=key.capitalize(), needs=needs, default_on=default_on,
                  migrations=(Migration(1, "items", notes_table),), routers=(items_router,), **kw)
