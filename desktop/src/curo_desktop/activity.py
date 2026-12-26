"""What happened, in plain words, for the Activity page of the text interface and `curo activity`: syncs, sends, problems.
One JSON line each in the state folder, trimmed to the last 2,000."""

from __future__ import annotations

import json
import threading
from datetime import datetime

from . import paths

_lock = threading.Lock()
KEEP = 2000


def _file():
    return paths.state_dir() / "activity.jsonl"


def log(text: str, level: str = "info") -> None:
    line = json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "level": level, "text": text}, ensure_ascii=False)
    with _lock:
        target = _file()
        with target.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        if target.stat().st_size > 400_000:
            lines = target.read_text(encoding="utf-8").splitlines()[-KEEP:]
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def recent(limit: int = 100) -> list[dict]:
    try:
        lines = _file().read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out
