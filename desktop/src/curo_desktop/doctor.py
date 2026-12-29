"""`curo doctor` and Settings › Advanced › Copy Diagnostics: every part this computer needs, checked in plain words.

Each check answers (level, text): "ok", "warn" (works, but something is off) or "fail" (that part doesn't work). Nothing is
changed and nothing secret is shown (no token, no key, no password).
"""

from __future__ import annotations

import json
import os
import shutil
import socket
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Callable

from . import __version__, config, paths, tokens

Check = tuple[str, str]


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def check_service() -> list[Check]:
    from .service import autostart_enabled, read_status

    st = read_status()
    pid = st.get("pid")
    alive = bool(pid) and os.path.exists(f"/proc/{pid}") and st.get("state") != "stopped"
    out = [("ok", f"Service running: {st.get('message', '')}") if alive else ("fail", "Service not running")]
    if os.environ.get("CURO_HOME"):
        out.append(("ok", "Start with the session: left alone in a throwaway home"))
    else:
        out.append(("ok", "Starts with the session") if autostart_enabled() else ("warn", "Doesn't start with the session"))
    from .cli import PACKAGED_UNIT, _ours

    from . import paths

    mine = str(paths.user_units() / "curo-desktop.service")
    if PACKAGED_UNIT.exists() and os.path.exists(mine) and _ours(__import__("pathlib").Path(mine)):
        out.append(("warn", "An old unit in ~/.config hides the packaged one (Start with the session off and on fixes it)"))
    return out


def _server_date(server: str):
    """The server's own time, from the Date header of any answer (a refusal will do)."""
    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(server.rstrip("/") + "/api/v1/server", timeout=10) as r:
            date = r.headers.get("Date")
    except urllib.error.HTTPError as exc:
        date = exc.headers.get("Date")
    except Exception:  # noqa: BLE001
        return None
    try:
        return parsedate_to_datetime(date) if date else None
    except (TypeError, ValueError):
        return None


def check_server(cfg: config.Config) -> list[Check]:
    if not cfg.paired:
        return [("warn", "Not connected to a Curodesk server")]
    from .api import ApiError, AuthError, Unreachable, connect

    out: list[Check] = []
    api = connect(cfg.server, tokens.load())
    try:
        info = api.server()
        out.append(("ok", f"Server {info.get('version', '?')} at {cfg.server}"))
        date = _server_date(cfg.server)
        if date is not None:
            skew = abs((datetime.now(timezone.utc) - date).total_seconds())
            out.append(("ok", "Clock agrees with the server") if skew < 120 else ("warn", f"Clock is {int(skew)} s off the server's"))
    except Unreachable as exc:
        out.append(("warn", f"Server not reachable now ({exc}); working from this computer"))
        return out
    except AuthError:
        out.append(("fail", "The server refused this computer's connection: connect again at home"))
        return out
    except ApiError as exc:
        out.append(("fail", f"Server answered {exc.status}: {exc}"))
        return out
    from .files import folders

    try:
        sealed = folders.sealed_or_none(cfg)
        if sealed is None:
            out.append(("warn", "No device key: folder sync needs Connect at home"))
        else:
            sealed.status()
            out.append(("ok", "Device key accepted by the server"))
    except Exception as exc:  # noqa: BLE001
        out.append(("fail", f"Device key refused or folder sync unreachable ({exc})"))
    return out


def check_folders(cfg: config.Config) -> list[Check]:
    from .files import folders
    from .files.syncthing import GUI_PORT, SYNC_PORT, Syncthing, binary

    out: list[Check] = []
    if not binary():
        return [("fail", "Syncthing is not installed")]
    st = Syncthing()
    if st.running():
        out.append(("ok", f"Curodesk's Syncthing running (ports {GUI_PORT}, {SYNC_PORT})"))
    else:
        busy = [p for p in (GUI_PORT, SYNC_PORT) if not _port_free(p)]
        out.append(("warn", f"Port {', '.join(map(str, busy))} is taken by another program") if busy else
                   ("ok", "Curodesk's Syncthing stopped (starts with folder sync)"))
    for row in folders.status(st) if st.running() else []:
        level = "ok" if row.get("state") in ("synced", "syncing", "Up to date") or "Syncing" in str(row.get("state")) else "warn"
        out.append((level, f"{row.get('label', row.get('kind'))}: {row.get('state')}"))
    free = shutil.disk_usage(folders.sync_disk())
    pct = 100 * free.free / free.total
    out.append(("ok" if pct > cfg.disk_warn_percent else "warn", f"{free.free / 1e9:.1f} GB free where Curodesk syncs ({pct:.0f}%)"))
    return out


def check_gnome() -> list[Check]:
    from .secretary import eds

    out: list[Check] = []
    try:
        mods = eds._gi()
        out.append(("ok", f"GNOME calendar and contacts reachable (ICalGLib {mods[4]._version})"))
    except eds.Unavailable as exc:
        out.append(("warn", str(exc)))
    from .events import Events, Waker

    e = Events(Waker(lambda _r: None))
    e.start()
    import time

    time.sleep(0.5)
    e.stop()
    missing = {"sleep", "network"} - set(e.heard)
    out.append(("ok", "Syncs at once after sleep and network changes") if not missing else
               ("warn", f"Can't hear {' and '.join(sorted(missing))} changes; waits for the next round"))
    return out


def check_crashes() -> list[Check]:
    from . import crash

    n = len(crash.pending())
    return [("ok", "No crash waiting to be sent")] if not n else [("warn", f"{n} crash report(s) waiting for the server")]


CHECKS: list[tuple[str, Callable[[config.Config], list[Check]]]] = [
    ("Service", lambda cfg: check_service()), ("Server", check_server), ("Folders", check_folders),
    ("GNOME", lambda cfg: check_gnome()), ("Crashes", lambda cfg: check_crashes())]


def run() -> list[tuple[str, list[Check]]]:
    cfg = config.load()
    out = []
    for name, fn in CHECKS:
        try:
            out.append((name, fn(cfg)))
        except Exception as exc:  # noqa: BLE001  a check that breaks is itself a finding
            out.append((name, [("fail", f"The check failed: {exc}")]))
    return out


def text(results: list[tuple[str, list[Check]]] | None = None) -> str:
    """The report as plain text, for the terminal and the clipboard."""
    results = run() if results is None else results
    mark = {"ok": "✓", "warn": "!", "fail": "✗"}
    lines = [f"Curodesk {__version__}, {datetime.now().isoformat(timespec='seconds')}"]
    for name, checks in results:
        lines.append(name)
        lines += [f"  {mark[level]} {msg}" for level, msg in checks]
    return "\n".join(lines)


def worst(results: list[tuple[str, list[Check]]]) -> str:
    levels = {level for _n, checks in results for level, _m in checks}
    return "fail" if "fail" in levels else "warn" if "warn" in levels else "ok"


def as_json(results: list[tuple[str, list[Check]]]) -> str:
    return json.dumps([{"part": n, "checks": [{"level": lv, "text": t} for lv, t in c]} for n, c in results], ensure_ascii=False)
