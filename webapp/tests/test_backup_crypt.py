"""BK-1: the database backups are encrypted with the backup password; restoring keeps working, a wrong or missing password fails
with a message that says what to do, and the plain copies made before are encrypted once, each checked before it takes its place."""

from __future__ import annotations

import gzip
import shutil
import sqlite3

import pytest

from src import auto_backups, backup_crypt, db, restic_backup, secret_store


@pytest.fixture()
def paths(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_RESTIC_BIN", "")  # no restic: the copies get a password of their own all the same
    db_path, backups = tmp_path / "data" / "c.sqlite", tmp_path / "backups"
    db_path.parent.mkdir()
    with db.connect(db_path) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS probe (x TEXT)")
        conn.execute("INSERT INTO probe VALUES ('Kant')")
        conn.commit()
    return db_path, backups


def _plain_copy(db_path, backups, name="curodav-20261101-1000-morning.sqlite.gz"):
    """A backup as Curo made them before BK-1: the database, gzipped."""
    target = auto_backups.folder(backups)
    target.mkdir(parents=True, exist_ok=True)
    with open(db_path, "rb") as fin, gzip.open(target / name, "wb") as fout:
        shutil.copyfileobj(fin, fout)
    return target / name


def test_a_backup_on_disk_holds_nothing_readable(paths):
    db_path, backups = paths
    path = auto_backups.make(db_path, backups, "manual")
    raw = path.read_bytes()
    assert raw.startswith(backup_crypt.MAGIC) and b"SQLite format 3" not in raw and b"Kant" not in raw
    with pytest.raises(OSError):
        gzip.decompress(raw)
    assert restic_backup.password(db_path)  # made with the first backup, kept in secrets.json beside the data, not the backups
    assert not list(backups.rglob(secret_store.FILE_NAME))


def test_an_encrypted_backup_restores_whole_and_opens_for_one_thing(paths):
    db_path, backups = paths
    path = auto_backups.make(db_path, backups, "manual")
    with auto_backups.opened(backups, path.name) as old:
        assert old.execute("SELECT x FROM probe").fetchone()[0] == "Kant"
    with sqlite3.connect(db_path) as live:
        live.execute("UPDATE probe SET x = 'Hegel'")
    auto_backups.restore_all(db_path, backups, path.name)
    with sqlite3.connect(db_path) as live:
        assert live.execute("SELECT x FROM probe").fetchone()[0] == "Kant"


def test_a_wrong_or_missing_password_says_what_to_do(paths, tmp_path):
    db_path, backups = paths
    path = auto_backups.make(db_path, backups, "manual")
    with pytest.raises(auto_backups.BackupError, match="does not open this backup"):
        auto_backups.unpack(path, tmp_path / "x.sqlite", "not-the-password")
    with pytest.raises(auto_backups.BackupError, match="no backup password"):
        auto_backups.unpack(path, tmp_path / "x.sqlite", "")
    cut = path.with_name("cut.sqlite.gz")
    cut.write_bytes(path.read_bytes()[:-5])
    with pytest.raises(auto_backups.BackupError):
        auto_backups.unpack(cut, tmp_path / "x.sqlite", restic_backup.password(db_path))


def test_the_plain_copies_made_before_are_encrypted_once_and_still_open(paths, tmp_path):
    db_path, backups = paths
    old = _plain_copy(db_path, backups)
    mtime = old.stat().st_mtime_ns
    assert auto_backups.encrypt_old(db_path, backups) == 1
    assert backup_crypt.is_encrypted(old) and old.stat().st_mtime_ns == mtime  # same name, same age
    assert auto_backups.encrypt_old(db_path, backups) == 0  # once
    auto_backups.unpack(old, tmp_path / "back.sqlite")
    with sqlite3.connect(tmp_path / "back.sqlite") as conn:
        assert conn.execute("SELECT x FROM probe").fetchone()[0] == "Kant"


def test_the_written_down_password_is_put_back_without_restic(paths):
    db_path, backups = paths
    auto_backups.make(db_path, backups, "manual")
    kept = restic_backup.password(db_path)
    (db_path.parent / secret_store.FILE_NAME).unlink()
    with pytest.raises(restic_backup.ResticError, match="does not open"):
        restic_backup.set_up(db_path, backups, "wrong-password")
    restic_backup.set_up(db_path, backups, kept)
    assert restic_backup.password(db_path) == kept
