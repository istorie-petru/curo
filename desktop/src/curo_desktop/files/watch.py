"""Watching kept folders with the kernel's inotify (no extra library), and the grace window for edits made outside Curo
(GNOME Files, an editor, a copy): a change marks the folder busy, and Curo looks at it only once nothing has been written
there for the grace window (config.grace_seconds, 30 s unless changed) and no program still holds a file open for editing
(its lock or swap file is there: LibreOffice, Office, Vim, Emacs, Kate, a copy or download in progress). Then the fuse sees
what changed and the batch is sent. A folder busy longer than MAX_WAIT is looked at anyway. Without inotify (or past the
system's watch limit) the service still checks every round; nothing depends on this for safety."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import select
import struct
import threading
import time
from pathlib import Path

IN_MODIFY, IN_ATTRIB, IN_CLOSE_WRITE = 0x2, 0x4, 0x8
IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x40, 0x80, 0x100, 0x200
IN_DELETE_SELF, IN_MOVE_SELF, IN_ISDIR, IN_Q_OVERFLOW = 0x400, 0x800, 0x40000000, 0x4000
MASK = IN_MODIFY | IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE | IN_DELETE_SELF | IN_MOVE_SELF | IN_ATTRIB
QUIET = 30.0  # the grace window's default, in seconds
MAX_WAIT = 600.0  # a folder busy this long (an editor left open all day) is looked at anyway


def editing(name: str) -> bool:
    """A file a program keeps beside the one it is editing or still writing."""
    return (name.startswith((".~lock.", "~$", ".#", ".goutputstream-")) or name.endswith((".swp", ".swx", ".swo", ".kate-swp",
            ".part", ".crdownload", ".partial", ".tmp")))


class Watcher:
    def __init__(self) -> None:
        self.ok = False
        self.lock = threading.Lock()
        self.dirty: dict[str, float] = {}  # folder key -> last change time
        self.since: dict[str, float] = {}  # folder key -> first change of this busy spell
        self.open: dict[str, set[str]] = {}  # folder key -> lock and swap files there now
        self.grace = QUIET
        self.wd: dict[int, tuple[str, Path]] = {}
        self.roots: dict[str, Path] = {}
        lib = ctypes.util.find_library("c")
        if not lib:
            return
        self.libc = ctypes.CDLL(lib, use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            return
        self.ok = True
        threading.Thread(target=self._loop, daemon=True).start()

    def watch(self, key: str, root: Path) -> None:
        """Watches root and every folder under it (Syncthing's own folders left out)."""
        if not self.ok or self.roots.get(key) == root or not root.is_dir():
            return
        self.roots[key] = root
        for d, dirs, _ in os.walk(root):
            dirs[:] = [x for x in dirs if x not in (".stfolder", ".stversions")]
            self._add(key, Path(d))

    def _add(self, key: str, path: Path) -> None:
        wd = self.libc.inotify_add_watch(self.fd, os.fsencode(path), MASK)
        if wd >= 0:
            self.wd[wd] = (key, path)

    def take(self, now: float | None = None) -> list[str]:
        """Folders changed, quiet for the grace window and with nothing open for editing; each is handed out once."""
        now = time.time() if now is None else now
        with self.lock:
            ready = [k for k, t in self.dirty.items()
                     if (now - t >= self.grace and not self.open.get(k)) or now - self.since.get(k, t) >= MAX_WAIT]
            for k in ready:
                del self.dirty[k]
                self.since.pop(k, None)
        return ready

    def busy(self) -> set[str]:
        """Folders inside their grace window: the round leaves them alone until take() hands them out."""
        with self.lock:
            return set(self.dirty)

    def touch(self, key: str, name: str = "", gone: bool = False, now: float | None = None) -> None:
        """One change seen in a folder (also what the tests drive)."""
        now = time.time() if now is None else now
        with self.lock:
            self.dirty[key] = now
            self.since.setdefault(key, now)
            if name and editing(name):
                held = self.open.setdefault(key, set())
                (held.discard if gone else held.add)(name)

    def _loop(self) -> None:
        while True:
            select.select([self.fd], [], [], 60)
            try:
                data = os.read(self.fd, 65536)
            except BlockingIOError:
                continue
            except OSError:
                return
            i = 0
            while i + 16 <= len(data):
                wd, mask, _cookie, length = struct.unpack_from("iIII", data, i)
                name = data[i + 16:i + 16 + length].rstrip(b"\0")
                i += 16 + length
                if mask & IN_Q_OVERFLOW:
                    for k in list(self.roots):
                        self.touch(k)
                    continue
                key, path = self.wd.get(wd, (None, None))
                if key is None or name.startswith((b".syncthing.", b"~syncthing~")):
                    continue
                self.touch(key, os.fsdecode(name), gone=bool(mask & (IN_DELETE | IN_MOVED_FROM)))
                if mask & IN_ISDIR and mask & (IN_CREATE | IN_MOVED_TO):
                    self._add(key, path / os.fsdecode(name))
