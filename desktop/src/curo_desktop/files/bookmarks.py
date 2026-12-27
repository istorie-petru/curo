"""Synced folders in the GNOME Files sidebar: one line each in GTK's bookmarks file. Only lines Curo added are ever
changed or removed (kept in folders.json under "bookmarks"), and nothing happens when `sidebar_bookmarks` is off."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote, unquote


def _file() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "gtk-3.0" / "bookmarks"


def _uri(path: Path) -> str:
    return "file://" + quote(str(path))


def _lines() -> list[str]:
    try:
        return _file().read_text().splitlines()
    except OSError:
        return []


def _write(lines: list[str]) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".curodav-tmp")
    tmp.write_text("".join(line + "\n" for line in lines))
    os.replace(tmp, f)


def sync(wanted: dict[str, tuple[Path, str]], ours: list[str]) -> list[str]:
    """Makes the sidebar hold exactly the wanted folders among the lines Curo owns (`ours`, their URIs); a line the user
    added by hand is never touched, even for the same folder. Answers the URIs Curo owns afterwards."""
    lines = _lines()
    owned = set(ours)
    want = {_uri(p): name for p, name in wanted.values()}
    keep = []
    for line in lines:
        uri = line.split(" ", 1)[0]
        if uri in owned and uri not in want:
            continue  # ours and no longer synced
        if uri in owned and uri in want:
            line = f"{uri} {want[uri]}"  # renamed or moved
        keep.append(line)
    present = {line.split(" ", 1)[0] for line in keep}
    added = []
    for uri, name in want.items():
        if uri not in present:
            keep.append(f"{uri} {name}")
            added.append(uri)
    if keep != lines:
        _write(keep)
    mine = [u for u in want if u in owned or u in added]
    return mine


def path_of(uri: str) -> Path:
    return Path(unquote(uri.removeprefix("file://")))
