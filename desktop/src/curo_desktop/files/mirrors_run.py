"""The service's rsync round for Music, Books and Films (files/mirror.py does one run): the key registered with the server
once, the host key pinned, then each kept kind pulled at home, one at a time, with its progress in folders.json's
"mirrors" so Secretary shows it like the other volumes. Away from home nothing runs: the apps stream."""

from __future__ import annotations

import time
from typing import Any

from .. import activity, config
from . import folders, mirror


def _note(kind: str, **fields: Any) -> None:
    s = folders.state()
    s.setdefault("mirrors", {}).setdefault(kind, {}).update(fields, at=time.time())
    folders._save_state(s)


def register(cfg: config.Config, again: bool = False) -> bool:
    """Gives the server this computer's mirror key (once) and keeps its answer. False when the server has no rsync yet.
    `again`: a new key and a fresh answer even though one is kept (the server let the old key in no longer)."""
    s = folders.state()
    if (s.get("rsync") and not again) or not s.get("computer_id"):
        return bool(s.get("rsync"))
    server = folders.sealed_or_none(cfg)
    if server is None:
        return False
    if again:
        mirror.forget()  # the key and the pinned host key both: the answer below brings the server's fingerprint anew
    public = mirror.new_key() if not mirror.has_key() else None
    if public is None:  # a key from an earlier try whose answer was lost: a fresh one, the server replaces the old
        mirror.forget()
        public = mirror.new_key()
    try:
        answer = server.call("POST", "/rsync/key", {"public_key": public})
    except Exception as exc:  # noqa: BLE001  an older server: Syncthing goes on as before
        if again:
            raise
        if "404" in str(exc) or "not_found" in str(exc):
            mirror.forget()
            return False
        raise
    rs = (answer or {}).get("rsync") or answer
    if not rs or not rs.get("host"):
        return False
    s = folders.state()
    s["rsync"] = {k: rs.get(k) for k in ("host", "port", "user", "host_key_fingerprint", "modules")}
    folders._save_state(s)
    if again:
        mirror.pin_host(s["rsync"]["host"], int(s["rsync"].get("port") or 2222), s["rsync"].get("host_key_fingerprint") or "")
        activity.log("Curodesk made a new mirror key with the server (the old one no longer opened it)")
    else:
        activity.log("Music, Books and Films now come by rsync at home; away, the apps stream them")
    return True


def reconnect(cfg: config.Config) -> bool:
    """A new key and the server's host key pinned again, for a mirror that ssh no longer lets in. At most once an hour, so a
    server that keeps refusing never turns into a key every round."""
    s = folders.state()
    if time.time() - float(s.get("rekeyed_at") or 0) < 3600:
        return False
    s["rekeyed_at"] = time.time()
    folders._save_state(s)
    return register(cfg, again=True)


def run(cfg: config.Config, progress_for=None, allow: set[str] | None = None) -> list[str]:
    """One round: each kept mirrored kind pulled when at home. Answers what it said."""
    from .pipe import at_home

    s = folders.state()
    rs = s.get("rsync")
    if not rs:
        return []
    kinds = [k for k, mode in cfg.folders.items() if mode == "keep" and k in mirror.KINDS]
    if not kinds:
        return []
    if not at_home(rs["host"], int(rs.get("port") or 2222)):
        for kind in kinds:
            _note(kind, state="Streams while away")
        return []
    if not mirror.known_hosts().exists():
        mirror.pin_host(rs["host"], int(rs.get("port") or 2222), rs.get("host_key_fingerprint") or "")
    said = []
    for kind in kinds:
        if kind in (s.get("paused") or []):
            _note(kind, state="Paused")
            continue  # paused by hand in Secretary
        held = (s.get("mirrors") or {}).get(kind, {}).get("held")
        if held and kind not in (allow or set()):
            continue  # waits for the person's answer
        before = (folders.state().get("mirrors") or {}).get(kind, {}).get("state", "")
        _note(kind, state="Syncing 0%", held="")
        step = (progress_for(kind) if progress_for else None)

        def progress(done: int, total: int, words: str, kind=kind, step=step) -> None:
            _note(kind, state=f"Syncing {round(100 * done / total) if total else 100}%", done_bytes=done, total_bytes=total)
            if step:
                step(done, total, words)

        def pull(rs=rs, kind=kind, progress=progress):
            return mirror.pull(rs, kind, folders.local_path(kind), progress, allow_removals=kind in (allow or set()))

        try:
            try:
                out = pull()
            except mirror.NoEntry:
                if not reconnect(cfg):  # tried within the hour already: the row says so, the next hour tries again
                    raise
                rs = folders.state()["rsync"]
                out = pull(rs)
        except mirror.Held as exc:
            _note(kind, state="Paused: " + str(exc), held=str(exc), gone=exc.gone[:200], gone_count=len(exc.gone))
            said.append(f"{folders.label(kind)} paused: {exc}")
            if exc.gone:  # the person decides; an empty server is never a question, only a stop
                from .. import notify

                notify.send(f"Curodesk paused {folders.label(kind)}", f"{exc}. Remove them here too?",
                            actions={"yes": "Yes, remove", "keep": "Not now"}, urgency="critical", icon="dialog-warning",
                            on_action=lambda key, k=kind: run(config.load(), allow={k}) if key == "yes" else None)
            continue
        except Exception as exc:  # noqa: BLE001  any fault says so on the row, never a "Syncing 0%" left standing
            _note(kind, state="Problem: " + str(exc))
            if before != "Problem: " + str(exc):  # the same fault every round is said once, not every two minutes
                said.append(f"{folders.label(kind)}: {exc}")
            continue
        _note(kind, state="Up to date", last=time.time())
        if out["copied"] or out["removed"]:
            said.append(f"{folders.label(kind)}: {out['copied']} files came, {out['removed']} removed")
    for line in said:
        activity.log(line)
    return said
