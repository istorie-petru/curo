"""The Curo API client: `transport.Transport` speaks HTTP; `generated.Api` has one method per /api/v1 operation, made by
scripts/gen_client.py from the server's openapi.json. Use `connect()` to get one for the saved server and token."""

from __future__ import annotations

from .generated import Api
from .transport import ApiError, AuthError, Transport, Unreachable


def connect(server: str = "", token: str = "", timeout: float = 20.0) -> Api:
    if not server or not token:
        from .. import config, tokens

        server = server or config.load().server
        token = token or tokens.load()
    return Api(Transport(server, token, timeout=timeout))


__all__ = ["Api", "ApiError", "AuthError", "Transport", "Unreachable", "connect"]
