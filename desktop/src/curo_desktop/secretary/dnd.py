"""Do Not Disturb on a schedule: GNOME has Do Not Disturb but no schedule, so Curo switches GNOME's own one
(org.gnome.desktop.notifications show-banners) at From and back at To. It switches it back only if it turned it on itself,
and a change made by hand inside the hours is left alone until the next night. Curo's reminders obey it like every app's.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta

from .. import activity, paths

SCHEMA, KEY = "org.gnome.desktop.notifications", "show-banners"


class GSettings:
    """GNOME's Do Not Disturb, through the gsettings command (no session: always "unknown", nothing is changed)."""

    def banners(self) -> bool | None:
        if not shutil.which("gsettings"):
            return None
        try:
            out = subprocess.run(["gsettings", "get", SCHEMA, KEY], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return None
        return {"true": True, "false": False}.get(out.stdout.strip())

    def set_banners(self, on: bool) -> None:
        subprocess.run(["gsettings", "set", SCHEMA, KEY, "true" if on else "false"], capture_output=True, timeout=5)


def minutes(hhmm: str) -> int:
    h, _, m = (hhmm or "0:0").partition(":")
    return int(h) * 60 + int(m or 0)


def window_start(cfg, now: datetime) -> datetime | None:
    """When tonight's (or this morning's) hours began, if now is inside them; None outside."""
    start, end = minutes(cfg.dnd_from), minutes(cfg.dnd_to)
    if start == end:
        return None
    t = now.hour * 60 + now.minute
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if start < end:
        return midnight + timedelta(minutes=start) if start <= t < end else None
    if t >= start:
        return midnight + timedelta(minutes=start)
    if t < end:
        return midnight - timedelta(days=1) + timedelta(minutes=start)
    return None


def _state_file():
    """Whether Do Not Disturb is ours to turn off: state, not data (it moved from the data folder on 2026-12-25)."""
    path = paths.state_dir() / "dnd.json"
    old = paths.data_dir() / "dnd.json"
    if old.exists() and not path.exists():
        old.replace(path)
    return path


def _load() -> dict:
    try:
        return json.loads(_state_file().read_text())
    except (OSError, ValueError):
        return {}


def _save(s: dict) -> None:
    _state_file().parent.mkdir(parents=True, exist_ok=True)
    _state_file().write_text(json.dumps(s))


def tick(cfg, now: datetime | None = None, gs: GSettings | None = None) -> str:
    """One look: turns GNOME's Do Not Disturb on at the start of the hours and off at the end. Answers what it did
    ("on", "off" or "")."""
    gs = gs or GSettings()
    now = now or datetime.now()
    s = _load()
    began = window_start(cfg, now) if cfg.quiet_hours else None
    key = began.isoformat(timespec="minutes") if began else ""
    if not s.get("ours") and (not began or s.get("night") == key):
        return ""  # nothing to turn on or put back: GNOME isn't asked at all (this runs every 5 seconds)
    banners = gs.banners()
    if banners is None:
        return ""
    if began and s.get("night") != key:  # a new night: once, at its start
        s = {"night": key, "ours": False}
        if banners:
            gs.set_banners(False)
            s["ours"] = True
            activity.log("Do Not Disturb on, until " + cfg.dnd_to)
            _save(s)
            return "on"
        _save(s)
        return ""
    if not began and s.get("ours"):  # the hours are over (or the schedule was turned off): put it back, if still ours
        s["ours"] = False
        _save(s)
        if not banners:
            gs.set_banners(True)
            activity.log("Do Not Disturb off")
            return "off"
        return ""
    if began and s.get("ours") and banners:  # turned off by hand inside the hours: leave it, and it's no longer ours
        s["ours"] = False
        _save(s)
    return ""
