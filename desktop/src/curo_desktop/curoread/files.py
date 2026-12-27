"""Copies kept for offline: a book's or comic's file fetched from Curo once, read from here after.

They live in Curo's own cache unless another folder is picked in Preferences (DESIGN.md 33: Curo's data stays out of the home
folder; a Folder row moves it). A file is written to a hidden part file and renamed when whole, so a cut download never looks
kept. Nothing here is ever removed except by the person (Remove Download), and never because the server's list changed.

Comics are read straight from their archive (CBZ, or a plain ZIP of pictures): the pages are its pictures in natural order.
"""

from __future__ import annotations

import json
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable

from .. import config, paths
from . import shelf

PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp")
CHUNK = 256 * 1024
SPARE = 512 * 1024 * 1024  # always leave this much of the disk free


class NoRoom(Exception):
    """The disk would be too full after this download."""


def folder() -> Path:
    picked = config.load().curoread_folder
    root = Path(picked).expanduser() if picked else paths.cache_dir() / "curoread" / "files"
    root.mkdir(parents=True, exist_ok=True)
    return root


def move_to(new: str) -> int:
    """Another folder for the kept copies ("" = Curo's own): the copies move with it, so none is fetched again. Answers how
    many moved."""
    old = folder()
    index = _index()  # it lives in the folder: read before the folder changes, written in the new one
    cfg = config.load()
    cfg.curoread_folder = new
    config.save(cfg)
    target = folder()
    moved = 0
    if target.resolve() == old.resolve():
        return 0
    for got in index.values():
        src = old / got["name"]
        if src.is_file() and not (target / got["name"]).exists():
            shutil.move(str(src), str(target / got["name"]))
            moved += 1
    if index:
        merged = {**_index(), **index}
        _save_index(merged)
        (old / "kept.json").unlink(missing_ok=True)
    return moved


def _index() -> dict[str, Any]:
    try:
        return json.loads((folder() / "kept.json").read_text())
    except (OSError, ValueError):
        return {}


def _save_index(index: dict[str, Any]) -> None:
    p = folder() / "kept.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1))
    tmp.replace(p)


def kept(uid: str) -> Path | None:
    got = _index().get(uid)
    if not got:
        return None
    p = folder() / got["name"]
    return p if p.is_file() else None


def on_disk(item: dict[str, Any]) -> Path | None:
    """The entry's file in the Books volume on this computer (rsync's copy of the server's library), when it is there and
    whole: read from here, offline too, instead of fetched (István, 2026-12-27: stream, with the local volume as fallback).
    Needs the file's path inside the library from the server ("path" on each file); None when it isn't known or not here."""
    try:
        from ..files import folders

        if config.load().folders.get("calibre") != "keep":
            return None
        root = folders.local_path("calibre")
    except Exception:  # noqa: BLE001  no volumes set up: fetched as before
        return None
    fmt = shelf.best_format(item)
    for f in sorted(item.get("files") or [], key=lambda f: str(f.get("format") or "").lower() != fmt):
        rel = str(f.get("path") or "")
        if not rel or rel.startswith("/") or ".." in Path(rel).parts:
            continue
        p = root / rel
        if p.is_file() and (not f.get("size") or p.stat().st_size == f["size"]):
            return p
    return None


def kept_all() -> dict[str, Path]:
    out = {}
    for uid, got in _index().items():
        p = folder() / got["name"]
        if p.is_file():
            out[uid] = p
    return out


def size_of_kept() -> int:
    return sum(p.stat().st_size for p in kept_all().values())


def safe(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", text).strip(" .-")[:80] or "untitled"


def download(item: dict[str, Any], progress: Callable[[float], None] | None = None, opener: Callable[..., Any] | None = None) -> Path:
    """Fetches the entry's file (the format Curoread opens) and keeps it. `opener` stands in for urlopen in tests."""
    from ..api import connect

    fmt = shelf.best_format(item)
    if not fmt:
        raise LookupError("This has no file on the server")
    uid = str(item["uid"])
    api = connect(timeout=30)
    url = api.t.url(f"/api/v1/media/items/{uid}/file", {"format": fmt})
    req = urllib.request.Request(url)
    if api.t.token:
        req.add_header("Authorization", "Bearer " + api.t.token)
    name = f"{safe(str(item.get('title') or uid))} ({uid[:8]}).{fmt}"
    target = folder() / name
    part = folder() / f".{name}.part"
    with (opener or urllib.request.urlopen)(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        free = shutil.disk_usage(folder()).free
        if total and free - total < SPARE:
            raise NoRoom(f"{total // (1024 * 1024)} MB would leave too little room on this disk")
        got = 0
        with open(part, "wb") as out:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                if progress and total:
                    progress(got / total)
    part.replace(target)
    index = _index()
    index[uid] = {"name": name, "format": fmt, "title": item.get("title") or "", "size": target.stat().st_size}
    _save_index(index)
    return target


def remove(uid: str) -> None:
    index = _index()
    got = index.pop(uid, None)
    if got:
        (folder() / got["name"]).unlink(missing_ok=True)
        _save_index(index)


# Comics ----------------------------------------------------------------------------------------------------------------

def _natural(name: str) -> list[Any]:
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", name)]


def readable_comic(path: Path) -> bool:
    return zipfile.is_zipfile(path)


def pages(path: Path) -> list[str]:
    """The pictures in a comic archive, in reading order (natural: 2 before 10), hidden and system files left out."""
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(PICTURES) and not n.endswith("/")
                 and not any(part.startswith((".", "__MACOSX")) for part in n.split("/"))]
    return sorted(names, key=_natural)


def page(path: Path, name: str) -> bytes:
    with zipfile.ZipFile(path) as z:
        return z.read(name)
