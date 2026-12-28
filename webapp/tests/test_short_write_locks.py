"""Background jobs never hold the database's write lock while they do slow work (files, tags, a folder walk): a request waiting
on that lock gets "database is locked" after five seconds (laws L2.4, R1)."""

from src import db, files_tree
from src.plugins.curotrack import video
from src.plugins.curosound import music
from tests.test_alpha import client  # noqa: F401
from tests.test_music import _folder


def test_the_music_scan_reads_no_tags_while_a_write_is_open(tmp_path):
    root = _folder(tmp_path)
    with db.connect(tmp_path / "t.db") as conn:
        music.scan(conn, root, lambda path: {"title": path.stem})
        for song in root.rglob("*.*"):
            if song.suffix in (".flac", ".mp3"):
                song.write_bytes(song.read_bytes() + b"more")  # changed: both are read and written again
        open_while_reading = []

        def read(path):
            open_while_reading.append(conn.in_transaction)
            return {"title": path.stem}

        assert music.scan(conn, root, read)["changed"] == 2
    assert open_while_reading == [False, False]


def test_the_video_scan_walks_the_folder_with_no_write_open(client, monkeypatch):  # noqa: F811
    with db.connect(client.db) as conn:
        films = video.folder(conn)
        films.mkdir(parents=True, exist_ok=True)
        for name in ("A Film (2001).mp4", "B Film (2002).mp4"):
            (films / name).write_bytes(b"x")
        video.scan(conn)
        for name in ("A Film (2001).mp4", "B Film (2002).mp4"):
            (films / name).write_bytes(b"changed")
        open_while_walking = []
        stat = type(films).stat

        def watched(self, *a, **k):
            if self.suffix == ".mp4":
                open_while_walking.append(conn.in_transaction)
            return stat(self, *a, **k)

        monkeypatch.setattr(type(films), "stat", watched)
        video.scan(conn)
        monkeypatch.undo()
        assert open_while_walking and not any(open_while_walking)
        assert conn.execute("SELECT COUNT(*) FROM video_files WHERE size = 7").fetchone()[0] == 2


def test_the_file_tree_writes_no_file_while_a_write_is_open(client, monkeypatch):  # noqa: F811
    with db.connect(client.db) as conn:
        files_tree.sync(conn)
        planned = [files_tree.Entry(f"Collections/Notes/written-{n}.txt", "test", f"u{n}", data=b"x") for n in range(3)]
        monkeypatch.setattr(files_tree, "plan", lambda c: planned)
        open_while_writing, write = [], files_tree._write

        def watched(path, data):
            open_while_writing.append(conn.in_transaction)
            write(path, data)

        monkeypatch.setattr(files_tree, "_write", watched)
        assert files_tree.sync(conn)["written"] == 3
    assert open_while_writing == [False, False, False]


def test_a_write_to_a_second_database_waits_instead_of_failing(tmp_path):
    """A request writes a plugin's database, reads Curo's own and then writes it, while another connection writes Curo's own in
    between. With a deferred transaction the other one commits first and the request is refused at once ("database is locked",
    no busy wait); with an immediate one the other waits for the request to finish."""
    import sqlite3
    import threading

    sqlite3.connect(tmp_path / "plugin.db").close()
    with db.connect(tmp_path / "t.db") as a, db.connect(tmp_path / "t.db") as b:
        for c in (a, b):
            c.execute(f"ATTACH '{tmp_path / 'plugin.db'}' AS plugin")
        a.execute("CREATE TABLE IF NOT EXISTS plugin.own (x)")
        a.execute("CREATE TABLE IF NOT EXISTS shell (x)")
        a.commit()
        a.execute("INSERT INTO plugin.own VALUES (1)")
        a.execute("SELECT COUNT(*) FROM shell").fetchone()

        def other():
            b.execute("INSERT INTO shell VALUES (3)")
            b.commit()

        writer = threading.Thread(target=other)
        writer.start()
        writer.join(0.3)
        a.execute("INSERT INTO shell VALUES (2)")
        a.commit()
        writer.join()
        assert sorted(r[0] for r in a.execute("SELECT x FROM shell")) == [2, 3]
