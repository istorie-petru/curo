"""Settings, Appearance: Home's views (which spaces Home switches to), the sidebar's app links (sidebar_apps.py), how the explorer's volumes are named and whether it shows the
folders other apps show (volumes.py)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Header, Request
from fastapi.responses import JSONResponse

from .. import db, sidebar_apps, volumes
from ..deps import HOME_VIEW_SPACES, get_db, respond

router = APIRouter(prefix="/settings/appearance", tags=["settings"])


@router.post("/sidebar")
async def save_sidebar(request: Request, conn=Depends(get_db)):
    """The whole list at once, as the settings card shows it: [{"key", "shown"}, ...] in order."""
    payload = await request.json()
    try:
        rows = sidebar_apps.save(conn, payload.get("apps") if isinstance(payload, dict) else payload)
    except (ValueError, TypeError, AttributeError):
        return JSONResponse({"error": "The sidebar could not be saved"}, status_code=400)
    return JSONResponse({"ok": True, "apps": rows})


@router.post("/sidebar/reset")
def reset_sidebar(x_requested_with: str | None = Header(default=None), conn=Depends(get_db)):
    sidebar_apps.reset(conn)
    return respond(x_requested_with, "/settings/appearance#sidebar")


@router.post("/volumes")
def set_volume_names(names: str = Form(volumes.DEFAULT), x_requested_with: str | None = Header(default=None), conn=Depends(get_db)):
    try:
        volumes.set_style(conn, names)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return respond(x_requested_with, "/settings/appearance")



@router.post("/home-view")
def set_home_view(slot: int = Form(...), space: str = Form(""), x_requested_with: str | None = Header(default=None), conn=Depends(get_db)):
    """One of Home's space views (slot 1-3, István 2026-12-26: Home has at most four views): `space` there, or none. A space picked
    for another slot moves to this one."""
    if not 1 <= slot <= HOME_VIEW_SPACES:
        return JSONResponse({"error": "Home has three space views"}, status_code=400)
    known = {g["name"] for g in db.list_groups(conn)}
    space = space if space in known else ""
    picked = [g["name"] for g in db.home_view_spaces(conn, HOME_VIEW_SPACES)]
    picked += [""] * (HOME_VIEW_SPACES - len(picked))
    picked = ["" if n == space else n for n in picked]
    picked[slot - 1] = space
    db.set_home_view_spaces(conn, [n for n in picked if n])
    return respond(x_requested_with, "/settings/appearance#home")
