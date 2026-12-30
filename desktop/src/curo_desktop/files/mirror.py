"""Music, Books and Films come down by rsync at home (István, 2026-12-27: "Rsync yes, especially for anything that is one
way"; Syncthing stays for the two-way volumes). Away from home they are not copied: the apps stream them.

The server runs a dedicated sshd (port 2222, user curo-mirror, no shell) whose forced command maps a module (music, books,
films) to its folder and serves it read-only with rrsync. This computer has its own ed25519 key for it, sealed like the
device key (systemd-creds --user, never asking polkit) and opened into $XDG_RUNTIME_DIR only for a run. The server's host
key is pinned by the fingerprint the server gave at pairing, in Curo's own known_hosts. ssh runs with BatchMode, so it never
asks anything: a run that can't go on fails and says why.

Every run looks first (a dry run with --delete): it stops and asks when it would remove 2% or more of the files or bytes
and at least 20 files, or 1 GB or more in any case, and always when the server's folder looks empty. Exit 77 from the
server ("curo: module unavailable") is a hard stop, never a delete. The real run then shows bytes done of bytes in all.
"""

from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .. import paths

KINDS = {"music": "music", "calibre": "books", "videos": "films"}  # this computer's kind -> the server's module
UNAVAILABLE = 77
Progress = Callable[[int, int, str], None]


class MirrorError(RuntimeError):
    pass


class NoEntry(MirrorError):
    """ssh itself failed (rsync's exit 255): the server didn't take this computer's key, or showed another host key than
    the pinned one. Both happen after a server is set up anew; mirrors_run makes a new key and pins again, once."""


SSH_FAILED = 255


class Held(MirrorError):
    """The run would remove too much (or the server's side looks empty): nothing was changed, the person decides."""

    def __init__(self, reason: str, gone: list[str]):
        super().__init__(reason)
        self.gone = gone


def _key_cred() -> Path:
    return paths.config_dir() / "mirror-key.cred"


def _key_plain() -> Path:
    return paths.config_dir() / "mirror-key"


def known_hosts() -> Path:
    return paths.config_dir() / "mirror-known-hosts"


def _run(cmd: list[str], data: bytes | None = None, timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, input=data, capture_output=True, timeout=timeout)


# the key --------------------------------------------------------------------------------------------------------------

def new_key() -> str:
    """Makes this computer's mirror key; answers its public half (one line, for the server's authorized_keys)."""
    with tempfile.TemporaryDirectory(prefix="curo-mirror-") as tmp:
        k = Path(tmp) / "k"
        done = _run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "curo-mirror", "-f", str(k)])
        if done.returncode != 0:
            raise MirrorError("ssh-keygen could not make a key: " + done.stderr.decode(errors="replace").strip())
        private, public = k.read_bytes(), (Path(tmp) / "k.pub").read_text().strip()
    _keep(private)
    return public


def _keep(private: bytes) -> str:
    _key_cred().unlink(missing_ok=True)
    _key_plain().unlink(missing_ok=True)
    paths.config_dir().mkdir(parents=True, exist_ok=True)
    if shutil.which("systemd-creds") and not os.environ.get("CURO_NO_TPM"):
        done = _run(["systemd-creds", "--user", "--no-ask-password", "encrypt", "--name=curo-mirror", "-", str(_key_cred())],
                    base64.b64encode(private))
        if done.returncode == 0:
            return "sealed"
    fd = os.open(_key_plain(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(private)
    return "file"


def has_key() -> bool:
    return _key_cred().exists() or _key_plain().exists()


def forget() -> None:
    _key_cred().unlink(missing_ok=True)
    _key_plain().unlink(missing_ok=True)
    known_hosts().unlink(missing_ok=True)


class OpenKey:
    """The private key as a 0600 file for one run, in $XDG_RUNTIME_DIR (memory, gone at logout), removed after."""

    def __enter__(self) -> Path:
        if _key_plain().exists():
            self.path, self.temp = _key_plain(), False
            return self.path
        if not _key_cred().exists():
            raise MirrorError("This computer has no mirror key yet; it is made at the next round at home")
        done = _run(["systemd-creds", "--user", "--no-ask-password", "decrypt", "--name=curo-mirror", str(_key_cred()), "-"])
        if done.returncode != 0:
            raise MirrorError("The mirror key could not be opened")
        base = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()) / "curo"
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix="mirror-", dir=base)
        with os.fdopen(fd, "wb") as f:
            f.write(base64.b64decode(done.stdout.strip()))
        os.chmod(name, 0o600)
        self.path, self.temp = Path(name), True
        return self.path

    def __exit__(self, *_exc) -> None:
        if self.temp:
            self.path.unlink(missing_ok=True)


# the server's host key ------------------------------------------------------------------------------------------------

def pin_host(host: str, port: int, fingerprint: str) -> None:
    """Writes the server's host key into Curo's own known_hosts, once it matches the fingerprint from pairing."""
    scan = _run(["ssh-keyscan", "-p", str(port), "-t", "ed25519,ecdsa,rsa", host], timeout=10)
    lines = [ln for ln in scan.stdout.decode(errors="replace").splitlines() if ln and not ln.startswith("#")]
    for line in lines:
        _name, kind, key = line.split(None, 2)
        got = _run(["ssh-keygen", "-l", "-E", "sha256", "-f", "-"], f"curo {kind} {key}\n".encode())
        if got.returncode == 0 and fingerprint in got.stdout.decode():
            known_hosts().parent.mkdir(parents=True, exist_ok=True)
            known_hosts().write_text(f"curo {kind} {key}\n")
            return
    raise MirrorError(f"The server at {host}:{port} did not show the host key it gave at pairing; nothing was copied")


def ssh_command(key: Path, port: int) -> str:
    return " ".join(["ssh", "-p", str(int(port)), "-i", _q(str(key)), "-o", "HostKeyAlias=curo", "-o", "BatchMode=yes",
                     "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=" + _q(str(known_hosts())),
                     "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=10"])


def _q(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"


# a run ----------------------------------------------------------------------------------------------------------------

@dataclass
class Look:
    """What a run would do, from the dry run."""
    gone: list[str] = field(default_factory=list)
    gone_bytes: int = 0
    coming: int = 0
    total_files: int = 0
    total_bytes: int = 0
    coming_bytes: int = 0


def _base(rs: dict[str, Any], kind: str, local: Path, key: Path) -> list[str]:
    name = KINDS.get(kind, kind)
    mods = rs.get("modules") or {}
    module = (mods.get(name) if isinstance(mods, dict) else None) or name  # the server sends a list of names, or a name map
    return ["rsync", "-a", "--delete", "--partial-dir=.curo-partial", "--exclude=.curo-partial", "-e", ssh_command(key, rs.get("port", 2222)),
            f"{rs.get('user', 'curo-mirror')}@{rs['host']}:{module.strip('/')}/", str(local).rstrip("/") + "/"]


def look(rs: dict[str, Any], kind: str, local: Path, key: Path, run=_run) -> Look:
    cmd = _base(rs, kind, local, key)
    done = run(cmd[:1] + ["--dry-run", "--itemize-changes", "--stats"] + cmd[1:], timeout=600)
    _refused(done)
    out = Look()
    for line in done.stdout.decode(errors="replace").splitlines():
        if line.startswith("*deleting "):
            name = line[len("*deleting "):].strip()
            out.gone.append(name)
            p = local / name
            if p.is_file():
                out.gone_bytes += p.stat().st_size
        elif line[:2] in (">f", "cf"):
            out.coming += 1
        elif m := re.match(r"Number of files: ([\d,.]+)(?: \(reg: ([\d,.]+))?", line):
            out.total_files = int(re.sub(r"\D", "", m.group(2) or m.group(1)))
        elif m := re.match(r"Total file size: ([\d,.]+)", line):
            out.total_bytes = int(re.sub(r"\D", "", m.group(1)))
        elif m := re.match(r"Total transferred file size: ([\d,.]+)", line):
            out.coming_bytes = int(re.sub(r"\D", "", m.group(1)))
    return out


def _refused(done: subprocess.CompletedProcess) -> None:
    if done.returncode == UNAVAILABLE or b"curo: module unavailable" in done.stderr:
        raise Held("The server's folder is missing or empty, so nothing was changed here", [])
    if done.returncode == SSH_FAILED:
        raise NoEntry("The server didn't let this computer in (its key or the server's host key changed)")
    if done.returncode not in (0, 24):  # 24: some files vanished on the server while it ran, which is fine
        tail = done.stderr.decode(errors="replace").strip().splitlines()[-1:] or [f"exit {done.returncode}"]
        said = re.sub(r"\[\w+\]\s*", "", re.sub(r"^rsync( error)?:\s*", "", tail[0]))  # rsync names itself and its part
        raise MirrorError("rsync: " + said)


def fuse(local: Path, seen: Look) -> str | None:
    """Why a run must wait for a yes, or None. 2% of files or bytes and 20 files, or 1 GB in any case; an empty server."""
    files_here = sum(1 for _ in local.rglob("*") if _.is_file()) if local.exists() else 0
    bytes_here = sum(p.stat().st_size for p in local.rglob("*") if p.is_file()) if local.exists() else 0
    if files_here and seen.total_files == 0:
        return "The server's folder looks empty"
    n, b = len(seen.gone), seen.gone_bytes
    if b >= 1 << 30:
        return f"It would remove {n} files ({b / (1 << 30):.1f} GB) here"
    if n >= 20 and (n >= 0.02 * max(files_here, 1) or b >= 0.02 * max(bytes_here, 1)):
        return f"It would remove {n} of {files_here} files here"
    return None


def pull(rs: dict[str, Any], kind: str, local: Path, progress: Progress | None = None, allow_removals: bool = False,
         run=_run, stream=None) -> dict[str, Any]:
    """One run for one kind: look, hold if the fuse says so, then copy with a byte count. Answers what it did."""
    local.mkdir(parents=True, exist_ok=True)
    with OpenKey() as key:
        seen = look(rs, kind, local, key, run)
        reason = fuse(local, seen)
        if reason and not allow_removals:
            raise Held(reason, seen.gone)
        if not seen.gone and not seen.coming:
            return {"kind": kind, "copied": 0, "removed": 0, "bytes": seen.total_bytes}
        cmd = _base(rs, kind, local, key)
        # --outbuf=N: rsync's progress lines end in \r, so through a pipe they would wait in its buffer for minutes and the
        # row would stand at 0% while the files arrive (István, 2026-12-29)
        (stream or _stream)(cmd[:1] + ["--info=progress2", "--no-inc-recursive", "--outbuf=N"] + cmd[1:], seen.coming_bytes, progress)
    return {"kind": kind, "copied": seen.coming, "removed": len(seen.gone), "bytes": seen.coming_bytes}


def _stream(cmd: list[str], total: int, progress: Progress | None) -> None:
    """Runs rsync and turns its progress2 lines ("  1,234,567  12%  ...") into bytes done of bytes in all."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    buf = b""
    assert proc.stdout is not None
    while chunk := proc.stdout.read(4096):
        buf += chunk
        *lines, buf = re.split(rb"[\r\n]", buf)
        for line in lines:
            m = re.match(rb"\s*([\d,.]+)\s+(\d+)%", line)
            if m and progress:
                done = int(re.sub(rb"\D", b"", m.group(1)))
                progress(done, max(total, done), "")
    err = proc.stderr.read() if proc.stderr else b""
    proc.wait()
    _refused(subprocess.CompletedProcess(cmd, proc.returncode, b"", err))
