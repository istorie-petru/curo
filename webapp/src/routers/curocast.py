"""Curocast in the browser, a page of its own like Curosound's and Curotrack's (István 2026-12-26): the feeds you follow, their
articles and your saved links (feeds.py keeps them).

Before Curo, Feeds lived first on a page of its own, then inside Pineart (2026-12-24). Pineart is its own app again, so the articles
come home to Curocast, which needs Curotrack (plugins.py): later Curotrack lists the shows and sources you follow, while the episodes
and articles stay here. The page (templates/curocast.html, static/curocast/) calls the JSON below with its session, like the rest
of the web app; phones keep /api/v1/feeds.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from .. import feeds
from ..deps import get_db, templates

router = APIRouter(tags=["curocast"])
_STATUS = {"invalid": 400, "not_found": 404, "conflict": 409, "unreachable": 502, "not_a_feed": 422}


def _run(run, *args, **kwargs):
    try:
        return run(*args, **kwargs)
    except feeds.FeedsError as exc:
        raise HTTPException(status_code=_STATUS.get(exc.code, 400), detail={"error": exc.code, "message": str(exc)}) from None


@router.get("/curocast")
def page(request: Request):
    return templates.TemplateResponse("curocast.html", {"request": request})


@router.get("/curocast/data/side")
def side(conn=Depends(get_db)) -> dict[str, Any]:
    """The sidebar's counts and the feeds followed, grouped by the page from their keyword."""
    return {**feeds.counts(conn), "feeds": feeds.list_sources(conn)}


@router.get("/curocast/data/items")
def items(state: str = "unread", source: str = "", keyword: str = "", q: str = "", before: str = "", conn=Depends(get_db)) -> dict[str, Any]:
    return _run(feeds.list_items, conn, source=source, keyword=keyword, state=state, q=q, before=before, limit=40)


@router.post("/curocast/data/items/{uid}")
def mark(uid: str, body: dict[str, Any] = Body(...), conn=Depends(get_db)) -> dict[str, Any]:
    return _run(feeds.mark_item, conn, uid, {k: v for k, v in body.items() if k in ("read", "starred")})


@router.post("/curocast/data/read-all")
def read_all(body: dict[str, Any] = Body(default={}), conn=Depends(get_db)) -> dict[str, int]:
    return _run(feeds.mark_all_read, conn, str(body.get("source") or ""))


@router.post("/curocast/data/add", status_code=201)
def add(body: dict[str, Any] = Body(...), conn=Depends(get_db)) -> dict[str, Any]:
    """The header's +: a feed is followed, any other page is kept as a link."""
    url = str(body.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail={"error": "invalid", "message": "Type or paste an address"})
    return _run(feeds.follow_or_save, conn, url)


@router.get("/curocast/data/feeds")
def sources(conn=Depends(get_db)) -> dict[str, Any]:
    return {"items": feeds.list_sources(conn)}


@router.post("/curocast/data/feeds", status_code=201)
def follow(body: dict[str, Any] = Body(...), conn=Depends(get_db)) -> dict[str, Any]:
    url = str(body.get("url") or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail={"error": "invalid", "message": "Type the address of a site or a feed"})
    return _run(feeds.add_source, conn, url, {})


@router.patch("/curocast/data/feeds/{uid}")
def change(uid: str, body: dict[str, Any] = Body(...), conn=Depends(get_db)) -> dict[str, Any]:
    return _run(feeds.change_source, conn, uid, {k: v for k, v in body.items() if k in ("title", "keyword", "importance", "keep_limit")})


@router.post("/curocast/data/feeds/{uid}/refresh")
def refresh(uid: str, conn=Depends(get_db)) -> dict[str, int]:
    return {"new": _run(feeds.refresh_source, conn, uid)}


@router.delete("/curocast/data/feeds/{uid}")
def unfollow(uid: str, conn=Depends(get_db)) -> dict[str, Any]:
    return _run(feeds.delete_source, conn, uid)


@router.get("/curocast/data/links")
def links(q: str = "", conn=Depends(get_db)) -> dict[str, Any]:
    return {"items": feeds.list_links(conn, q, sensitive=False)}


@router.post("/curocast/data/links", status_code=201)
def save_link(body: dict[str, Any] = Body(...), conn=Depends(get_db)) -> dict[str, Any]:
    return _run(feeds.save_link, conn, fields={k: body[k] for k in ("url", "title", "note") if k in body})


@router.delete("/curocast/data/links/{uid}")
def delete_link(uid: str, conn=Depends(get_db)) -> dict[str, Any]:
    return _run(feeds.delete_link, conn, uid)


@router.get("/curocast/data/settings")
def settings(conn=Depends(get_db)) -> dict[str, Any]:
    """Curocast's own settings: what a newly followed feed starts with, and the choices for it."""
    return {"new": feeds.new_defaults(conn), "importance": list(feeds.IMPORTANCE), "keep": list(feeds.KEEP_CHOICES)}


@router.post("/curocast/data/settings")
def save_settings(body: dict[str, Any] = Body(...), conn=Depends(get_db)) -> dict[str, Any]:
    return {"new": _run(feeds.set_new_defaults, conn, {k: v for k, v in body.items() if k in ("importance", "keep_limit")})}


@router.post("/curocast/data/opml")
async def import_opml(request: Request, conn=Depends(get_db)) -> dict[str, Any]:
    data = await request.body()
    if not data:
        raise HTTPException(status_code=400, detail={"error": "invalid", "message": "Choose an OPML file first"})
    return _run(feeds.import_opml, conn, data)


_OLD_TABS = {"all": "#/all", "starred": "#/saved", "links": "#/links"}


@router.get("/feeds")
def old_feeds_page(show: str = "unread"):
    """The old Feeds page's addresses (bookmarks, notifications, phones) open the same view in Curocast."""
    return RedirectResponse("/curocast" + _OLD_TABS.get(show, ""), status_code=301)


@router.get("/feeds/article/{uid}")
def old_article(uid: str):
    return RedirectResponse("/curocast#/all", status_code=301)
