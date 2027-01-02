"""Pre-migration copies beyond the newest few are gzipped, and safety copies older than 90 days go (QA-3)."""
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




def test_safety_copies_are_kept_90_days_and_the_newest_always(tmp_path):
    """QA-3: the copies taken before a migration, a plugin move or a revert do not pile up forever."""
    import os
    import time

    from src import migrations

    now = time.time()
    (tmp_path / "plugins" / "curonotes").mkdir(parents=True)
    names = {"curo.sqlite.before-migration-0194-20260101-000000.gz": 200, "curo.sqlite.before-plugin-move-20260102-000000": 150,
             "curo.sqlite.before-migration-0195-20270101-000000": 5, "plugins/curonotes/curonotes.sqlite.before-plugin-move-20260102-000000": 150,
             "plugins/curonotes/curonotes.sqlite.before-curonotes-revert-20250101-000000": 400, "curo.sqlite": 400}
    for name, days in names.items():
        path = tmp_path / name
        path.write_bytes(b"x")
        os.utime(path, (now - days * 86400, now - days * 86400))
    gone = {p.relative_to(tmp_path).as_posix() for p in migrations.prune_safety_copies(tmp_path, now)}
    assert gone == {"curo.sqlite.before-migration-0194-20260101-000000.gz", "curo.sqlite.before-plugin-move-20260102-000000",
                    "plugins/curonotes/curonotes.sqlite.before-curonotes-revert-20250101-000000"}
    assert (tmp_path / "curo.sqlite").exists() and (tmp_path / "plugins/curonotes/curonotes.sqlite.before-plugin-move-20260102-000000").exists()


def test_a_fresh_install_makes_no_safety_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_DB_PATH", str(tmp_path / "curo.sqlite"))
    monkeypatch.setenv("CC_SKIP_AUTH", "1")
    from fastapi.testclient import TestClient

    from src.main import create_app

    with TestClient(create_app()):
        pass
    assert [p.name for p in tmp_path.rglob("*.before-*")] == []
