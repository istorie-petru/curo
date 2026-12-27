"""The translator (FS-12): tasks and events as plain .ics files in ~/.local/share/curo/files/Tasks and …/Calendar (or a
folder picked in Settings, Files), one file per item,
so any program can open, edit, copy or delete them, and the edits go back to the server.

Plain kernel parts only: real files written to a temporary name and renamed into place, the item's uid inside the file
(and in a `user.curodav.uid` xattr where the file system keeps them), no FUSE, no mount. The two-way logic is the EDS
bridge's (eds.Bridge) with this file store in place of GNOME's; its fingerprints are kept apart ("files:" kinds).

- An edit is taken only after the grace window: the file untouched for `grace_seconds` and no editor lock file in the folder.
- A deleted file sends the delete, and the item's last copy goes to the Curo Bin (kept 90 days) to be dropped back in.
- A missing folder is never read as "everything deleted": it is made again with every file.
- Many deletes or changes at once stop at the urgency block, like every outgoing change (urgency.check_outbox).
- Each kind is off until switched on in Settings, Files."""

from __future__ import annotations

import os
import re
import secrets
import time
from pathlib import Path
from typing import Any

from .. import activity, paths
from . import ics

FOLDERS = {"tasks": "Tasks", "events": "Calendar"}
COMPONENT = {"tasks": "VTODO", "events": "VEVENT"}
XATTR = "user.curodav.uid"
TEMP = ".curodav-"  # our own half-written files: never read, never a sign of someone editing
BIN_DAYS = 90
EVERYTHING = object()  # fresh(): the whole folder waits (an editor has it open, or it is gone)


def root() -> Path:
    """Where the files live: ~/.local/share/curo/files by default (Curo's own data, out of the home folder), or the
    folder picked in Settings, Files."""
    from .. import config

    picked = getattr(config.load(), "translator_dir", "") or ""
    return Path(picked).expanduser() if picked else paths.data_dir() / "files"


def folder(kind: str) -> Path:
    return root() / FOLDERS[kind]


def bin_dir(kind: str) -> Path:
    return paths.data_dir() / "bin" / FOLDERS[kind]


def file_name(title: str) -> str:
    """A file name from the title: no slashes or control characters, not hidden, at most 80 characters."""
    name = re.sub(r"[\x00-\x1f/\\]+", " ", title or "").strip().lstrip(".").strip()
    return (" ".join(name.split())[:80].strip() or "Untitled") + ".ics"


def wrap(kind: str, component: str) -> str:
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{ics.PRODID}", component, "END:VCALENDAR"]) + "\r\n"


def _write(path: Path, text: str, uid: str = "") -> None:
    """Atomic: a temporary file beside it, then a rename over it."""
    tmp = path.with_name(f"{TEMP}{secrets.token_hex(4)}.writing")
    tmp.write_text(text, encoding="utf-8", newline="")
    os.replace(tmp, path)
    if uid:
        try:
            os.setxattr(path, XATTR, uid.encode())
        except OSError:  # a file system without xattrs: the uid inside the file is enough
            pass


class FileStore:
    """One folder of .ics files, keyed by the iCalendar UID inside each, for eds.Bridge."""

    def __init__(self, kind: str, grace: float = 30, clock=time.time):
        self.kind, self.grace, self.clock = kind, grace, clock
        self.dir = folder(kind)
        self.paths: dict[str, Path] = {}

    def _files(self) -> list[Path]:
        if not self.dir.is_dir():
            return []
        return sorted(p for p in self.dir.iterdir() if p.suffix.lower() == ".ics" and not p.name.startswith(".") and p.is_file())

    def all(self) -> dict[str, str]:
        out: dict[str, str] = {}
        self.paths = {}
        for p in self._files():
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            uid = ics.uid_of(text)
            if not uid or f"BEGIN:{COMPONENT[self.kind]}" not in text.upper():
                continue
            if uid in out:  # a copy of a file: the first one counts, the copy is left alone
                continue
            out[uid], self.paths[uid] = text, p
        return out

    def fresh(self):
        """What is still inside the grace window: EVERYTHING while an editor has the folder or the folder is gone, else the
        UIDs of files written to in the last `grace` seconds."""
        if not self.dir.is_dir():
            return EVERYTHING
        from ..files.watch import editing

        if any(editing(p.name) and not p.name.startswith(TEMP) for p in self.dir.iterdir()):
            return EVERYTHING
        cutoff = self.clock() - self.grace
        young = set()
        for uid, p in self.paths.items():
            try:
                if p.stat().st_mtime > cutoff:
                    young.add(uid)
            except OSError:
                pass
        return young

    def held(self):
        """What must not be written over: as fresh(), but a missing folder is simply made again."""
        return self.fresh() if self.dir.is_dir() else set()

    def put(self, uid: str, text: str, exists: bool) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        title = next((ics._unesc(v) for n, _p, v in ics._props(text, COMPONENT[self.kind]) if n == "SUMMARY"), "")
        old = self.paths.get(uid) if exists else None
        want = file_name(title)
        if old is not None and old.name == want:
            path = old
        else:
            path = self._free(want, old)
        _write(path, wrap(self.kind, text), uid)
        if old is not None and old != path:
            old.unlink(missing_ok=True)  # the title changed: the file follows it
        self.paths[uid] = path

    def _free(self, name: str, keep: Path | None) -> Path:
        path = self.dir / name
        n = 2
        while path.exists() and path != keep:
            path = self.dir / f"{name[:-4]} ({n}).ics"
            n += 1
        return path

    def remove(self, uid: str) -> None:
        """Gone on the server (or replaced by the copy under its Curo uid): the file goes too."""
        p = self.paths.pop(uid, None)
        if p is not None:
            p.unlink(missing_ok=True)

    def binned(self, uid: str, item: dict[str, Any]) -> None:
        """A file deleted here: the item's last copy goes to the Curo Bin before the delete is sent."""
        to = {"tasks": ics.to_vtodo, "events": ics.to_vevent}[self.kind]
        where = bin_dir(self.kind)
        where.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H.%M")
        path = where / f"{file_name(item.get('title') or '')[:-4]} ({stamp}).ics"
        _write(path, wrap(self.kind, to({**item, "uid": uid})))
        prune(self.kind)


def prune(kind: str, now: float | None = None) -> int:
    """Copies in the Bin older than 90 days go."""
    where, gone = bin_dir(kind), 0
    cutoff = (now or time.time()) - BIN_DAYS * 86400
    for p in where.glob("*.ics") if where.is_dir() else []:
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
            gone += 1
    return gone


def kinds(cfg) -> tuple[str, ...]:
    return tuple(k for k in FOLDERS if (getattr(cfg, "translator", None) or {}).get(k))


def bridge(cache, cfg):
    """The file bridge for the kinds switched on, or None."""
    from .eds import Bridge

    on = kinds(cfg)
    if not on:
        return None
    grace = float(getattr(cfg, "grace_seconds", 30) or 30)
    b = Bridge(cache, kinds=on, store=lambda kind: FileStore(kind, grace), tag="files:", origin="files")
    return b


def switched_off(kind: str) -> None:
    activity.log(f"{FOLDERS[kind]} is no longer kept as files; the files stay")


def move_root(new: Path) -> str:
    """Another folder for the files: what is already there moves along (Tasks and Calendar), then the setting changes. The
    fingerprints stay, so nothing is sent again."""
    import shutil

    from .. import config

    old = root()
    new = new.expanduser()
    if new.resolve() == old.resolve():
        return "Already there"
    for name in FOLDERS.values():
        src, dst = old / name, new / name
        if src.is_dir():
            if dst.exists() and any(dst.iterdir()):
                raise OSError(f"{dst} already has files: pick another folder")
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                dst.rmdir()
            shutil.move(str(src), str(dst))
    cfg = config.load()
    cfg.translator_dir = "" if new.resolve() == (paths.data_dir() / "files").resolve() else str(new)
    config.save(cfg)
    activity.log(f"Tasks and Calendar files moved to {new}")
    return "Moved"
