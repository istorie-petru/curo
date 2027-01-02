"""Curo, not Syncthing, decides when the server's folders are scanned (canon 5.1, roadmap FS-5).

Syncthing's own watcher and its timed rescans are off for every folder of Curo's Syncthing. Curo watches the folders
with inotify, keeps its own small index of each (path, size, time, inode, disk) and looks at what changed before it lets
Syncthing scan: only a scan sends a change made on the server to the devices, so a disk that came loose, a folder that was
emptied or a big removal on the server never reaches them.

Held when, against the last accepted look: the folder or its marker (.stfolder) is gone, it sits on another disk, it would
be left empty, or the net loss is at least 2% of its files or bytes and also at least 20 files or 1 GB. Net loss counts only
files that are gone everywhere: a file renamed or moved keeps its inode; one in the Curo Bin (System/Bin, put there from
the explorer) or in Syncthing's own Bin (.stversions, replaced or removed by a device) was not lost.

A hold pauses the folder and asks once, the same question as the delete fuse over what comes in (sync_fuse.trip): Yes sends
the folder as it is now; Restore pulls the missing files back from the devices (the folder turns receive-only, its local
changes are reverted, and it goes back to sending only once nothing is left to bring back).

Changes are looked at once the folder has been quiet for QUIET seconds (MAX_WAIT at most), and every folder is looked at
every LOOK_EVERY seconds anyway, so nothing depends on inotify. The pure comparison (`verdict`) needs no Syncthing.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import json
import os
import select
import struct
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from .log import get_logger

logger = get_logger(__name__)

SHARE = 0.02
MIN_FILES = 20
MIN_BYTES = 1 << 30
QUIET = 10.0
MAX_WAIT = 600.0
LOOK_EVERY = 1800.0
ROUND_S = 15
SKIP = (".stfolder", ".stversions", ".stignore")
SYNCTHING_TEMP = (".syncthing.", "~syncthing~")
PULL_BACK_WAIT = 600


# the index -----------------------------------------------------------------------------------------------------------
@dataclass
class Look:
    dev: int = 0
    files: dict[str, tuple[int, int, int]] = field(default_factory=dict)  # rel -> (size, mtime_ns, inode)
    path: str = ""

    def to_json(self) -> dict:
        return {"dev": self.dev, "path": self.path, "files": {k: list(v) for k, v in self.files.items()}}

    @classmethod
    def from_json(cls, value: dict) -> "Look":
        return cls(int(value.get("dev") or 0), {k: tuple(v) for k, v in (value.get("files") or {}).items()}, str(value.get("path") or ""))


def walk(root: Path) -> Look | None:
    """The folder as it is now, or None when it is not there."""
    try:
        dev = root.stat().st_dev
    except OSError:
        return None
    files: dict[str, tuple[int, int, int]] = {}
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP]
        for n in names:
            if n in SKIP or n.startswith(SYNCTHING_TEMP):
                continue
            p = os.path.join(d, n)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            files[os.path.relpath(p, root)] = (st.st_size, st.st_mtime_ns, st.st_ino)
    return Look(dev, files, str(root))


def inodes(*dirs: Path) -> set[int]:
    """Inodes of every file under these folders (the two Bins)."""
    out: set[int] = set()
    for top in dirs:
        if not top.is_dir():
            continue
        for d, _dirs, names in os.walk(top):
            for n in names:
                try:
                    out.add(os.lstat(os.path.join(d, n)).st_ino)
                except OSError:
                    pass
    return out


@dataclass
class Verdict:
    ok: bool
    reason: str = ""
    lost: list[str] = field(default_factory=list)
    lost_bytes: int = 0


def verdict(known: Look | None, now: Look | None, marker: bool, kept: set[int] = frozenset()) -> Verdict:
    """Whether a scan may send what changed since the last accepted look."""
    if now is None:
        return Verdict(False, "its folder is missing")
    if not marker:
        return Verdict(False, "its folder marker is gone")
    if known is None or not known.files:
        return Verdict(True)
    if known.dev and now.dev != known.dev and known.path == now.path:  # a folder Curo moved keeps its files by name
        return Verdict(False, "it is on another disk now")
    if not now.files:
        return Verdict(False, f"all {len(known.files)} files are gone")
    present = {v[2] for v in now.files.values()} | set(kept)
    lost = [rel for rel, v in known.files.items() if rel not in now.files and v[2] not in present]
    lost_bytes = sum(known.files[r][0] for r in lost)
    total_bytes = sum(v[0] for v in known.files.values()) or 1
    share = max(len(lost) / len(known.files), lost_bytes / total_bytes)
    if share >= SHARE and (len(lost) >= MIN_FILES or lost_bytes >= MIN_BYTES):
        return Verdict(False, f"{len(lost)} files were removed on the server", lost, lost_bytes)
    return Verdict(True, lost=lost, lost_bytes=lost_bytes)


def _index_dir(db_path) -> Path:
    from . import syncthing_service as st

    return st.data_dir(db_path) / "sync-index"


def _index_file(db_path, folder_id: str) -> Path:
    return _index_dir(db_path) / (urllib.parse.quote(folder_id, safe="") + ".json")


def load(db_path, folder_id: str) -> Look | None:
    try:
        return Look.from_json(json.loads(_index_file(db_path, folder_id).read_text()))
    except (OSError, ValueError):
        return None


def save(db_path, folder_id: str, look: Look) -> None:
    f = _index_file(db_path, folder_id)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(look.to_json()))
    os.replace(tmp, f)


def forget(db_path, folder_id: str) -> None:
    """The next look is accepted as it is (after the user said Yes, or the folder was set up again)."""
    _index_file(db_path, folder_id).unlink(missing_ok=True)


def noted(db_path, folder_id: str, root: Path, rels) -> None:
    """Curo itself just changed these files and had Syncthing scan them: the index follows, so a note deleted in the
    web app is not counted as lost later."""
    look = load(db_path, folder_id)
    if look is None:
        return
    for rel in rels:
        try:
            st = os.lstat(root / rel)
            look.files[rel] = (st.st_size, st.st_mtime_ns, st.st_ino)
        except OSError:
            look.files.pop(rel, None)
    save(db_path, folder_id, look)


# the watcher ---------------------------------------------------------------------------------------------------------
IN_MODIFY, IN_ATTRIB, IN_CLOSE_WRITE = 0x2, 0x4, 0x8
IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x40, 0x80, 0x100, 0x200
IN_DELETE_SELF, IN_MOVE_SELF, IN_ISDIR, IN_Q_OVERFLOW = 0x400, 0x800, 0x40000000, 0x4000
MASK = IN_MODIFY | IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE | IN_DELETE_SELF | IN_MOVE_SELF | IN_ATTRIB


class Watcher:
    """inotify over every folder, no extra library. take() hands out folders quiet for QUIET seconds."""

    def __init__(self, stop_event: threading.Event | None = None) -> None:
        self.ok = False
        self.stop_event = stop_event
        self.lock = threading.Lock()
        self.dirty: dict[str, float] = {}
        self.since: dict[str, float] = {}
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
        threading.Thread(target=self._loop, daemon=True, name="sync-scan-watch").start()

    def watch(self, key: str, root: Path) -> None:
        if not self.ok or self.roots.get(key) == root or not root.is_dir():
            return
        self.roots[key] = root
        for d, dirs, _ in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP]
            self._add(key, Path(d))

    def _add_tree(self, key: str, top: Path) -> None:
        for d, dirs, _ in os.walk(top):
            dirs[:] = [x for x in dirs if x not in SKIP]
            self._add(key, Path(d))

    def _add(self, key: str, path: Path) -> None:
        wd = self.libc.inotify_add_watch(self.fd, os.fsencode(path), MASK)
        if wd >= 0:
            self.wd[wd] = (key, path)

    def touch(self, key: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        with self.lock:
            self.dirty[key] = now
            self.since.setdefault(key, now)

    def take(self, now: float | None = None) -> list[str]:
        now = time.time() if now is None else now
        with self.lock:
            ready = [k for k, t in self.dirty.items() if now - t >= QUIET or now - self.since.get(k, t) >= MAX_WAIT]
            for k in ready:
                del self.dirty[k]
                self.since.pop(k, None)
        return ready

    def _loop(self) -> None:
        while not (self.stop_event and self.stop_event.is_set()):
            select.select([self.fd], [], [], 5 if self.stop_event else 60)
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
                if key is None or name.startswith((b".syncthing.", b"~syncthing~")) or name in (b".stversions", b".stfolder"):
                    continue
                if mask & IN_ISDIR and mask & (IN_CREATE | IN_MOVED_TO):  # watched before anyone hears of it, so a file written
                    self._add_tree(key, path / os.fsdecode(name))      # in it right after is never missed (a moved-in tree whole)
                self.touch(key)
        os.close(self.fd)  # stopped with the app
        self.ok = False


# checking and scanning -----------------------------------------------------------------------------------------------
def _bins(conn, db_path, root: Path) -> list[Path]:
    """Every place Curo itself puts what is deleted in the app: what is there was not lost."""
    files = Path(os.environ.get("CC_FILES_DIR", "").strip() or Path(db_path).parent / "files").expanduser()
    out = [root / ".stversions", files / "System" / "Bin"]
    from importlib import import_module

    def part(name: str):
        return import_module("." + name, __package__)

    for find in (lambda: part("plugins.curosound.care").bin_folder(),  # Sound's library care
                 lambda: part("api_files")._trash_root(conn),  # the files API's trash
                 lambda: part("explorer_files").bin_dir(conn)):
        try:
            got = find()
            if got:
                out.append(Path(got))
        except Exception:  # noqa: BLE001  a part that is off or older
            continue
    return out


def check(conn, db_path, folder: dict) -> str:
    """Looks at one folder and scans it when the look passes; otherwise pauses it and asks once. Returns what happened."""
    from . import sync_fuse
    from . import syncthing_service as st

    folder_id, root = folder["id"], Path(folder["path"]).expanduser()
    known = load(db_path, folder_id)
    now = walk(root)
    marker = (root / ".stfolder").exists()
    v = verdict(known, now, marker, inodes(*_bins(conn, db_path, root)) if known and now else set())
    if not v.ok:
        label = folder.get("label") or folder_id
        sync_fuse.trip(conn, folder_id, label, v.reason, v.lost, 0)
        value = sync_fuse.trips(conn)
        if folder_id in value:
            value[folder_id]["local"] = True  # made on the server: Restore pulls them back from the devices
            sync_fuse._save_trips(conn, value)
        return "held: " + v.reason
    st._call(conn, "POST", "/rest/db/scan?folder=" + urllib.parse.quote(folder_id, safe=""))
    save(db_path, folder_id, now)
    return "scanned"


def settle_folder(conn, folder: dict) -> bool:
    """Syncthing's watcher and timed rescans off for this folder. True when it had to change it."""
    from . import syncthing_service as st

    if not folder.get("fsWatcherEnabled") and not folder.get("rescanIntervalS"):
        return False
    st._call(conn, "PATCH", st._folder_url(folder["id"]), {"fsWatcherEnabled": False, "rescanIntervalS": 0})
    return True


def pull_back(conn, folder_id: str, wait: int = PULL_BACK_WAIT, sleep=time.sleep) -> bool:
    """Restore after a hold made on the server: the missing files come back from the devices. The folder goes back to
    sending only when nothing is left to bring back; otherwise it stays receive-only (it never sends a delete then)."""
    from . import syncthing_service as st

    url = st._folder_url(folder_id)
    kind = (st._call(conn, "GET", url) or {}).get("type") or "sendreceive"
    st._call(conn, "PATCH", url, {"type": "receiveonly", "paused": False})
    q = urllib.parse.quote(folder_id, safe="")
    st._call(conn, "POST", "/rest/db/scan?folder=" + q)
    st._call(conn, "POST", "/rest/db/revert?folder=" + q)
    deadline = time.time() + wait
    while time.time() < deadline:
        sleep(2)
        info = st._call(conn, "GET", "/rest/db/status?folder=" + q) or {}
        if info.get("state") == "idle" and not info.get("needFiles") and not info.get("receiveOnlyTotalItems"):
            if kind != "receiveonly":
                st._call(conn, "PATCH", url, {"type": kind})
            return True
    logger.warning("Sync scan: %s still has files to bring back; it stays receive-only", folder_id)
    return False


def round_once(conn, db_path, watcher: Watcher, last: dict[str, float], now: float | None = None) -> dict[str, str]:
    """One round over every folder of Curo's Syncthing. Returns {folder id: what happened} for those looked at."""
    from . import sync_fuse
    from . import syncthing_service as st

    now = time.time() if now is None else now
    done: dict[str, str] = {}
    held = sync_fuse.trips(conn)
    ready = set(watcher.take(now))
    for f in st._call(conn, "GET", "/rest/config/folders") or []:
        fid = f["id"]
        try:
            settle_folder(conn, f)
        except st.SyncthingError:
            pass
        watcher.watch(fid, Path(f["path"]).expanduser())
        if f.get("paused") or fid in held:
            continue
        if fid in ready or now - last.get(fid, 0) >= LOOK_EVERY:
            last[fid] = now
            try:
                done[fid] = check(conn, db_path, f)
            except st.SyncthingError as exc:
                done[fid] = str(exc)
    return done


def start(db_path, stop_event: threading.Event) -> None:
    from . import db
    from . import syncthing_service as st

    def loop() -> None:
        watcher = None  # made once Syncthing runs, so a server (or a test app) without it holds no inotify thread
        last: dict[str, float] = {}
        while not stop_event.wait(ROUND_S):
            try:
                with db.connect(db_path, reuse_schema=True) as conn:
                    if st.running(conn):
                        watcher = watcher or Watcher(stop_event)
                        round_once(conn, db_path, watcher, last)
            except Exception:
                logger.exception("Sync scan round failed")

    threading.Thread(target=loop, daemon=True, name="sync-scan").start()
