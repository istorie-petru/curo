"""The one-way mirrors (D33, István 2026-12-27): a paired computer reads Music, Books and Films with rsync over SSH, at home,
from the same folders Syncthing used to share them from. Syncthing keeps only the two-way volumes of plain files.

The door is Curo's own sshd instance (curo-mirror-sshd, set up by curo-ctl, scripts/ctl/mirror.sh and deploy/mirror/). The app
only keeps, under data/mirror/:
- keys.json: {computer id: its ed25519 public key}. The root-owned mirror-keys writes every authorized_keys line from it itself
  (home network and Tailscale only, no forwarding or terminal, mirror-serve as the only command), so the app can add no option.
- modules.json: {"modules": {music|books|films: folder}}, read by the root-owned mirror-serve, which hands out only folders inside
  Curo's data and files folders, through `rrsync -ro`.
- host_key.pub: the door's host key (copied there by curo-ctl), whose fingerprint a computer pins.
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import socket
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

PORT = 2222
USER = "curo-mirror"
MODULES = {"music": "music", "books": "calibre", "films": "videos"}  # mirror name -> the syncthing_service kind whose folder it is
ED25519 = b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20"
COMPUTER = re.compile(r"pc-[0-9a-f]{12}")
_lock = threading.Lock()
_sizes: dict[str, tuple[float, dict]] = {}
SIZE_SECONDS = 60


class BadKey(ValueError):
    pass


def folder(db_path: str | Path) -> Path:
    return Path(db_path).parent / "mirror"


def _write(path: Path, value: Any) -> None:
    """Whole or not at all: mirror-keys and mirror-serve may read at any moment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(value, f, indent=1, sort_keys=True)
    os.chmod(tmp, 0o640)
    os.replace(tmp, path)


def _read(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def clean_key(text: str) -> str:
    """An OpenSSH ed25519 public key as "ssh-ed25519 <base64>" (its comment dropped), or BadKey."""
    parts = str(text or "").split()
    if len(parts) < 2 or parts[0] != "ssh-ed25519" or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", parts[1]):
        raise BadKey("public_key: an OpenSSH ed25519 key (ssh-ed25519 AAAA…)")
    try:
        blob = base64.b64decode(parts[1], validate=True)
    except ValueError:
        raise BadKey("public_key: an OpenSSH ed25519 key (ssh-ed25519 AAAA…)") from None
    if len(blob) != 51 or not blob.startswith(ED25519):
        raise BadKey("public_key: an OpenSSH ed25519 key (ssh-ed25519 AAAA…)")
    return f"ssh-ed25519 {parts[1]}"


def keys(db_path) -> dict[str, str]:
    return {k: v for k, v in _read(folder(db_path) / "keys.json").items() if isinstance(v, str)}


def set_key(db_path, computer_id: str, public_key: str) -> None:
    """The computer's key, in place of any earlier one."""
    if not COMPUTER.fullmatch(computer_id or ""):
        raise BadKey("not a paired computer")
    key = clean_key(public_key)
    with _lock:
        value = keys(db_path)
        value[computer_id] = key
        _write(folder(db_path) / "keys.json", value)
    write_modules(db_path)


def drop_key(db_path, computer_id: str) -> bool:
    with _lock:
        value = keys(db_path)
        gone = value.pop(computer_id, None)
        if gone is not None:
            _write(folder(db_path) / "keys.json", value)
    return gone is not None


def write_modules(db_path) -> dict[str, str]:
    """Where mirror-serve finds each mirror: the folders Syncthing shared them from (syncthing_service.target)."""
    from . import syncthing_service as st

    modules = {name: str(st.target(db_path, kind)) for name, kind in MODULES.items()}
    path = folder(db_path) / "modules.json"
    if _read(path).get("modules") != modules:
        with _lock:
            _write(path, {"modules": modules})
    return modules


def host_key_fingerprint(db_path) -> str:
    """The door's host key as `ssh-keygen -lf` names it (SHA256:…), for the computer to pin; "" before curo-ctl made it."""
    try:
        parts = (folder(db_path) / "host_key.pub").read_text(encoding="utf-8").split()
        blob = base64.b64decode(parts[1], validate=True)
    except (OSError, IndexError, ValueError):
        return ""
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")


def lan_host() -> str:
    """This server's own address on the home network (no packet is sent), "" when it has none."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
    except OSError:
        return ""
    return ip if ipaddress.ip_address(ip).is_private else ""


def target(db_path) -> dict[str, Any]:
    """The `rsync` block of the pair and key replies: where and how a computer reads the mirrors."""
    write_modules(db_path)
    return {"host": lan_host(), "port": PORT, "user": USER, "host_key_fingerprint": host_key_fingerprint(db_path),
            "modules": list(MODULES)}


def _size(path: Path) -> dict[str, Any]:
    files = size = 0
    newest = 0.0
    if path.is_dir():
        for root, dirs, names in os.walk(path):
            dirs[:] = [d for d in dirs if not d.startswith(".st") and d != ".stversions"]
            for name in names:
                if name.startswith((".syncthing.", ".st")):
                    continue
                try:
                    info = os.stat(os.path.join(root, name))
                except OSError:
                    continue
                files += 1
                size += info.st_size
                newest = max(newest, info.st_mtime)
    updated = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(newest)) if newest else ""
    return {"files": files, "bytes": size, "updated_at": updated}


def status(db_path) -> dict[str, Any]:
    """GET /api/v1/sync/rsync: each mirror's files, bytes and newest change (counted at most once a minute), so a computer can
    tell how much a run should bring and stop before deleting far more than that."""
    modules = write_modules(db_path)
    out = {}
    for name, path in modules.items():
        seen = _sizes.get(path)
        if seen is None or time.monotonic() - seen[0] > SIZE_SECONDS:
            seen = (time.monotonic(), _size(Path(path)))
            _sizes[path] = seen
        out[name] = seen[1]
    return {"modules": out, "reachable_port": PORT}
