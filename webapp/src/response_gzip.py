"""Compressing what the server sends: pages, scripts and data, never files that are already compressed.

Songs, videos, pictures, books and archives gain nothing from gzip, and compressing them on the fly cost the CPU most of a
song's stream time, dropped the Content-Length and sent a compressed 206 answer to a Range request (seeking). They go out
as they are.
"""

from __future__ import annotations

from starlette.datastructures import Headers
from starlette.middleware.gzip import GZipMiddleware, GZipResponder, IdentityResponder
from starlette.types import Message, Receive, Scope, Send

# Content types sent as they are. SVG is text and is still compressed.
STORED = ("audio/", "video/", "image/", "font/woff", "application/zip", "application/gzip", "application/x-gzip", "application/pdf",
          "application/epub", "application/octet-stream", "application/x-7z", "application/x-rar", "application/x-cbr",
          "application/vnd.comicbook", "application/x-cbz", "application/x-tar")


def stored(content_type: str) -> bool:
    kind = content_type.split(";")[0].strip().lower()
    return kind.startswith(STORED) and kind != "image/svg+xml"


class _Responder(GZipResponder):
    async def send_with_compression(self, message: Message) -> None:
        # A stored file's start goes out at once and its body untouched (starlette's own switch for that); starlette would
        # otherwise hold the start back until it has seen the body, and then never send it for a body it was told to leave.
        if message["type"] == "http.response.start" and stored(Headers(raw=message.get("headers", [])).get("content-type", "")):
            self.initial_message = message
            self.content_type_is_excluded = True
            await self.send(message)
            return
        await super().send_with_compression(message)


class TextGZipMiddleware(GZipMiddleware):
    """GZipMiddleware that leaves already compressed files alone."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if "gzip" in Headers(scope=scope).get("Accept-Encoding", ""):
            responder = _Responder(self.app, self.minimum_size, compresslevel=self.compresslevel, thread_minimum_size=self.thread_minimum_size,
                                   exclude_content_types=self.exclude_content_types)
        else:
            responder = IdentityResponder(self.app, self.minimum_size, exclude_content_types=self.exclude_content_types)
        await responder(scope, receive, send)
