"""Crashes: what failed is kept in a small file and sent to the server's Logs (Settings > Logs, component desktop.<part>) the
next time the service reaches it, as the phones do. A service that keeps stopping (three unclean stops within an hour) rings
once with a plain notification.
"""

from __future__ import annotations

import json
import platform
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__, paths

KEEP = 20  # reports kept while the server can't be reached
RING_AFTER = 3  # unclean stops within RING_WINDOW
RING_WINDOW = 3600


def _dir() -> Path:
    d = paths.state_dir() / "crashes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _device() -> str:
    name = "Linux"
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if line.startswith("PRETTY_NAME="):
                name = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return f"{platform.node()}, {name}"


def keep(app: str, trace: str) -> Path:
    """Writes one report; the oldest go beyond KEEP."""
    report = {"app": app, "version": __version__, "device": _device(), "trace": trace[-16000:],
              "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    f = _dir() / f"{time.time_ns()}.json"
    f.write_text(json.dumps(report, ensure_ascii=False))
    for old in sorted(_dir().glob("*.json"))[:-KEEP]:
        old.unlink(missing_ok=True)
    return f


def pending() -> list[Path]:
    return sorted(_dir().glob("*.json"))


def install(app: str) -> None:
    """Catches what nothing else caught, in the main thread and in every other thread."""
    before = sys.excepthook

    def main_hook(kind, value, tb):
        if not issubclass(kind, (KeyboardInterrupt, SystemExit)):
            keep(app, "".join(traceback.format_exception(kind, value, tb)))
        before(kind, value, tb)

    def thread_hook(args):
        if args.exc_type is not SystemExit:
            keep(app, f"in thread {args.thread.name if args.thread else '?'}\n"
                 + "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))

    sys.excepthook = main_hook
    threading.excepthook = thread_hook


def send(api) -> int:
    """Sends what is kept; a report goes only once the server took it. Never raises."""
    files = pending()
    if not files:
        return 0
    reports: list[dict[str, Any]] = []
    for f in files:
        try:
            reports.append(json.loads(f.read_text()))
        except (OSError, ValueError):
            f.unlink(missing_ok=True)
    try:
        api.crashes(body={"reports": reports[:20]})
    except Exception:  # noqa: BLE001  offline or an older server: kept for the next round
        return 0
    for f in files[:20]:
        f.unlink(missing_ok=True)
    return min(len(reports), 20)


def _starts_file() -> Path:
    return paths.state_dir() / "service-starts.json"


def started(now: float | None = None) -> bool:
    """Notes a start of the service. Answers True when the stops before it were unclean often enough to ring."""
    now = time.time() if now is None else now
    try:
        s = json.loads(_starts_file().read_text())
    except (OSError, ValueError):
        s = {}
    unclean = [t for t in s.get("unclean", []) if now - t < RING_WINDOW]
    if s.get("running"):  # the last run never said it stopped
        unclean.append(now)
    ring = len(unclean) >= RING_AFTER and now - s.get("rang", 0) > RING_WINDOW
    _starts_file().write_text(json.dumps({"running": True, "unclean": unclean, "rang": now if ring else s.get("rang", 0)}))
    return ring


def stopped() -> None:
    """A clean stop: the next start doesn't count this run as a crash."""
    try:
        s = json.loads(_starts_file().read_text())
    except (OSError, ValueError):
        s = {}
    s["running"] = False
    _starts_file().write_text(json.dumps(s))
