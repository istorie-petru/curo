"""The first-run guide: a window over Home, opened once after the first sign-in on an empty install and later from /welcome.

Feature document: curodav-notes/documentation/features/first-run.md
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from .. import db, demo_data, plugins
from ..deps import get_db, templates

router = APIRouter(prefix="/welcome", tags=["welcome"])
SEEN = "welcome_seen"
OVER_HOME = "/?open=/welcome"  # Home with the guide's window open over it (the kit opens ?open= on load)


def first_visit(conn) -> bool:
    """True once: the first time Home is opened on an empty install. Marks the guide as seen."""
    return demo_data.first_visit(conn, SEEN)


@router.get("")
def guide(request: Request, conn=Depends(get_db)):
    if request.headers.get("sec-fetch-mode") == "navigate":  # typed or followed: Home, with the guide open over it
        return RedirectResponse(OVER_HOME, status_code=303)
    db.set_app_meta(conn, SEEN, "1")
    return templates.TemplateResponse("welcome.html", {
        "request": request, "demo": demo_data.loaded(conn), "plugin_groups": plugins.rows()})


@router.post("/demo")
def load_demo(conn=Depends(get_db)):
    demo_data.load(conn)
    return RedirectResponse("/welcome?note=The demo set is loaded", status_code=303)


@router.post("/demo/remove")
def remove_demo(conn=Depends(get_db)):
    demo_data.remove(conn)
    return RedirectResponse("/welcome?note=The demo set is gone", status_code=303)
