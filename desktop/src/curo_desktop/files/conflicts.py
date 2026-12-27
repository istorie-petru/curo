"""The same file changed on two computers before either heard of the other's change. Syncthing keeps both: the one it chose
under the name, the other as `name.sync-conflict-<date>-<time>-<device>.ext`. Curo settles each pair at its next look:
the copy changed last keeps the name, and the other goes to the folder's Bin (kept 90 days, with where it came from), so
nothing is lost and no conflict is ever shown (canon 6.1).
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

CONFLICT = re.compile(r"^(?P<stem>.*)\.sync-conflict-(?P<at>\d{8}-\d{6})-[A-Z0-9]{7}(?P<ext>(\.[^./]*)?)$")
SKIP = {".stfolder", ".stversions", ".curodav", ".git"}


def is_conflict(path: str) -> bool:
    return bool(CONFLICT.match(os.path.basename(path)))


def original(path: Path) -> Path | None:
    m = CONFLICT.match(path.name)
    return path.with_name(m["stem"] + m["ext"]) if m else None


def _to_bin(file: Path, root: Path, bin_root: Path, stamp: str) -> Path:
    """Moves one file into the Bin at its place inside the folder, the time it was set aside in its name."""
    rel = file.relative_to(root)
    target = bin_root / rel.parent / f"{rel.stem}~{stamp}{rel.suffix}"
    n = 1
    while target.exists():
        target = target.with_name(f"{rel.stem}~{stamp}-{n}{rel.suffix}")
        n += 1
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(file, target)
    except OSError:  # the Bin is on another disk
        shutil.move(str(file), str(target))
    return target


def settle(root: Path, bin_root: Path) -> list[tuple[str, str]]:
    """Settles every conflict copy under `root`. Answers (name kept, what went to the Bin), relative to `root`.

    The copy changed last wins; on a tie the one under the name stays. When the conflict copy wins it takes the name by an
    atomic rename, so an editor or GNOME Files never sees the file missing."""
    done: list[tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        for name in filenames:
            m = CONFLICT.match(name)
            if not m:
                continue
            copy = Path(dirpath) / name
            main = copy.with_name(m["stem"] + m["ext"])
            try:
                copy_time = copy.stat().st_mtime_ns
                main_time = main.stat().st_mtime_ns if main.exists() else -1
            except OSError:
                continue
            stamp = m["at"]
            if main_time < 0:  # the name is gone (deleted on the other side): the copy simply takes it back
                os.replace(copy, main)
                done.append((str(main.relative_to(root)), ""))
            elif copy_time > main_time:
                binned = _to_bin(main, root, bin_root, stamp)
                os.replace(copy, main)
                done.append((str(main.relative_to(root)), str(binned.relative_to(bin_root))))
            else:
                binned = _to_bin(copy, root, bin_root, stamp)
                done.append((str(main.relative_to(root)), str(binned.relative_to(bin_root))))
    return done
