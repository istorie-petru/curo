"""Moving a volume's files to another place, and filling a volume from files already on this computer (István, 2026-12-27:
moving Music from the HDD to the SSD meant removing the volume, adding it again and downloading 120 GB anew; "THIS SHOULD BE
FIXED IN THE APP").

Both work file by file, so they can say how far they are in bytes, and never overwrite: a file already at the new place with
the same size is kept (that is the reuse), one with another size stops the whole move before anything is touched. A move
across disks copies first, checks every file arrived whole, and only then sends the old place to the Trash, so nothing is
lost if it stops halfway. The source of a fill is only read.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

Progress = Callable[[int, int, str], None]  # bytes done, bytes in all, a few words
SKIP = (".stfolder", ".stignore", ".stversions", ".syncthing.", "~syncthing~")  # Syncthing's own, never carried over


@dataclass
class Plan:
    files: list[tuple[Path, Path, int]] = field(default_factory=list)  # (from, to, size) still to bring
    reused: int = 0  # files already at the new place, same size
    reused_bytes: int = 0
    clashes: list[str] = field(default_factory=list)  # same name, other size: never overwritten

    @property
    def total(self) -> int:
        return sum(size for _f, _t, size in self.files)


def _ours(rel: Path) -> bool:
    return not any(part.startswith(SKIP) for part in rel.parts)


def plan(source: Path, target: Path) -> Plan:
    """What bringing `source` into `target` means, without touching either."""
    out = Plan()
    for root, dirs, names in os.walk(source):
        dirs[:] = [d for d in dirs if not d.startswith(SKIP)]
        for name in names:
            src = Path(root) / name
            rel = src.relative_to(source)
            if not _ours(rel) or not src.is_file() or src.is_symlink():
                continue
            size = src.stat().st_size
            dst = target / rel
            if dst.exists():
                if dst.is_file() and dst.stat().st_size == size:
                    out.reused += 1
                    out.reused_bytes += size
                else:
                    out.clashes.append(str(rel))
                continue
            out.files.append((src, dst, size))
    return out


def bring(p: Plan, move: bool, progress: Progress | None = None, stop: Callable[[], bool] | None = None) -> int:
    """Copies (or, on the same disk, renames) the planned files; answers the bytes brought. A copy is written beside its
    place and renamed when whole, so a stop leaves no half file under the real name."""
    total, done = p.total, 0
    for src, dst, size in p.files:
        if stop and stop():
            break
        dst.parent.mkdir(parents=True, exist_ok=True)
        if move and src.stat().st_dev == dst.parent.stat().st_dev:
            os.rename(src, dst)
        else:
            part = dst.with_name(dst.name + ".curo-part")
            shutil.copy2(src, part)
            os.replace(part, dst)
        done += size
        if progress:
            progress(done, total, f"{dst.name}")
    return done


def arrived(p: Plan) -> list[str]:
    """The planned files that are not at their new place whole (empty when all arrived)."""
    return [str(dst) for _src, dst, size in p.files if not (dst.is_file() and dst.stat().st_size == size)]


def to_trash(path: Path) -> bool:
    """Sends a folder to the Trash (gio, as Files does), never deletes it outright; False when there is no Trash to use."""
    if not path.exists():
        return True
    if shutil.which("gio"):
        try:
            return subprocess.run(["gio", "trash", str(path)], capture_output=True, timeout=600).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False
    return False


def empty_dirs_only(path: Path) -> bool:
    """True when a folder holds nothing but empty folders and Syncthing's own marks (what a whole move leaves behind)."""
    for root, _dirs, names in os.walk(path):
        rel = Path(root).relative_to(path)
        if any(_ours(rel / n) for n in names):
            return False
    return True
