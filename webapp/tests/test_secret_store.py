"""secrets.json beside the database: owner-only, written whole, and safe when two requests change it at once."""

from __future__ import annotations

import stat
import threading

from src import db, secret_store


def test_keys_written_at_the_same_time_are_all_kept_and_no_write_fails(tmp_path):
    with db.connect(tmp_path / "curo.sqlite") as conn:
        failed: list[BaseException] = []

        def write(n: int) -> None:
            try:
                with db.connect(tmp_path / "curo.sqlite") as mine:
                    for i in range(20):
                        secret_store.put(mine, f"key_{n}_{i}", "x")
            except BaseException as exc:  # noqa: BLE001 - the test reports any failure
                failed.append(exc)

        threads = [threading.Thread(target=write, args=(n,)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not failed
        assert all(secret_store.get(conn, f"key_{n}_{i}") == "x" for n in range(6) for i in range(20))
    path = tmp_path / secret_store.FILE_NAME
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(tmp_path.glob(".secrets.json.*.tmp"))
