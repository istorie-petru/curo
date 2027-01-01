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

# Library and Movies (Curoread, Curofinn) had pages of their own until Curo 7; Tracker's page holds them now (MG-9), and their
# addresses lead here (plugins.ADDRESSES). Each that is on is named to the page (data-parts), whose entries then read or play.
PLAYERS = {"read": "curoread", "finn": "curofinn"}
# Curotrack's parts before Curo; games are only tracked, in Curotrack itself (Curogame went, István 2026-12-27, D35).
OLD_PARTS = ("books", "asiart", "video", "games")
pages = APIRouter(tags=["plack"])


@pages.get("/curotrack")
def track_page(request: Request):
    from ... import plugins

    on = [k for k, plugin in PLAYERS.items() if plugins.is_on(plugin)]
    return templates.TemplateResponse("plack.html", {"request": request, "add_accept": plack_web.add_accept("track"), "part_name": "Tracker",
                                                     "parts_on": ",".join(on),
                                                     "feeds_on": plugins.is_on("curocast"),  # a webcomic followed in Feeds is read there
                                                     "sources_on": plugins.page_visible("/notebook/sources")})  # an entry cited in Scholar links to its source (TR-4)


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
    return RedirectResponse("/curotrack" + (f"?{query}" if query else ""), status_code=301)
