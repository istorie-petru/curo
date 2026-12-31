"""The apps' other addresses (plugins.ADDRESSES): each name leads to the page its app opens on, and a one-page app's view can be
given as a path instead of after # (/feeds/links -> /curocast#/links). Mounted last, so a page or route of its own always wins:
/library/new stays Curotrack's window, /feeds?show=starred keeps its old meaning."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from .. import plugins


def _target(address: plugins.Address, view: str, rest: str, query: str) -> str:
    if address.hashed:
        rest = rest or view
        if not rest:
            return address.page + (f"?{query}" if query else "")
        return address.page + "#/" + quote(rest, safe="/:@-._~!$&'()*+,;=") + (f"?{query}" if query else "")
    base = (address.base or address.page).rstrip("/")
    return (base + "/" + rest if rest else address.page) + (f"?{query}" if query else "")


def _route(router: APIRouter, path: str, address: plugins.Address, view: str = "", subpaths_only: bool = False) -> None:
    def leads(request: Request, rest: str = ""):
        if rest and "text/html" not in request.headers.get("accept", ""):
            return HTMLResponse("Not found", status_code=404)  # a missed call of a script is not a page to open
        return RedirectResponse(_target(address, view, rest.strip("/"), request.url.query), status_code=302)

    root = path.rstrip("/")
    if not subpaths_only:
        router.add_api_route(root or "/", leads, methods=["GET"], include_in_schema=False)
    router.add_api_route(root + "/{rest:path}", leads, methods=["GET"], include_in_schema=False)


def router() -> APIRouter:
    out = APIRouter()
    for address in plugins.ADDRESSES:
        for name in address.names:
            path, _, view = name.partition("#")
            _route(out, path, address, view.lstrip("/"))
        if address.hashed:  # the app's own address takes a view as a path too
            _route(out, address.page, address, subpaths_only=True)
    return out
