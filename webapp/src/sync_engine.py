"""The Sync engine's own settings (Settings > Connections, István 2026-12-27): who may reach the server, how fast it may go, how soon
it notices a change, and how gently it runs. Curo keeps them in app_meta and lays them on its Syncthing (syncthing_service.py)
each time it starts and whenever one changes, so Syncthing's own config never has to be touched by hand.
"""

from __future__ import annotations

import json
import urllib.request

from . import db
from . import syncthing_service as st
from .log import get_logger

logger = get_logger(__name__)

PREFS_META = "sync_engine_prefs"
SPEEDS = ("0", "1024", "5120", "20480")  # KiB/s; 0 is no limit
CHOICES = {
    # Where computers may reach the server from: home only finds and is found on the local network alone.
    "reach": ("anywhere", "direct", "home"),
    "upload": SPEEDS,
    "download": SPEEDS,
    # How soon a change is seen: at once by watching the folders, or by a look every hour (fewer wake-ups on a small server).
    "watch": ("now", "hourly"),
    # What goes compressed between the server and a computer.
    "compress": ("metadata", "always", "never"),
    "gentle": ("1", "0"),  # the engine runs at low priority, so the rest of Curo stays quick while it hashes
}
DEFAULTS = {k: v[0] for k, v in CHOICES.items()}


def prefs(conn) -> dict:
    try:
        stored = json.loads(db.get_app_meta(conn, PREFS_META) or "{}")
    except ValueError:
        stored = {}
    return {k: (stored.get(k) if stored.get(k) in CHOICES[k] else DEFAULTS[k]) for k in CHOICES}


def save(conn, key: str, value: str) -> dict:
    if key not in CHOICES or value not in CHOICES[key]:
        raise ValueError(f"Unknown setting {key}={value}")
    current = prefs(conn) | {key: value}
    db.set_app_meta(conn, PREFS_META, json.dumps(current))
    return current


def options(p: dict) -> dict:
    """Syncthing's /rest/config/options for these settings."""
    port = st.sync_port()
    listen = [f"tcp://:{port}", f"quic://:{port}"] + (["dynamic+https://relays.syncthing.net/endpoint"] if p["reach"] == "anywhere" else [])
    far = p["reach"] != "home"
    return {"listenAddresses": listen, "relaysEnabled": p["reach"] == "anywhere", "globalAnnounceEnabled": far, "natEnabled": far,
            "localAnnounceEnabled": True, "maxSendKbps": int(p["upload"]), "maxRecvKbps": int(p["download"]),
            "setLowPriority": p["gentle"] == "1"}


def apply(conn) -> None:
    """Lays the settings on the running engine: the options, then each folder's watching and each device's compression."""
    p = prefs(conn)
    st._call(conn, "PATCH", "/rest/config/options", options(p))
    watch = {"fsWatcherEnabled": p["watch"] == "now", "rescanIntervalS": 3600}
    for f in st._call(conn, "GET", "/rest/config/folders") or []:
        st._call(conn, "PATCH", "/rest/config/folders/" + urllib.request.quote(f["id"], safe=""), watch)
    me = (st._call(conn, "GET", "/rest/system/status") or {}).get("myID")
    for d in st._call(conn, "GET", "/rest/config/devices") or []:
        if d.get("deviceID") != me:
            st._call(conn, "PATCH", "/rest/config/devices/" + urllib.request.quote(d["deviceID"]), {"compression": p["compress"]})


def scan_all(conn) -> None:
    st._call(conn, "POST", "/rest/db/scan")


def pause_all(conn, paused: bool) -> None:
    st._call(conn, "POST", "/rest/system/pause" if paused else "/rest/system/resume")


def paused(conn) -> bool:
    """True when every paired computer is paused (Pause all)."""
    try:
        me = (st._call(conn, "GET", "/rest/system/status") or {}).get("myID")
        others = [d for d in st._call(conn, "GET", "/rest/config/devices") or [] if d.get("deviceID") != me]
    except st.SyncthingError:
        return False
    return bool(others) and all(d.get("paused") for d in others)
