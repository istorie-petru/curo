"""The urgency block (DESIGN.md rule 31): a change far beyond the usual cuts sync with the server for what it touches and asks
once what to do. The per-folder delete fuse stays underneath; this is the wider net:

- Files: more than `urgency_files` files gone or rewritten across all synced folders within ten minutes, or that share of
  everything (`urgency_share` percent), pauses every folder.
- Records going out: one round about to delete or change more than `urgency_records` tasks, events or contacts holds the
  outbox.
- Records coming in: the server's answer would remove at least half of a kind this computer keeps (and at least
  `urgency_records` of them): the pull is not applied, so a wiped or wrong server never empties GNOME's calendar.

The answer, from the window, the top bar, Files or `curo urgency`: restore (bring back what changed), keep (it was meant:
send it), disconnect (forget this computer here and on the server), or later (stay stopped). Nothing waits on it: the rest of
Curo works on as offline.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from typing import Any

from . import activity, notify, paths

WINDOW = 600  # seconds the file count looks back
CHOICES = ("restore", "keep", "disconnect", "later")


def _file():
    return paths.state_dir() / "urgency.json"


def state() -> dict[str, Any]:
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}


def _save(s: dict[str, Any]) -> None:
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False))
    tmp.replace(_file())


def active() -> dict[str, Any] | None:
    s = state()
    return s.get("block") or None


def block(scope: str, reason: str, **details: Any) -> bool:
    """Stops sync for `scope` ("files" or "records") and rings once. Answers False when that scope was already blocked."""
    s = state()
    if s.get("block") and s["block"].get("scope") in (scope, "all"):
        return False
    s["block"] = {"scope": scope if not s.get("block") else "all", "reason": reason, "at": time.time(), **details}
    _save(s)
    activity.log(f"Sync stopped: {reason}. Choose in Curodesk: restore, keep the changes, or disconnect.", "error")
    notify.send("Curodesk stopped syncing", f"{reason[:1].upper()}{reason[1:]}. Open Curodesk to choose what to do.",
                urgency="critical", icon="dialog-warning")
    return True


ALLOW = 900  # seconds after "keep" in which the same kind of change goes through without asking again


def clear(allow: bool = False) -> None:
    s = state()
    s.pop("block", None)
    s["recent"] = []
    s["allowed_until"] = time.time() + ALLOW if allow else 0
    _save(s)


def _allowed() -> bool:
    return time.time() < state().get("allowed_until", 0)


# ---------------------------------------------------------------- files
def count_files(changed: int, total: int, cfg, now: float | None = None, folder: str = "") -> str | None:
    """Adds one folder check's gone and rewritten files to the last ten minutes. Answers the reason when that is too much:
    `urgency_files` files, or `urgency_share` percent of all the files in the folders checked (at least 1000 of them)."""
    now = time.time() if now is None else now
    s = state()
    recent = [r for r in s.get("recent", []) if now - r[0] < WINDOW]
    if changed:
        recent.append([now, changed, total, folder])
    s["recent"] = recent
    _save(s)
    if _allowed():
        return None
    summed = sum(r[1] for r in recent)
    everything = sum({r[3]: r[2] for r in recent}.values())
    if summed >= cfg.urgency_files or (everything >= 1000 and summed >= everything * cfg.urgency_share / 100):
        return f"{summed} files were removed or rewritten across your folders within ten minutes"
    return None


# ---------------------------------------------------------------- records
def check_outbox(entries: list[dict[str, Any]], cfg) -> str | None:
    """Too many deletes or changes of one kind waiting to go out at once."""
    if _allowed():
        return None
    heavy = Counter((e["kind"], e["op"]) for e in entries if e["op"] in ("delete", "change"))
    for (kind, op), n in heavy.items():
        if n >= cfg.urgency_records:
            return f"{n} {kind} are about to be {'deleted' if op == 'delete' else 'changed'} at once"
    return None


def check_pull(kind: str, kept: int, fresh: int, cfg) -> str | None:
    """The server's list would remove at least half of what this computer keeps of a kind."""
    lost = kept - fresh
    if _allowed():
        return None
    if kept and lost >= max(cfg.urgency_records, kept / 2):
        return f"the server's answer would remove {lost} of your {kept} {kind}"
    return None


# ---------------------------------------------------------------- the answer
def resolve(choice: str, st=None, cache=None) -> str:
    """The person's answer. Answers what was done, in plain words."""
    from . import config
    from .cache import LOCAL_PREFIX, Cache
    from .files import folders

    if choice not in CHOICES:
        raise ValueError("The answer is restore, keep, disconnect or later")
    b = active()
    if not b:
        return "Nothing is stopped"
    if choice == "later":
        return "Sync stays stopped"
    if choice == "disconnect":
        from . import connect

        said = connect.disconnect()
        clear()
        return said
    cache = cache or Cache()
    said = []
    if b["scope"] in ("files", "all"):
        s = folders.state()
        for kind, trip in list((s.get("trips") or {}).items()):
            if trip.get("urgency") and st is not None:
                said.append(folders.resolve(st, kind, "restore" if choice == "restore" else "yes",
                                            server=folders.sealed_or_none(config.load())))
        s = folders.state()
        if st is not None:
            for kind, folder_id in (s.get("folders") or {}).items():
                if kind not in (s.get("trips") or {}) and kind not in (s.get("paused") or []):
                    st.pause(folder_id, False)
        s.pop("urgency_paused", None)
        folders._save_state(s)
    if b["scope"] in ("records", "all"):
        kind = b.get("kind")
        if kind and choice == "restore":  # the server lost them: this computer's copies go back as new
            back = 0
            missing = set(b.get("missing") or [])
            for item in cache.items(kind):
                if item["uid"] in missing:
                    fields = {k: v for k, v in item.items() if k not in ("uid", "updated_at", "created_at")}
                    cache.drop(kind, item["uid"])
                    cache.create(kind, fields)
                    back += 1
            said.append(f"{back} {kind} will be sent back to the server")
        elif choice == "restore":  # this computer's mass edit is taken back: the server's copy comes again
            dropped = 0
            for e in cache.outbox():
                if e["op"] in ("delete", "change"):
                    cache.done(e["id"])
                    dropped += 1
            said.append(f"{dropped} waiting changes dropped; the server's copy comes back")
        else:
            said.append("The changes go through")
    clear(allow=choice == "keep")
    activity.log("Sync goes on: " + "; ".join(x for x in said if x))
    return "Sync goes on" + (": " + "; ".join(x for x in said if x) if said else "")
