"""Your Curo profile (name and avatar) as the apps show it: GET /api/v1/profile, the picture from /api/v1/profile/avatar, both
kept in the cache so Secretary greets you by your Curo name offline too. Never on the GTK thread."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import paths


def _file() -> Path:
    return paths.cache_dir() / "profile.json"


def avatar_path(version: str) -> Path:
    return paths.cache_dir() / f"avatar-{version}"


def kept() -> dict[str, Any]:
    """What the last refresh kept: {"name", "avatar"} (avatar: a version whose picture is in the cache), or {}."""
    try:
        got = json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}
    v = str(got.get("avatar") or "")
    if v and not avatar_path(v).is_file():
        got["avatar"] = ""
    return got


def refresh(api: Any) -> dict[str, Any]:
    """Asks Curo; answers the profile when it changed, else None-like {}. The picture is fetched only for a new version."""
    got = api.t.request("GET", "/api/v1/profile", {}) or {}
    out = {"name": str(got.get("name") or "").strip(), "avatar": str(got.get("avatar") or "")}
    v = out["avatar"]
    if v and not avatar_path(v).is_file():
        data = api.t.request("GET", "/api/v1/profile/avatar", {"v": v})
        if isinstance(data, bytes) and data:
            for old in paths.cache_dir().glob("avatar-*"):
                old.unlink(missing_ok=True)
            avatar_path(v).write_bytes(data)
        else:
            out["avatar"] = ""
    if out == kept():
        return {}
    _file().write_text(json.dumps(out))
    return out
