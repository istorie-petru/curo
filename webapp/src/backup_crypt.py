"""Encrypted database backups (BK-1, Curo 7): the copies in <backup_dir>/snapshots are encrypted with the backup password.

- The password is the one the differences-only backups use (restic_backup.SECRET in secrets.json, beside the data and never in a
  backup). A server without restic gets one all the same, the first time a backup is made (`ensure_password`). Settings shows it
  after the account's password and the bell reminds weekly until it is written down: without it a backup cannot be opened.
- A file is the gzip of the database, encrypted: MAGIC, a random salt and nonce prefix, then records of at most CHUNK bytes, each
  AES-256-GCM with the key scrypt makes from the password and the salt. The last record is marked, so a cut file is refused.
- The name stays `curo-<when>-<kind>.sqlite.gz` (`curodav-` before Curo 7): the tiers, the fingerprints, the second disk and
  Settings go by names.
  `is_encrypted` tells the two apart; an older plain copy is still read, and `encrypt_plain` encrypts those once, a copy
  checked against the original before it takes its place.
- A wrong or missing password fails with WrongPassword, a message that says what to do, never a half restored database.
"""

from __future__ import annotations

import hashlib
import io
import os
import struct
from pathlib import Path
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .log import get_logger

logger = get_logger(__name__)

MAGIC = b"CUROBAK1"
CHUNK = 1 << 20
_HEADER = len(MAGIC) + 16 + 8
_KEYS: dict[tuple[str, bytes], bytes] = {}  # scrypt takes a tenth of a second: a backup opened twice derives its key once
_PLACES: dict[Path, Path] = {}  # backup folder -> the database whose secrets.json holds the password


class WrongPassword(Exception):
    """The backup password is missing or does not open this backup."""


def remember(backup_dir: Path, db_path: Path) -> None:
    """Where the password of the backups in `backup_dir` is kept (called where the app starts and where backups are made)."""
    _PLACES[Path(backup_dir).resolve()] = Path(db_path)


def password_for(backup_dir: Path) -> str:
    from . import restic_backup

    db_path = _PLACES.get(Path(backup_dir).resolve())
    return restic_backup.password(db_path) if db_path else ""


def is_encrypted(path: Path) -> bool:
    with open(path, "rb") as f:
        return f.read(len(MAGIC)) == MAGIC


def _key(password: str, salt: bytes) -> bytes:
    found = _KEYS.get((password, salt))
    if found is None:
        found = _KEYS[(password, salt)] = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(password.encode("utf-8"))
        if len(_KEYS) > 64:
            _KEYS.pop(next(iter(_KEYS)))
    return found


def encrypt(source: Path, target: Path, password: str) -> None:
    """Writes `source` encrypted into `target` (owner-only)."""
    if not password:
        raise WrongPassword("There is no backup password to encrypt with")
    salt, prefix = os.urandom(16), os.urandom(8)
    header = MAGIC + salt + prefix
    box = AESGCM(_key(password, salt))
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with open(source, "rb") as fin, os.fdopen(fd, "wb") as fout:
        fout.write(header)
        n, piece = 0, fin.read(CHUNK)
        while True:
            after = fin.read(CHUNK) if piece else b""
            last = not after
            sealed = box.encrypt(prefix + struct.pack(">I", n), piece, header + (b"\x01" if last else b"\x00"))
            fout.write(struct.pack(">I", len(sealed)) + sealed)
            if last:
                break
            n, piece = n + 1, after
        fout.flush()
        os.fsync(fout.fileno())


class _Decrypting(io.RawIOBase):
    """The plain bytes of an encrypted file, read as a stream (gzip reads from it)."""

    def __init__(self, f: BinaryIO, password: str):
        header = f.read(_HEADER)
        if len(header) != _HEADER or not header.startswith(MAGIC):
            raise WrongPassword("This is not an encrypted Curodesk backup")
        if not password:
            raise WrongPassword(_NO_PASSWORD)
        self._f, self._header, self._prefix = f, header, header[-8:]
        self._box = AESGCM(_key(password, header[len(MAGIC):len(MAGIC) + 16]))
        self._n, self._buf, self._done = 0, b"", False
        self._next()  # a wrong password fails here, on opening, not half way through a restore

    def _next(self) -> None:
        size = self._f.read(4)
        if len(size) != 4:
            raise WrongPassword("The backup is cut short")
        sealed = self._f.read(struct.unpack(">I", size)[0])
        nonce = self._prefix + struct.pack(">I", self._n)
        for last in (False, True):
            try:
                self._buf = self._box.decrypt(nonce, sealed, self._header + (b"\x01" if last else b"\x00"))
            except InvalidTag:
                continue
            self._done, self._n = last, self._n + 1
            return
        raise WrongPassword(_WRONG if self._n == 0 else "The backup is damaged")

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while not self._buf and not self._done:
            self._next()
        n = min(len(b), len(self._buf))
        b[:n] = self._buf[:n]
        self._buf = self._buf[n:]
        return n

    def close(self) -> None:
        if f := getattr(self, "_f", None):  # not set when opening refused the file
            f.close()
        super().close()


_NO_PASSWORD = ("The backups are encrypted and this server has no backup password. Put the one you wrote down back with "
                "sudo curo-ctl backup setup --existing")
_WRONG = ("The backup password does not open this backup. Put the one you wrote down back with sudo curo-ctl backup setup --existing")


def open_plain(path: Path, password: str) -> BinaryIO:
    """The gzip bytes of a backup: decrypted when it is encrypted, the file itself when it is an older plain copy."""
    f = open(path, "rb")
    if f.read(len(MAGIC)) != MAGIC:
        f.seek(0)
        return f
    f.seek(0)
    try:
        return io.BufferedReader(_Decrypting(f, password), CHUNK)
    except BaseException:
        f.close()
        raise


def _copies(folder: Path) -> list[Path]:
    from .auto_backups import copies  # auto_backups imports this module

    return copies(folder)


def check_password(backup_dir: Path, password: str) -> bool:
    """Whether `password` opens the newest encrypted backup in `backup_dir` (True when there is none to try)."""
    folder = Path(backup_dir) / "snapshots"
    found = sorted((p for p in _copies(folder) if is_encrypted(p)), key=lambda p: p.stat().st_mtime, reverse=True) \
        if folder.is_dir() else []
    if not found:
        return True
    try:
        open_plain(found[0], password).close()
    except WrongPassword:
        return False
    return True


def _digest(stream: BinaryIO) -> str:
    h = hashlib.sha256()
    for piece in iter(lambda: stream.read(CHUNK), b""):
        h.update(piece)
    return h.hexdigest()


def encrypt_plain(folder: Path, password: str) -> int:
    """Encrypts the plain copies left in `folder` from before BK-1, each checked (decrypted and compared) before it takes the
    plain one's place under the same name; returns how many. A copy that fails its check is left plain and logged."""
    if not password or not Path(folder).is_dir():
        return 0
    done = 0
    for path in sorted(_copies(folder)):
        try:
            if is_encrypted(path):
                continue
            part = path.with_name(path.name + ".enc.part")
            encrypt(path, part, password)
            with open(path, "rb") as a, open_plain(part, password) as b:
                same = _digest(a) == _digest(b)
            if not same:
                part.unlink(missing_ok=True)
                logger.error("Encrypting the backup %s did not give the same copy back; it stays as it was", path.name)
                continue
            stat = path.stat()
            part.replace(path)
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # its age still says when it was made
            done += 1
        except (OSError, WrongPassword):
            logger.exception("Encrypting the backup %s failed; it stays as it was", path.name)
    return done
