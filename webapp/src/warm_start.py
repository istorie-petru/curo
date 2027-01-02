"""The first page after a start as quick as the rest (Q1, QA-10): FastAPI builds each route's state when a request first walks
past it, and Jinja compiles a template when it is first drawn, so the first page after a start took 0.6 s (2 s on the server).
Right after the start a background thread does both once; a request that comes sooner does the rest of it itself, as before."""

from __future__ import annotations

import threading
import time

from .log import get_logger

logger = get_logger("warm_start")
NOWHERE = "/__curo_warm_start__"  # an address no route has, so every route is walked past


def _routes(app) -> None:
    scope = {"type": "http", "method": "GET", "path": NOWHERE, "root_path": "", "query_string": b"", "headers": [], "app": app}
    for route in app.router.routes:
        try:
            route.matches(scope)
        except Exception:  # noqa: BLE001 - a route that cannot be matched here is simply built on its first request
            pass


def _templates() -> int:
    from .deps import templates

    env = templates.env
    count = 0
    for name in env.list_templates(extensions=["html", "svg", "xml", "txt"]):
        try:
            env.get_template(name)
            count += 1
        except Exception:  # noqa: BLE001 - a template that does not compile alone (a macro file) is compiled when used
            pass
    return count


def start(app) -> threading.Thread:
    def run() -> None:
        started = time.perf_counter()
        _routes(app)
        made = _templates()
        logger.info("Warm start: routes built and %d templates compiled in %d ms", made, round((time.perf_counter() - started) * 1000))

    thread = threading.Thread(target=run, name="warm-start", daemon=True)
    thread.start()
    return thread
