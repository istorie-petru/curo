"""Pre-migration copies beyond the newest few are gzipped, never deleted."""
import os

from src import migrations


def test_older_copies_are_compressed(tmp_path):
    db = tmp_path / "cache.sqlite"
    db.write_bytes(b"x" * 100)
    for i in range(5):
        copy = tmp_path / f"cache.sqlite.before-migration-{i:04d}-20260101-00000{i}"
        copy.write_bytes(b"y" * 100)
        os.utime(copy, (1000 + i, 1000 + i))
    packed = migrations.compress_old_backups(db, keep=3)
    assert len(packed) == 2
    assert len(list(tmp_path.glob("*.before-migration-*.gz"))) == 2
    assert len([p for p in tmp_path.glob("*.before-migration-*") if p.suffix != ".gz"]) == 3


