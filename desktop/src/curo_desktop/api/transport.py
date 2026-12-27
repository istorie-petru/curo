"""HTTP for the Curo API: Bearer token, JSON in and out, plain words for failures. Standard library only, so the service runs
anywhere Python does. Mirrors the Android SDK's rules: a 502-530 or an HTML answer means the server can't be reached."""

from __future__ import annotations

import json
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from .. import __version__

USER_AGENT = f"curo-desktop/{__version__}"


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, current: Any = None):
        super().__init__(message)
        self.status, self.code = status, code
        self.current = current  # a 409's item as the server has it now
        self.tunnel = False  # the answer came through Cloudflare (the public address), not straight from the server


class AuthError(ApiError):
    """The token was refused or lacks a scope: pair again (or allow the scope in Settings, API access)."""


class Unreachable(ApiError):
    """No answer from the server (offline, asleep, a proxy page). Edits wait in the outbox."""

    def __init__(self, message: str):
        super().__init__(0, "unreachable", message)


def _detail(body: bytes) -> tuple[str, str]:
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return "error", body[:200].decode("utf-8", "replace")
    if isinstance(detail, dict):
        return str(detail.get("error") or "error"), str(detail.get("message") or detail)
    return "error", str(detail)


def _current(body: bytes) -> Any:
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return None
    return detail.get("current") if isinstance(detail, dict) else None


class Transport:
    def __init__(self, server: str, token: str, timeout: float = 20.0):
        self.server = server.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._ssl = ssl.create_default_context()

    def url(self, path: str, query: dict[str, Any] | None = None) -> str:
        q = {k: ("true" if v is True else "false" if v is False else v) for k, v in (query or {}).items() if v is not None and v != ""}
        return self.server + path + ("?" + urllib.parse.urlencode(q, doseq=True) if q else "")

    def request(self, method: str, path: str, query: dict[str, Any] | None = None, body: Any = None,
                headers: dict[str, str] | None = None, raw: bytes | None = None) -> Any:
        """Answers parsed JSON, or bytes for anything that isn't JSON (covers, streams, files)."""
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.url(path, query), data=data, method=method)
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        req.add_header("User-Agent", USER_AGENT)
        req.add_header("Accept", "application/json")
        if body is not None and raw is None:
            req.add_header("Content-Type", "application/json")
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl if self.server.startswith("https") else None) as resp:
                payload, kind = resp.read(), resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            if 502 <= exc.code <= 530 or exc.headers.get("Content-Type", "").startswith("text/html"):
                raise Unreachable(f"The server answered {exc.code}") from None
            code, message = _detail(payload)
            err = (AuthError(exc.code, code, message) if exc.code in (401, 403) else ApiError(exc.code, code, message, _current(payload)))
            err.tunnel = bool(exc.headers.get("CF-RAY")) or exc.headers.get("Server", "").lower() == "cloudflare"
            raise err from None
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError) as exc:
            raise Unreachable(f"Can't reach {self.server}: {getattr(exc, 'reason', exc)}") from None
        if kind.startswith("text/html"):
            raise Unreachable("The server answered with a web page, not the API")
        if "json" in kind:
            return json.loads(payload) if payload else None
        return payload
