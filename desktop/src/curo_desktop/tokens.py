"""The server token. Kept in the GNOME keyring through libsecret's `secret-tool` when it is there; otherwise in a file only the
user can read (a headless machine, a server, a container). Never in config.json, never in logs."""

from __future__ import annotations

import os
import shutil
import subprocess

from . import paths

_ATTRS = ["application", "curo", "kind", "token"]


def _file():
    return paths.config_dir() / "token"


def _keyring() -> str | None:
    if os.environ.get("CURO_NO_KEYRING") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return None
    return shutil.which("secret-tool")


def store(token: str, server: str) -> str:
    """Saves the token; answers where it went ("keyring" or "file")."""
    tool = _keyring()
    if tool:
        done = subprocess.run([tool, "store", "--label", f"Curo ({server})", *_ATTRS], input=token.encode(), capture_output=True, timeout=20)
        if done.returncode == 0:
            _file().unlink(missing_ok=True)
            return "keyring"
    target = _file()
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(token)
    return "file"


def load() -> str:
    tool = _keyring()
    if tool:
        done = subprocess.run([tool, "lookup", *_ATTRS], capture_output=True, timeout=20)
        if done.returncode == 0 and done.stdout.strip():
            return done.stdout.decode().strip()
    try:
        return _file().read_text().strip()
    except OSError:
        return ""


def forget() -> None:
    tool = _keyring()
    if tool:
        subprocess.run([tool, "clear", *_ATTRS], capture_output=True, timeout=20)
    _file().unlink(missing_ok=True)
