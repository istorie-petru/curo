"""Q3 Quiet when idle (QA-4): a folder is walked again only when inotify saw something change in it.

`changed(key, root)` says whether a folder must be walked: always the first time, when inotify saw a change since the last
walk, when it has not been walked for LOOK_EVERY seconds (a change inotify cannot see, such as a network folder), and always
where inotify is missing. A watch younger than SETTLE seconds is not trusted yet, so a file written right after the first
walk is never missed while its event is on its way."""
from __future__ import annotations

import threading
import time
from pathlib import Path

LOOK_EVERY = 1800.0
SETTLE = 5.0
_lock = threading.Lock()
_watcher = None
_walked: dict[str, float] = {}
_since: dict[str, float] = {}


def _get():
    global _watcher
    with _lock:
        if _watcher is None:
            from . import sync_scan

            _watcher = sync_scan.Watcher()
        return _watcher


def changed(key: str, root: Path, now: float | None = None) -> bool:
    """True when the folder must be walked now; the caller walks it (a True answer counts as the walk)."""
    now = time.time() if now is None else now
    w = _get()
    if not w.ok or not root.is_dir():
        return True
    if w.roots.get(key) != root:
        w.watch(key, root)
        _since[key] = now
    with w.lock:
        dirty = w.dirty.pop(key, None) is not None
        w.since.pop(key, None)
    if dirty or key not in _walked or now - _since.get(key, now) < SETTLE or now - _walked[key] >= LOOK_EVERY:
        _walked[key] = now
        return True
    return False
