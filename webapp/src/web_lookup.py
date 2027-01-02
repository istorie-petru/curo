"""Asking an online service for details (Tracker's lookups, Music's MusicBrainz, AcoustID and lyrics): one way to fetch, read JSON and
wait out a busy service, each answer recorded for Settings, Outside (outside.py). Shared by plugins, so it lives in the shell (MG-10)."""

from __future__ import annotations

import errno
import json
import socket
import time
import urllib.request
from typing import Any, Callable

from . import outside

TIMEOUT = 8
MAX_BYTES = 6 * 1024 * 1024  # a cover is the largest thing asked for
USER_AGENT = "Curodesk library (self-hosted)"


class LookupError_(Exception):
    """A service could not be reached or answered something unreadable."""

    def __init__(self, message: str, status: int | None = None, retry_after: float = 0, offline: bool = False) -> None:
        super().__init__(message)
        self.status, self.retry_after, self.offline = status, retry_after, offline

    @property
    def passing(self) -> bool:
        """Worth asking again: no answer in time, too many requests, or the service's own trouble. Not when the host cannot be
        found or reached at all (no internet): that does not pass in seconds, and a page must not wait for it (QA-5)."""
        return (self.status is None and not self.offline) or (self.status is not None and (self.status == 429 or self.status >= 500))


def fetch(url: str, data: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = TIMEOUT) -> bytes:
    request = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https hosts only)
            body = response.read(MAX_BYTES + 1)
        outside.record(url, True)
        return body
    except Exception as exc:  # network, TLS, HTTP status: all mean "not reachable now"
        status = getattr(exc, "code", None)
        if outside.counts_as_down(status if isinstance(status, int) else None):
            outside.record(url, False, str(exc))
        wait = str((getattr(exc, "headers", None) or {}).get("Retry-After") or "")
        raise LookupError_(str(exc), status if isinstance(status, int) else None, float(wait) if wait.isdigit() else 0, _offline(exc)) from exc


def _offline(exc: BaseException) -> bool:
    """The host could not be found or reached (no internet, no name server), as opposed to a slow answer."""
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, (socket.gaierror, ConnectionRefusedError)) or (isinstance(reason, OSError) and not isinstance(reason, TimeoutError)
                                                                           and getattr(reason, "errno", None) in (errno.ENETUNREACH, errno.EHOSTUNREACH))


def patiently(ask: Callable[[], Any], within: float, pause: float = 1.0) -> Any:
    """ask(), repeated with growing pauses (never shorter than the service asks) while the trouble may pass and `within` seconds last."""
    until = time.monotonic() + within
    while True:
        try:
            return ask()
        except LookupError_ as exc:
            wait = max(pause, exc.retry_after)
            if not exc.passing or time.monotonic() + wait >= until:
                raise
            time.sleep(wait)
            pause *= 2


def get_json(url: str, data: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = TIMEOUT) -> Any:
    try:
        return json.loads(fetch(url, data, headers, timeout))
    except ValueError as exc:
        raise LookupError_("unreadable answer") from exc
