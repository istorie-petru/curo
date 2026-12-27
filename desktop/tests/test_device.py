import base64
import hashlib
import json
import os
import stat

from curo_desktop.files import device


def test_key_is_made_kept_privately_and_signs_what_the_server_checks(home, monkeypatch):
    monkeypatch.setenv("CURO_NO_TPM", "1")
    private, public, where = device.new_key()
    assert where == "file"
    assert stat.S_IMODE(os.stat(device._plain_file()).st_mode) == 0o600
    assert device.key().public_key().public_bytes_raw() == base64.b64decode(public)

    sent = {}

    class FakeTransport:
        def request(self, method, path, query=None, body=None, headers=None, raw=None):
            if path.endswith("/challenge"):
                return {"challenge": "n1"}
            sent.update(method=method, path=path, headers=headers, raw=raw)
            return {"folder_id": "curodav-music", "items": []}

    s = device.Sealed("http://x", "pc-1", private)
    FakeTransport.server = "http://x"
    FakeTransport.url = lambda self, p, q=None: "http://x" + p
    s.t = FakeTransport()
    s.share("music", "DEV")
    raw = json.dumps({"kind": "music", "device_id": "DEV"}).encode()
    message = "\n".join(["n1", "POST", "/api/v1/sync/share", hashlib.sha256(raw).hexdigest()]).encode()
    private.public_key().verify(base64.b64decode(sent["headers"]["X-Curodav-Signature"]), message)  # raises if wrong
    assert sent["raw"] == raw and "Authorization" not in sent["headers"]
    s.t = type("T", (FakeTransport,), {"server": "http://x", "url": lambda self, p, q=None: "http://x" + p + ("?folder_id=" + q["folder_id"] if q else "")})()
    s.bin("curodav-notes")
    message = "\n".join(["n1", "GET", "/api/v1/sync/bin?folder_id=curodav-notes", hashlib.sha256(b"").hexdigest()]).encode()
    private.public_key().verify(base64.b64decode(sent["headers"]["X-Curodav-Signature"]), message)
    device.forget()
    assert device.key() is None


def test_key_is_read_once_per_run_and_sealed_in_the_users_own_scope(home, monkeypatch):
    # István, 2026-12-27: a system-scoped seal asked polkit for his password at every sync round.
    calls = []
    store = {}

    def fake_run(cmd, data=None):
        calls.append(cmd)
        if cmd[:1] == ["systemd-analyze"]:
            return b""
        if "encrypt" in cmd:
            store["sealed"] = data
            device._tpm_file().parent.mkdir(parents=True, exist_ok=True)
            device._tpm_file().write_bytes(b"sealed")
            return b""
        if "decrypt" in cmd:
            return store.get("sealed")
        return None

    monkeypatch.delenv("CURO_NO_TPM", raising=False)
    monkeypatch.setattr(device.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(device, "_run", fake_run)
    private, public, where = device.new_key()
    assert where == "tpm2"
    device._cached = None  # a new run
    for _ in range(5):
        assert device.key().public_key().public_bytes_raw() == base64.b64decode(public)
    creds = [c for c in calls if c[0] == "systemd-creds"]
    assert all(c[1:3] == ["--user", "--no-ask-password"] for c in creds)
    assert sum("decrypt" in c for c in creds) == 1
