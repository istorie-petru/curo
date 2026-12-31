"""Curotrack in the browser: its one page and the reader inside it. What the page reads, changes and shows is /api/v1/media
(api_plack.py, api_video.py), with a token and a media cookie of its own (web_tokens.py).

Its host name, set under Settings > Web apps or starting with "plack.", opens it at its root, as Sound's does.
canon: 7. Library, reader and Curotrack
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from . import plack_web
from ...deps import get_db, templates

router = APIRouter(prefix="/plack", tags=["plack"])

# Curotrack and the players built on it (2026-12-25): each a page of its own with the same look (static/plack/plack.js).
# The key is what the page holds; the address is the plugin's own; then the name shown and the plugin that shows it.
PARTS = {
    "track": ("/curotrack", "Tracker", "curotrack"),
    "read": ("/curoread", "Library", "curoread"),
    "finn": ("/curofinn", "Movies", "curofinn"),
}
# Curotrack's parts before Curo; games are only tracked, in Curotrack itself (Curogame went, István 2026-12-27, D35).
OLD_PARTS = {"books": "read", "asiart": "read", "video": "finn", "games": "track"}
pages = APIRouter(tags=["plack"])


def _part(request: Request, part: str):
    from ... import plugins

    on = [k for k, (_, _, plugin) in PARTS.items() if plugins.is_on(plugin)]
    return templates.TemplateResponse("plack.html", {"request": request, "add_accept": plack_web.add_accept(part), "part": part,
                                                     "part_name": PARTS[part][1], "parts_on": ",".join(on),
                                                     "feeds_on": plugins.is_on("curocast")})  # a webcomic followed in Feeds is read there


@pages.get("/curotrack")
def track_page(request: Request):
    return _part(request, "track")


@pages.get("/curoread")
def read_page(request: Request):
    return _part(request, "read")


@pages.get("/curofinn")
def finn_page(request: Request):
    return _part(request, "finn")


@pages.get("/curogame")
def game_page(request: Request):
    """Curogame's address, from before it went (D35): its games are in Curotrack."""
    query = request.url.query
    return RedirectResponse("/curotrack" + (f"?{query}" if query else ""), status_code=301)


@router.get("")
def page(request: Request):
    """/plack alone opens Curotrack; an entry asked for (?open=<uid>) goes along and the page sends it to its own part."""
    query = request.url.query
    return RedirectResponse("/curotrack" + (f"?{query}" if query else ""), status_code=307)


@router.get("/read/{uid}")
def read(request: Request, uid: str, conn=Depends(get_db)):
    """The reader full screen (István 2026-12-13): the same reading engine, highlights and progress."""
    from .media_router import reader_response
    return reader_response(request, conn, uid, plack=True)


@router.get("/{part}")
def part_page(request: Request, part: str):
    """Curotrack's old part addresses open the Curo page that holds the same things."""
    if part not in OLD_PARTS:
        raise HTTPException(status_code=404)
    query = request.url.query
    return RedirectResponse(PARTS[OLD_PARTS[part]][0] + (f"?{query}" if query else ""), status_code=301)
