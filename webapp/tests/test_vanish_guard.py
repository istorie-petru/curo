"""QA-3 (Q2 Never lose data): a music or film folder that is briefly empty keeps its index, and the bell says so."""

import shutil

from src import db
from src.plugins.curosound import music
from src.plugins.curotrack import video
from tests.test_alpha import client  # noqa: F401


def _songs(root, n):
    for i in range(n):
        (root / "Band" / "Record").mkdir(parents=True, exist_ok=True)
        (root / "Band" / "Record" / f"{i:02}.mp3").write_bytes(b"x" * (100 + i))


def _bell(conn):
    return [r["title"] for r in conn.execute("SELECT title FROM notifications WHERE key LIKE 'vanish:%'")]


def test_an_empty_music_folder_keeps_every_row_and_a_refill_loses_nothing(tmp_path):
    root = tmp_path / "Music"
    _songs(root, 12)
    with db.connect(tmp_path / "t.db") as conn:
        music.scan(conn, root, lambda path: {"title": path.stem})
        conn.execute("UPDATE music_tracks SET added_at = '2020-01-01T00:00:00+00:00'")
        conn.commit()
        before = {r["path"]: r["added_at"] for r in conn.execute("SELECT path, added_at FROM music_tracks")}
        shutil.rmtree(root / "Band")  # a disk not mounted yet
        got = music.scan(conn, root, lambda path: {"title": path.stem})
        assert got["removed"] == 0 and got["kept"] == 12
        assert _bell(conn) == ["Music: most files are missing, so nothing was removed"]
        _songs(root, 12)  # the disk is back
        assert music.scan(conn, root, lambda path: {"title": path.stem})["added"] == 0
        assert {r["path"]: r["added_at"] for r in conn.execute("SELECT path, added_at FROM music_tracks")} == before
        # a few files really gone are still removed
        for i in range(3):
            (root / "Band" / "Record" / f"{i:02}.mp3").unlink()
        got = music.scan(conn, root, lambda path: {"title": path.stem})
        assert got["removed"] == 3 and "kept" not in got


def test_a_small_music_folder_is_cleaned_as_before(tmp_path):
    root = tmp_path / "Music"
    _songs(root, 4)
    with db.connect(tmp_path / "t.db") as conn:
        music.scan(conn, root, lambda path: {"title": path.stem})
        shutil.rmtree(root / "Band")
        assert music.scan(conn, root, lambda path: {"title": path.stem})["removed"] == 4
        assert _bell(conn) == []


def test_an_empty_film_folder_keeps_its_rows(client):  # noqa: F811
    with db.connect(client.db) as conn:
        films = video.folder(conn)
        films.mkdir(parents=True, exist_ok=True)
        names = [f"Film {i} ({2000 + i}).mp4" for i in range(10)]
        for name in names:
            (films / name).write_bytes(b"x")
        video.scan(conn)
        for name in names:
            (films / name).unlink()
        video.scan(conn)
        assert conn.execute("SELECT COUNT(*) FROM video_files").fetchone()[0] == 10
        assert _bell(conn) == ["Films: most files are missing, so nothing was removed"]
        for name in names:
            (films / name).write_bytes(b"x")
        video.scan(conn)
        assert conn.execute("SELECT COUNT(*) FROM video_files").fetchone()[0] == 10
