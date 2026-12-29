"""Settings > Connections: the phone apps, the computers that sync with Syncthing, AI and other tools (MCP, personal
tokens), and the API's change history and activity.

Feature document: docs/canon.md (20. API and MCP)

A new token's secret is shown once: the create POST keeps it in memory for a few minutes under the token's uid, and the
pairing window takes it out on a plain page or modal load (a fetch that only follows the redirect leaves it), so it never
travels in a URL or lands in the database.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import quote, urlencode, urlsplit

import segno
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, Response
from markupsafe import Markup

from .. import access_tokens, api_activity, api_contract, api_history, api_reference, clock
from ..api_write import EditError
from ..deps import get_db, templates, wants_json
from .settings_libraries import library_context

router = APIRouter(tags=["settings-api-access"])

PAGE = "/settings/connections"
PATH = "/settings/api-access"
_CRUMBS = [{"url": "/settings", "name": "Settings"}]
_REVEAL_FOR = timedelta(minutes=5)
_fresh: dict[str, tuple[str, datetime]] = {}


def base_url(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _keep_fresh(uid: str, secret: str) -> None:
    now = clock.now()
    for key in [k for k, (_s, at) in _fresh.items() if now - at > _REVEAL_FOR]:
        del _fresh[key]
    _fresh[uid] = (secret, now)


def _take_fresh(request: Request, uid: str) -> str | None:
    if wants_json(request.headers.get("x-requested-with")):
        return None
    secret, at = _fresh.pop(uid, (None, None))
    return secret if secret and clock.now() - at <= _REVEAL_FOR else None


def _pairing(base: str, secret: str = "", secrets: dict[str, str] | None = None) -> dict[str, object]:
    """The link that connects a phone app (or, with `secrets`, every app at once, each with its own token), and the same
    link as a QR code drawn here, so the tokens go to no other service."""
    if secrets:
        link = f"curo://pair-all?url={quote(base, safe='')}&" + "&".join(f"{k}={quote(v, safe='')}" for k, v in secrets.items())
    else:
        link = f"curo://pair?url={quote(base, safe='')}&token={quote(secret, safe='')}"
    # Black on white in both themes: scanners need the contrast.
    code = segno.make(link, error="m").svg_inline(scale=4, border=4, dark="#000", light="#fff", omitsize=True)
    parts = urlsplit(base)
    return {"link": link, "qr": Markup(code), "local": parts.hostname in ("localhost", "127.0.0.1", "::1"),
            "public_http": parts.scheme == "http" and not access_tokens.phone_plain_http_ok(parts.hostname)}


def _redirect(url: str, **msg) -> RedirectResponse:
    return RedirectResponse(url=url + ("?" + urlencode(msg, quote_via=quote) if msg else ""), status_code=303)


def _tokens_and_apps(conn) -> tuple[list[dict], list[dict]]:
    tokens = [t | {"access": access_tokens.describe(t["scopes"]), "app": access_tokens.app_of(t)} for t in access_tokens.list_tokens(conn)]
    apps = [{"key": key, **app, "name": access_tokens.label(key), "tokens": [t for t in tokens if t["app"] == key]} for key, app in access_tokens.APPS.items()
            if not app.get("retired") or any(t["app"] == key for t in tokens)]
    return tokens, apps


def _used(at: str | None) -> str:
    """"Used today", "Used yesterday", "Used 27 Dec", or "Not used yet"."""
    if not at:
        return "Not used yet"
    days = (clock.today() - datetime.fromisoformat(at[:10]).date()).days
    return "Used " + ("today" if days <= 0 else "yesterday" if days == 1 else templates.env.filters["short_day"](at))


def _phone_rows(apps: list[dict]) -> tuple[list[dict], list[dict]]:
    """The Phone apps window (István 2026-12-29 rework): one row per app with a short status, each extra phone as a row of its
    own under it, and the apps that are no longer made in a card of their own. What a token may do shows only when it was
    changed from what its app needs, so a row stays one line."""
    def phone(t: dict, default: str) -> dict:
        changed = access_tokens.normal_scopes(t["scopes"], "") != access_tokens.normal_scopes(default, "")
        return t | {"used": _used(t["last_used_at"]), "changed": t["access"] if changed else ""}

    current, old = [], []
    for app in apps:
        phones = sorted((phone(t, app["scopes"]) for t in app["tokens"]), key=lambda t: t["created_at"] or "")
        last = max((t["last_used_at"] or "" for t in phones), default="")
        if not phones:
            status = "Not connected"
        elif len(phones) == 1:
            status = "Connected · " + phones[0]["used"] + (" · " + phones[0]["changed"] if phones[0]["changed"] else "")
        else:
            status = f"{len(phones)} phones · " + (_used(last).replace("Used", "last used") if last else "not used yet")
        (old if app.get("retired") else current).append(app | {"phones": phones, "status": status})
    return current, old


@router.get(PAGE + "/phones")
def phones_window(request: Request, conn=Depends(get_db)):
    """Connect a phone's ⋯, Phone apps (István 2026-12-27): every app, connected or not, in a window; the page keeps one row."""
    current, old = _phone_rows(_tokens_and_apps(conn)[1])
    return templates.TemplateResponse(request, "settings_connections_phones_modal.html", {"apps": current, "old_apps": old})


@router.get(PAGE + "/computers")
def computers_window(request: Request, conn=Depends(get_db)):
    """Connect a computer's ⋯, Connected computers: each one with its last sync and Remove, in a window."""
    return templates.TemplateResponse(request, "settings_connections_computers_modal.html", library_context(request, conn))


@router.get(PAGE)
def connections_page(request: Request, conn=Depends(get_db)):
    tokens, apps = _tokens_and_apps(conn)
    from .. import sync_computers
    from . import settings as settings_page

    computer_tokens = sync_computers.token_uids(conn)  # listed under Computers, not as tools
    cfg = request.app.state.settings
    return templates.TemplateResponse(request, "settings_connections.html", {
        "active_tab": "settings_connections", "crumbs": _CRUMBS, "title": "Connections",
        "apps": apps, "tools": [t for t in tokens if not t["app"] and t["uid"] not in computer_tokens], "base": base_url(request),
        "env_drift": settings_page._env_file_drift(cfg),
        "restart_available": getattr(cfg, "deploy_mode", "local") == "production",
        **library_context(request, conn),
    })


@router.get(PAGE + "/activity")
def activity_page(request: Request, conn=Depends(get_db)):
    return templates.TemplateResponse(request, "settings_connections_activity.html", {
        "active_tab": "settings_connections", "crumbs": _CRUMBS, "title": "Activity",
        "visits": api_activity.recent_visits(conn),
        "changes": [c | {"when": _local(c["at"])} for c in api_history.list_changes(conn)],
        "conflict": request.query_params.get("conflict", ""),
    })


@router.get(PAGE + "/api")
def reference_page(request: Request):
    return templates.TemplateResponse(request, "settings_api_reference.html", {
        "active_tab": "settings_connections", "crumbs": _CRUMBS, "title": "REST API", "base": base_url(request), "area": None, "areas": api_reference.areas().values(),
    })


@router.get(PAGE + "/api/{area}")
def reference_area_page(area: str, request: Request):
    found = api_reference.areas().get(area)
    if found is None:
        return _redirect(PAGE + "/api")
    return templates.TemplateResponse(request, "settings_api_reference.html", {
        "active_tab": "settings_connections", "crumbs": [*_CRUMBS, {"url": PAGE + "/api", "name": "REST API"}], "title": found["name"], "area": found,
    })


@router.get(PAGE + "/openapi.json")
def openapi_file():
    """The contract for a signed-in browser; a tool with a token reads the same at /api/v1/openapi.json."""
    return Response(api_contract.text(api_reference.document()), media_type="application/json", headers={"Cache-Control": "private, no-cache"})


@router.get(PATH)
def api_access_page(request: Request):
    return _redirect(PAGE)  # the page became Settings > Connections


def _local(stamp: str) -> str:
    return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%dT%H:%M")


@router.post(PATH + "/apps/{app}")
def connect_app(app: str, conn=Depends(get_db)):
    made = access_tokens.create_app_token(conn, app)
    if made is None:
        return _redirect(PAGE, error="Unknown app")
    _keep_fresh(*made)
    return _redirect(f"{PATH}/pair/{made[0]}")


@router.post(PATH + "/apps-all")
def connect_all_apps(conn=Depends(get_db)):
    """Every phone app at once: one code that the first app scanned hands on to the others on the same phone."""
    made = access_tokens.create_all_app_tokens(conn)
    group = "all-" + next(iter(made.values()))[0]
    _keep_fresh(group, "\n".join(f"{key}={secret}" for key, (_uid, secret) in made.items()))
    return _redirect(f"{PATH}/pair-all/{group}")


@router.get(PATH + "/pair-all/{group}")
def pair_all_modal(group: str, request: Request):
    packed = _take_fresh(request, group)
    secrets = dict(line.split("=", 1) for line in packed.split("\n")) if packed else None
    return templates.TemplateResponse(request, "settings_pair_modal.html", {
        "token": {"name": "All phone apps"}, "app": {"name": "All phone apps"}, "all": True, "secret": packed,
        "pairing": _pairing(base_url(request), secrets=secrets) if secrets else None})


@router.get(PATH + "/pair/{uid}")
def pair_modal(uid: str, request: Request, conn=Depends(get_db)):
    token = access_tokens.get_token(conn, uid)
    if token is None:
        return _redirect(PAGE, error="That connection no longer exists")
    secret = _take_fresh(request, uid)
    key = access_tokens.app_of(token) or ""
    app = {**access_tokens.APPS[key], "name": access_tokens.label(key)} if key in access_tokens.APPS else None
    return templates.TemplateResponse(request, "settings_pair_modal.html", {
        "token": token, "app": app, "secret": secret,
        "pairing": _pairing(base_url(request), secret) if secret and app else None})


@router.get(PATH + "/new")
def new_token_modal(request: Request):
    return templates.TemplateResponse(request, "settings_api_token_modal.html", {
        "token": None, "scope_rows": access_tokens.scope_rows(access_tokens.DEFAULT_SCOPES)})


@router.get(PATH + "/tokens/{uid}/edit")
def edit_token_modal(uid: str, request: Request, conn=Depends(get_db)):
    token = access_tokens.get_token(conn, uid)
    if token is None:
        return _redirect(PAGE, error="That token no longer exists")
    key = access_tokens.app_of(token)
    if key:  # a phone app's window is called as the app is now (Mini, not Curodav Mini); the token keeps its name
        token = token | {"client_name": access_tokens.label(key)}
    return templates.TemplateResponse(request, "settings_api_token_modal.html", {
        "token": token, "scope_rows": access_tokens.scope_rows(token["scopes"])})


@router.post(PATH + "/tokens")
def create_token(name: str = Form(""), grant: list[str] = Form(default=[]), scopes_sent: str = Form(""), conn=Depends(get_db)):
    uid, secret = access_tokens.create_personal_token(conn, name, " ".join(grant) if scopes_sent else access_tokens.DEFAULT_SCOPES)
    _keep_fresh(uid, secret)
    return _redirect(f"{PATH}/pair/{uid}")


@router.post(PATH + "/tokens/{uid}")
def save_token_access(uid: str, grant: list[str] = Form(default=[]), conn=Depends(get_db)):
    if not access_tokens.set_scopes(conn, uid, " ".join(grant)):
        return _redirect(PAGE, error="That token no longer exists")
    return _redirect(PAGE, note="Access saved")


@router.post(PATH + "/tokens/{uid}/revoke")
def revoke_token(uid: str, conn=Depends(get_db)):
    from .. import sync_computers

    computer = sync_computers.of_token(conn, uid)
    if computer:  # a computer's own connection: the computer goes with it (FS-16)
        sync_computers.remove(conn, computer)
    access_tokens.revoke_token(conn, uid)
    return _redirect(PAGE, note="Access removed")


@router.post(PATH + "/changes/{uid}/undo")
def undo_change(uid: str, force: str = Form(""), conn=Depends(get_db)):
    try:
        api_history.undo(conn, uid, force=force == "1")
    except EditError as exc:
        query = {"error": f"{exc}. Undo anyway replaces those later changes too." if exc.code == "conflict" else str(exc)}
        if exc.code == "conflict":
            query["conflict"] = uid
        return _redirect(PAGE + "/activity", **query)
    return _redirect(PAGE + "/activity", note="Undone")
