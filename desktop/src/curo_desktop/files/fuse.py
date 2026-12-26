"""The delete fuse (canon 5.1, case studies in the 2026-12-23 sync plan).

Curo, not Syncthing, decides when a kept folder is scanned. Syncthing's watcher and timed rescans are off; Curo keeps
its own small index of each folder (path, size, mtime, inode, device), looks at what changed since, and only asks Syncthing
to scan a batch that passes:

- net loss = files gone whose content is not still in the folder (same inode, or same size and hash). A rename or a
  duplicate clean-up loses nothing.
- trip when net loss is at least 2% of files or bytes AND at least 20 files or 1 GB;
- always trip when the folder would end up empty, its marker is gone, or it now sits on another disk (unmounted drive);
- change fuse: 10% or more of the files rewritten in one batch by a program that isn't Curo.

A trip pauses the folder and asks once: "Yes, remove" (accept and send) or "Restore" (put the files back from the server).
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .. import paths

LOSS_SHARE = 0.02
LOSS_FILES = 20
LOSS_BYTES = 1 << 30
REWRITE_SHARE = 0.10
REWRITE_MIN = 20
MARKER = ".curodav-folder"
SKIP_DIRS = {".stfolder", ".stversions", ".git"}


@dataclass
class Entry:
    size: int
    mtime: int
    ino: int
    qhash: str = ""


@dataclass
class Verdict:
    ok: bool
    reason: str = ""
    gone: list[str] = field(default_factory=list)  # really lost (not moved, not a duplicate)
    moved: int = 0
    added: int = 0
    rewritten: list[str] = field(default_factory=list)
    lost_bytes: int = 0
    files_before: int = 0
    files_now: int = 0
    first_look: bool = False

    def words(self) -> str:
        if self.reason:
            return self.reason
        bits = []
        if self.gone:
            bits.append(f"{len(self.gone)} removed")
        if self.moved:
            bits.append(f"{self.moved} moved")
        if self.added:
            bits.append(f"{self.added} new")
        if self.rewritten:
            bits.append(f"{len(self.rewritten)} changed")
        return ", ".join(bits) or "no changes"


class Fuse:
    def __init__(self, db: Path | None = None):
        self.db = sqlite3.connect(db or paths.data_dir() / "fuse.sqlite")
        self.db.executescript(
            "CREATE TABLE IF NOT EXISTS files (folder TEXT, path TEXT, size INT, mtime INT, ino INT, qhash TEXT, PRIMARY KEY (folder, path));"
            "CREATE TABLE IF NOT EXISTS folders (folder TEXT PRIMARY KEY, dev INT, root TEXT);"
            "CREATE TABLE IF NOT EXISTS own (folder TEXT, path TEXT, PRIMARY KEY (folder, path));")

    # what Curo itself is about to write (Sound tag edits, the lyrics fold...): never counted as an outside rewrite
    def expect(self, folder: str, rel_paths: list[str]) -> None:
        self.db.executemany("INSERT OR IGNORE INTO own VALUES (?, ?)", [(folder, p) for p in rel_paths])
        self.db.commit()

    def mark(self, folder: str, root: Path) -> None:
        """Puts the marker file in a kept folder: if it is ever missing, the disk is not the one we know."""
        root.mkdir(parents=True, exist_ok=True)
        marker = root / MARKER
        if not marker.exists():
            marker.write_text(folder + "\n")

    def walk(self, root: Path) -> dict[str, Entry]:
        found: dict[str, Entry] = {}
        stack = [root]
        while stack:
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        if e.name in SKIP_DIRS or e.name.startswith(".syncthing.") or e.name.startswith("~syncthing~") or e.name == MARKER:
                            continue
                        try:
                            st = e.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        if stat.S_ISDIR(st.st_mode):
                            stack.append(Path(e.path))
                        elif stat.S_ISREG(st.st_mode):
                            found[os.path.relpath(e.path, root)] = Entry(st.st_size, st.st_mtime_ns, st.st_ino)
            except OSError:
                continue
        return found

    def _index(self, folder: str) -> dict[str, Entry]:
        return {p: Entry(s, m, i, h or "") for p, s, m, i, h in
                self.db.execute("SELECT path, size, mtime, ino, qhash FROM files WHERE folder = ?", (folder,))}

    def check(self, folder: str, root: Path, ignored: list[str] | None = None,
              by_sync: Callable[[str, Entry | None], bool] | None = None) -> Verdict:
        """Compares the folder with the last accepted look. Does not change the index: call accept() when it is sent.
        `by_sync(path, entry_now)` says whether a change is Syncthing applying the server's copy (not a change made here)."""
        known = self._index(folder)
        row = self.db.execute("SELECT dev FROM folders WHERE folder = ?", (folder,)).fetchone()
        if not known and row is None:
            now = self.walk(root) if root.is_dir() else {}
            return Verdict(True, first_look=True, added=len(now), files_now=len(now))
        if not root.is_dir():
            return Verdict(False, f"{root} is missing (is its disk mounted?)", files_before=len(known))
        if not (root / MARKER).exists():
            return Verdict(False, "its marker file is gone, so this may not be the same folder or disk", files_before=len(known))
        if row and row[0] and os.stat(root).st_dev != row[0]:
            return Verdict(False, "it now sits on a different disk than before", files_before=len(known))
        now = self.walk(root)
        skip = tuple(p.strip("/") + "/" for p in (ignored or []))
        own = {p for (p,) in self.db.execute("SELECT path FROM own WHERE folder = ?", (folder,))}
        v = Verdict(True, files_before=len(known), files_now=len(now))
        from .conflicts import is_conflict  # a conflict copy Curo settled is a double, never a loss

        missing = [p for p in known if p not in now and not p.startswith(skip) and not is_conflict(p)]
        new = [p for p in now if p not in known]
        v.added = len(new)
        by_ino = {e.ino: p for p, e in now.items()}
        by_size: dict[int, list[str]] = {}
        for p, e in now.items():
            by_size.setdefault(e.size, []).append(p)
        by_sync = by_sync or (lambda p, e: False)
        for p in missing:
            old = known[p]
            if by_sync(p, None):
                continue
            if old.ino in by_ino and now[by_ino[old.ino]].size == old.size:
                v.moved += 1
                continue
            if self._content_still_here(root, old, p, by_size.get(old.size, [])):
                v.moved += 1
                continue
            v.gone.append(p)
            v.lost_bytes += old.size
        v.added -= min(v.added, v.moved)
        for p, e in now.items():
            k = known.get(p)
            if k and (k.size != e.size or k.mtime != e.mtime) and p not in own and not by_sync(p, e):
                v.rewritten.append(p)
        total_bytes = sum(e.size for e in known.values()) or 1
        lost_share = max(len(v.gone) / max(len(known), 1), v.lost_bytes / total_bytes)
        if known and not now:
            v.ok, v.reason = False, f"all {len(known)} files are gone, the folder is empty"
        elif lost_share >= LOSS_SHARE and (len(v.gone) >= LOSS_FILES or v.lost_bytes >= LOSS_BYTES):
            v.ok, v.reason = False, f"{len(v.gone)} files ({_size(v.lost_bytes)}) disappeared at once"
        elif len(v.rewritten) >= REWRITE_MIN and len(v.rewritten) >= REWRITE_SHARE * max(len(known), 1):
            v.ok, v.reason = False, f"{len(v.rewritten)} files were rewritten at once by another program"
        return v

    def _content_still_here(self, root: Path, old: Entry, old_path: str, same_size: list[str]) -> bool:
        """A removed duplicate: another file with the same size and the same quick hash is still in the folder."""
        if not old.qhash:
            return False
        for p in same_size:
            if p != old_path and quick_hash(root / p, old.size) == old.qhash:
                return True
        return False

    def accept(self, folder: str, root: Path) -> None:
        """The folder as it is now becomes the known state (after a scan was allowed)."""
        now = self.walk(root)
        known = self._index(folder)
        for p, e in now.items():  # only new or changed files are read (64 KB from each end)
            k = known.get(p)
            e.qhash = k.qhash if k and k.qhash and (k.size, k.mtime, k.ino) == (e.size, e.mtime, e.ino) else quick_hash(root / p, e.size)
        self.db.execute("DELETE FROM files WHERE folder = ?", (folder,))
        self.db.executemany("INSERT INTO files VALUES (?, ?, ?, ?, ?, ?)", [(folder, p, e.size, e.mtime, e.ino, e.qhash) for p, e in now.items()])
        self.db.execute("INSERT OR REPLACE INTO folders VALUES (?, ?, ?)", (folder, os.stat(root).st_dev, str(root)))
        self.db.execute("DELETE FROM own WHERE folder = ?", (folder,))
        self.db.commit()

    def forget(self, folder: str) -> None:
        for table in ("files", "folders", "own"):
            self.db.execute(f"DELETE FROM {table} WHERE folder = ?", (folder,))
        self.db.commit()

    def sizes(self, folder: str, depth: int = 1) -> tuple[int, int, dict[str, int]]:
        """From the index: (files, bytes, bytes per top-level sub-folder)."""
        files, total, parts = 0, 0, {}
        for p, s in self.db.execute("SELECT path, size FROM files WHERE folder = ?", (folder,)):
            files += 1
            total += s
            top = p.split(os.sep, depth)[0] if os.sep in p else ""
            parts[top] = parts.get(top, 0) + s
        return files, total, parts


def quick_hash(path: Path, size: int) -> str:
    """Size + the first and last 64 KB: enough to tell a duplicate from a different file, cheap on a big music folder."""
    h = hashlib.blake2b(str(size).encode(), digest_size=12)
    try:
        with open(path, "rb") as f:
            h.update(f.read(1 << 16))
            if size > 1 << 17:
                f.seek(-(1 << 16), os.SEEK_END)
                h.update(f.read(1 << 16))
    except OSError:
        return ""
    return h.hexdigest()


def _size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


size_words = _size
