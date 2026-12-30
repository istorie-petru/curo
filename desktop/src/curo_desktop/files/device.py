"""This computer's device key and the sealed sync calls (canon 5.1, FS-8).

At pairing (only at home, with a code from the server's Settings page and the account password) the computer makes its own
Ed25519 key and sends only the public half. Every later sync call is signed over a fresh challenge, so no bearer token exists
for folder sync. The private key never leaves this computer:

1. sealed with systemd-creds in the user's own scope (`--user`: the TPM2 where there is one, with the host key), so reading it
   back never asks polkit for a password (István, 2026-12-27: a system-scoped seal asked for his password at every sync round);
2. else in the login keyring (secret-tool);
3. else a 0600 file in Curo's config folder.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import urllib.parse
from typing import Any

from .. import paths
from ..api.transport import Transport

ATTRS = ["application", "curo", "kind", "device-key"]
# Read once per run: every sync round signs with it, and the seal is not opened again each time.
_cached: bytes | None = None
CREDS = ["systemd-creds", "--user", "--no-ask-password"]


def _tpm_file():
    return paths.config_dir() / "device-key.cred"


def _plain_file():
    return paths.config_dir() / "device-key"


def _run(cmd: list[str], data: bytes | None = None) -> bytes | None:
    try:
        done = subprocess.run(cmd, input=data, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _tpm_ok() -> bool:
    return bool(shutil.which("systemd-creds")) and not os.environ.get("CURO_NO_TPM") and _run(["systemd-analyze", "has-tpm2", "--quiet"]) is not None


def _store(raw: bytes) -> str:
    """Keeps the private key; answers where (tpm2, keyring or file)."""
    secret = base64.b64encode(raw)
    if _tpm_ok() and _run([*CREDS, "encrypt", "--name=curo-device", "-", str(_tpm_file())], secret) is not None:
        return "tpm2"
    if shutil.which("secret-tool") and not os.environ.get("CURO_NO_KEYRING"):
        if _run(["secret-tool", "store", "--label=Curodesk device key", *ATTRS], secret) is not None:
            return "keyring"
    path = _plain_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(secret)
    return "file"


def _load() -> bytes | None:
    global _cached
    if _cached is None:
        _cached = _read()
    return _cached


def _read() -> bytes | None:
    if _tpm_file().exists():
        out = _run([*CREDS, "decrypt", "--name=curo-device", str(_tpm_file()), "-"])
        if out:
            return base64.b64decode(out.strip())
    if shutil.which("secret-tool") and not os.environ.get("CURO_NO_KEYRING"):
        out = _run(["secret-tool", "lookup", *ATTRS])
        if out:
            return base64.b64decode(out.strip())
    if _plain_file().exists():
        return base64.b64decode(_plain_file().read_bytes().strip())
    return None


def reseal() -> str:
    """Moves a key sealed in the system's scope (Curo before 27 Dec 2026) into the user's own, so it is never asked again.
    Opening the old seal asks the password this one time, in a terminal the person ran it from. Answers what happened."""
    global _cached
    if not _tpm_file().exists():
        return "nothing to move: no sealed key here"
    if _run([*CREDS, "decrypt", "--name=curo-device", str(_tpm_file()), "-"]):
        return "already in your own seal"
    try:  # the old seal: polkit asks the password here, once
        done = subprocess.run(["systemd-creds", "decrypt", "--name=curo-device", str(_tpm_file()), "-"], capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return "could not open the old seal"
    if done.returncode != 0 or not done.stdout.strip():
        return "could not open the old seal (wrong password?); `curo pair` at home makes a new key"
    raw = base64.b64decode(done.stdout.strip())
    _tpm_file().unlink(missing_ok=True)
    _cached = None
    where = _store(raw)
    _cached = raw
    return f"moved into your own seal ({where}); it will not ask again"


def forget() -> None:
    global _cached
    _cached = None
    _tpm_file().unlink(missing_ok=True)
    _plain_file().unlink(missing_ok=True)
    if shutil.which("secret-tool"):
        _run(["secret-tool", "clear", *ATTRS])


def new_key() -> tuple[Any, str, str]:
    """Makes a fresh key: (private key, public key in base64, where it is kept)."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

    global _cached
    forget()
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    where = _store(raw)
    _cached = raw
    return key, base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode(), where


def key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    raw = _load()
    return Ed25519PrivateKey.from_private_bytes(raw) if raw else None


class Sealed:
    """The sync calls, signed with this computer's key. `computer_id` comes from pairing."""

    def __init__(self, server: str, computer_id: str, private_key=None, timeout: float = 30):
        self.t = Transport(server, "", timeout)
        self.computer_id = computer_id
        self.key = private_key or key()
        if self.key is None:
            if _tpm_file().exists():
                raise PermissionError("This computer's device key is in the old system seal: run `curo reseal` once in a terminal")
            raise PermissionError("This computer's device key is missing: connect again at home (curo pair)")

    def signed_headers(self, method: str, signed_path: str, raw: bytes = b"") -> dict[str, str]:
        """The three headers that prove this computer sent the call: a fresh challenge, signed with its key."""
        nonce = self.t.request("GET", "/api/v1/sync/challenge", headers={"X-Curodav-Computer": self.computer_id})["challenge"]
        message = "\n".join([nonce, method.upper(), signed_path, hashlib.sha256(raw).hexdigest()]).encode()
        return {"X-Curodav-Computer": self.computer_id, "X-Curodav-Challenge": nonce,
                "X-Curodav-Signature": base64.b64encode(self.key.sign(message)).decode()}

    def call(self, method: str, path: str, body: Any = None, query: dict[str, Any] | None = None) -> Any:
        full = "/api/v1/sync" + path
        signed_path = self.t.url(full, query)[len(self.t.server):]  # path and query exactly as sent
        raw = json.dumps(body).encode() if body is not None else b""
        headers = self.signed_headers(method, signed_path, raw)
        if body is not None:
            headers["Content-Type"] = "application/json"
        return self.t.request(method, full, query, raw=raw if body is not None else None, headers=headers)

    def status(self) -> dict:
        return self.call("GET", "")

    def start(self) -> dict:
        return self.call("POST", "/start", {})

    def share(self, kind: str, device_id: str) -> dict:
        return self.call("POST", "/share", {"kind": kind, "device_id": device_id})

    def volumes(self) -> list[dict]:
        """The server's volumes: this computer's, and those made elsewhere it may join (FS-15)."""
        return (self.call("GET", "/volumes") or {}).get("items", [])

    def rename_volume(self, folder_id: str, name: str) -> dict:
        return self.call("POST", f"/volumes/{folder_id}/rename", {"name": name})

    def join_volume(self, folder_id: str, device_id: str) -> dict:
        return self.call("POST", f"/volumes/{folder_id}/join", {"device_id": device_id})

    def trips(self) -> list[dict]:
        return self.call("GET", "/trips")["items"]

    def answer_trip(self, folder_id: str, answer: str) -> str:
        return self.call("POST", f"/trips/{urllib.parse.quote(folder_id, safe='')}/{answer}", {})["said"]

    def expect(self, folder_id: str, deleted: list[str], rewritten: list[str]) -> int:
        """Tells the server's fuse this batch was already asked about here (so it doesn't ask again)."""
        return self.call("POST", "/expect", {"folder_id": folder_id, "deleted": deleted, "rewritten": rewritten})["expected"]

    def bin(self, folder_id: str) -> list[dict]:
        return self.call("GET", "/bin", query={"folder_id": folder_id})["items"]


def pair(server: str, code: str, password: str, name: str, syncthing_id: str, folders: list[str]) -> tuple[dict, str]:
    """Pairs this computer in person. Answers the server's reply and where the key is kept."""
    private, public, where = new_key()
    answer = Transport(server, "", 30).request("POST", "/api/v1/sync/pair", body={
        "code": code, "password": password, "name": name, "public_key": public, "syncthing_id": syncthing_id, "folders": folders})
    return answer, where
