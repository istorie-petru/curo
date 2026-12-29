"""Picture requests borrow one of a few kept connections (db.kept) instead of opening one with every plugin database each time."""

import shutil

from src import db


def test_a_kept_connection_is_lent_again_and_sees_what_others_wrote(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.commit()
    with db.kept(path) as first:
        assert first.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 0
        first._memo = (first.total_changes, {("k",): "old"})
    with db.connect(path, reuse_schema=True) as other:
        other.execute("INSERT INTO t VALUES ('new')")
        other.commit()
    with db.kept(path) as again:
        assert again is first  # the same connection, lent again
        assert again.execute("SELECT v FROM t").fetchone()[0] == "new"
        assert not hasattr(again, "_memo")  # another connection wrote: what it remembered is gone


def test_a_kept_connection_comes_back_with_nothing_open(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.commit()
    with db.kept(path) as conn:
        conn.execute("INSERT INTO t VALUES ('half')")  # a request that stopped before its commit
    with db.kept(path) as conn:
        assert not conn.in_transaction and conn.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 0


def test_a_replaced_database_is_never_read_through_an_old_connection(tmp_path):
    path = tmp_path / "curo.sqlite"
    with db.connect(path) as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("INSERT INTO t VALUES ('before')")
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    with db.kept(path) as first:
        assert first.execute("SELECT v FROM t").fetchone()[0] == "before"
    restored = tmp_path / "restored.sqlite"
    with db.connect(restored) as conn:
        conn.execute("CREATE TABLE t (v TEXT)")
        conn.execute("INSERT INTO t VALUES ('restored')")
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for suffix in ("-wal", "-shm"):
        (tmp_path / f"curo.sqlite{suffix}").unlink(missing_ok=True)
    shutil.move(restored, path)  # a restore puts a new file in its place
    with db.kept(path) as again:
        assert again is not first
        assert again.execute("SELECT v FROM t").fetchone()[0] == "restored"
