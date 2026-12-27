"""Where Curo for GNOME keeps its things, following the XDG base directories. CURO_HOME moves all of them (tests, previews)."""

from __future__ import annotations

import os
from pathlib import Path


def _xdg(var: str, fallback: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / fallback)


def _root(kind: str, var: str, fallback: str) -> Path:
    home = os.environ.get("CURO_HOME")
    path = Path(home) / kind if home else _xdg(var, fallback) / "curo"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_dir() -> Path:
    return _root("config", "XDG_CONFIG_HOME", ".config")


def data_dir() -> Path:
    return _root("data", "XDG_DATA_HOME", ".local/share")


def state_dir() -> Path:
    return _root("state", "XDG_STATE_HOME", ".local/state")


def cache_dir() -> Path:
    return _root("cache", "XDG_CACHE_HOME", ".cache")


def runtime_dir() -> Path:
    base = os.environ.get("CURO_HOME")
    path = Path(base) / "run" if base else Path(os.environ.get("XDG_RUNTIME_DIR") or state_dir()) / "curo"
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_units() -> Path:
    """systemd's folder for this person's own units: $XDG_CONFIG_HOME/systemd/user."""
    return _xdg("XDG_CONFIG_HOME", ".config") / "systemd" / "user"


def sync_root() -> Path:
    """Where folders set up before places were asked for live (~/Curo). New folders go where the user picks."""
    home = os.environ.get("CURO_HOME")
    return Path(os.environ.get("CURO_SYNC_ROOT") or (Path(home) / "Curo" if home else Path.home() / "Curo"))
