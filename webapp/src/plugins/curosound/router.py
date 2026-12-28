"""Curosound in the browser: its one page. What the page reads and writes is /api/v1/media/music, with a token of its own
(web_tokens.py); the songs, covers and pictures its players and images load are there too, opened by its media cookie.
Its host name, set under Settings > Web apps or starting with "sound.", opens it at its root, as Curotrack's does.
canon: 8. Sound
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

from ... import web_apps, web_themes
from ...deps import templates

router = APIRouter(prefix="/sound", tags=["sound"])


async def host_home(request: Request, call_next):
    """Answers nothing under a deactivated app's path."""
    settings = getattr(request.app.state, "settings", None)
    if settings is None:  # an app built without settings serves every app
        return await call_next(request)
    db_path = settings.db_path
    key = web_apps.key_of(request.url.path.split("/")[1])
    if key and not web_apps.is_on(db_path, key):
        return PlainTextResponse("This web app is deactivated. Activate it under Settings > Web apps.", status_code=404)
    return await call_next(request)


@router.get("")
def page(request: Request):
    return templates.TemplateResponse("sound.html", {"request": request, "themes": web_themes.choices(request)})
