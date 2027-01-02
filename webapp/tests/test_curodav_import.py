"""curo-ctl import (src/curodav_import.py): a Curodav server's data comes over once, Curodav is only read, and what Curo dropped or
must not share with a Curodav that keeps running stays behind."""

from __future__ import annotations

import hashlib
import os
import json
import sqlite3
from pathlib import Path

import pytest

from src import curodav_import as imp
from src import db, plugins


def _tree_hash(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        h.update(str(p.relative_to(folder)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


@pytest.fixture
def curodav(tmp_path):
    """A Curodav laid out as curodav-ctl installs it, with a little of everything."""
    base = tmp_path / "srv" / "curodav"
    data = base / "shared" / "data"
    data.mkdir(parents=True)
    library = tmp_path / "srv" / "curodav-library"
    (library / "Author" / "Book").mkdir(parents=True)
    (library / "metadata.db").write_bytes(b"calibre")
    (library / "Author" / "Book" / "book.epub").write_bytes(b"epub")
    (base / "shared" / ".env").write_text(f"""# curodav
CC_DB_PATH={data}/cache.sqlite
CC_BACKUP_DIR={data}/backups
CC_AUTH_SECRET=old-secret
CC_DEPLOY_MODE=production
CC_LIBRARY_PATH={library}
CC_OCR_LANGS="eng+ron"
CURODAV_PIPER_URL=http://127.0.0.1:5150
CC_MODULES=notebook
CC_SYNCTHING_GUI_PORT=8385
CC_ATLAS_DATA=/srv/atlas
CC_ATLAS_PYTHON=/srv/atlas/venv/bin/python
""")
    with db.connect(data / "cache.sqlite") as conn:
        db.set_app_meta(conn, "modules_enabled", "notebook,library,finance,feeds")
        db.set_app_meta(conn, "syncthing_on", "1")
        db.set_app_meta(conn, "music_folder", f"{data}/libraries/Music")
        db.set_app_meta(conn, "web_apps", '{"apps": {"sound": {"address": "https://sound.example.org", "menu": false}, "pineart": {"off": true}}}')
        conn.execute("INSERT INTO tasks (uid, title) VALUES ('t1', 'Read Kant')")
        conn.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth, created_at) VALUES ('https://push.example/1', 'k', 'a', '2026-12-01')")
        conn.commit()
    for rel, body in {"files/Collections/Notes/Idea.md": b"# Idea\n", "banners/b.jpg": b"jpg", "secrets.json": b"{}",
                      "libraries/Music/song.mp3": b"ID3", "libraries/Art/pic.png": b"png", "libraries/Photos/2026/p.jpg": b"jpg",
                      "backups/cache-1.sqlite.gz": b"gz", "syncthing/config.xml": b"<x/>", "apps/captures/captures.sqlite": b"c",
                      "accounts.kdbx": b"vault", "photo_cache/x.jpg": b"c",
                      "upload_tmp/part-1": b"half"}.items():
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(body)
    return base, data, library


def test_the_dry_run_reads_only_and_says_what_comes_over(curodav, tmp_path, capsys):
    base, data, library = curodav
    before = _tree_hash(base.parent)
    assert imp.main(["--from", str(base), "--data", str(tmp_path / "curo" / "data"), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert _tree_hash(base.parent) == before and not (tmp_path / "curo").exists()
    assert "Stays behind:" in out and "accounts.kdbx: the Vault" in out and "apps: Captures" in out
    assert "syncthing: Curodav's Syncthing" in out and "backups: Curodav's backups" in out
    assert "CURO_OCR_LANGS" in out and "CC_AUTH_SECRET" in out.split("left out")[1]
    assert "Syncthing stays with Curodav" in out and "1 phone push subscription" in out
    assert "Dry run: nothing was written." in out


def test_the_import_brings_the_data_and_leaves_curodav_as_it_was(curodav, tmp_path):
    base, data, library = curodav
    before = _tree_hash(base) + _tree_hash(library)
    new = tmp_path / "curo" / "data"
    env = tmp_path / "curo" / ".env"
    env.parent.mkdir(parents=True)
    env.write_text(f"CURO_DB_PATH={new}/curo.sqlite\nCURO_AUTH_SECRET=new-secret\n")
    assert imp.main(["--from", str(base), "--data", str(new), "--env", str(env)]) == 0
    assert _tree_hash(base) + _tree_hash(library) == before, "Curodav is only read"

    assert (new / "files/Collections/Notes/Idea.md").read_bytes() == b"# Idea\n"
    assert (new / "libraries/Music/song.mp3").exists() and (new / "libraries/Photos/2026/p.jpg").exists() and (new / "secrets.json").exists()
    assert (new / "libraries/Art/pic.png").read_bytes() == b"png"  # Pineart's pictures come over: it is a Curo plugin (D25)
    for gone in ("backups", "syncthing", "apps", "accounts.kdbx", "photo_cache", "upload_tmp", "cache.sqlite"):
        assert not (new / gone).exists(), gone
    copied_library = library.with_name("curo-library")
    assert (copied_library / "Author/Book/book.epub").read_bytes() == b"epub"

    with sqlite3.connect(new / "curo.sqlite") as conn:
        meta = dict(conn.execute("SELECT key, value FROM app_meta").fetchall())
        assert conn.execute("SELECT title FROM tasks").fetchall() == [("Read Kant",)]
        assert conn.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0] == 0
    assert meta["restic_waits"].startswith("import "), "the differences-only backups wait to be started"
    assert json.loads(meta["web_apps"]) == {"apps": {"sound": {"menu": False}, "pineart": {"off": True}}}, "no host name per app (D31)"
    assert meta["syncthing_on"] == "0" and meta["music_folder"] == f"{new.resolve()}/libraries/Music"
    assert set(plugins.on_keys()) >= {"curodav", "curonotes", "curodemic", "purse", "curotrack", "curocast"}

    text = env.read_text()
    assert "CURO_AUTH_SECRET=new-secret" in text and "old-secret" not in text, "Curo keeps its own sign-in secret"
    assert "CURO_OCR_LANGS=eng+ron" in text and "CURO_PIPER_URL=http://127.0.0.1:5150" in text
    assert f"CURO_LIBRARY_PATH={copied_library}" in text and "CURO_SYNCTHING_GUI_PORT=8395" in text
    assert "ATLAS" not in text, "Atlas left Curo"
    assert "CURO_MODULES" not in text and "CC_" not in text and "CURODAV_" not in text


def test_an_existing_curo_database_is_never_overwritten_without_replace(curodav, tmp_path):
    base, data, _ = curodav
    new = tmp_path / "curo" / "data"
    new.mkdir(parents=True)
    with db.connect(new / "curo.sqlite") as conn:
        conn.execute("INSERT INTO tasks (uid, title) VALUES ('mine', 'Made in Curo')")
        conn.commit()
    assert imp.main(["--from", str(base), "--data", str(new), "--library", "skip"]) == 1
    with sqlite3.connect(new / "curo.sqlite") as conn:
        assert conn.execute("SELECT title FROM tasks").fetchall() == [("Made in Curo",)]
    assert imp.main(["--from", str(base), "--data", str(new), "--library", "skip", "--replace"]) == 0
    kept = list(new.glob("curo.sqlite.before-import-*"))
    assert len(kept) == 1
    with sqlite3.connect(kept[0]) as conn:
        assert conn.execute("SELECT title FROM tasks").fetchall() == [("Made in Curo",)]


def test_wrong_places_are_refused_before_anything_is_written(tmp_path, capsys):
    assert imp.main(["--from", str(tmp_path / "nothing"), "--data", str(tmp_path / "d")]) == 1
    assert "No Curodav database" in capsys.readouterr().err and not (tmp_path / "d").exists()


def test_a_shared_library_is_not_copied_and_keeps_its_path(curodav, tmp_path):
    base, _, library = curodav
    new = tmp_path / "curo" / "data"
    env = tmp_path / ".env"
    env.write_text("")
    assert imp.main(["--from", str(base), "--data", str(new), "--env", str(env), "--library", "share"]) == 0
    assert not library.with_name("curo-library").exists() and f"CURO_LIBRARY_PATH={library}" in env.read_text()


def test_the_empty_database_of_a_fresh_install_is_set_aside_without_asking(curodav, tmp_path):
    base, _, _ = curodav
    new = tmp_path / "curo" / "data"
    new.mkdir(parents=True)
    with db.connect(new / "curo.sqlite"):
        pass  # what the first start after 'curo-ctl install' leaves: every table there, none holding anything
    assert imp.main(["--from", str(base), "--data", str(new), "--library", "skip"]) == 0
    assert len(list(new.glob("curo.sqlite.before-import-*"))) == 1
    with sqlite3.connect(new / "curo.sqlite") as conn:
        assert conn.execute("SELECT count(*) FROM tasks").fetchone()[0] > 0


def test_modules_curodavs_env_forced_on_keep_their_plugins_on(curodav, tmp_path):
    base, data, _ = curodav
    with db.connect(data / "cache.sqlite") as conn:
        db.set_app_meta(conn, "modules_enabled", "")  # nothing switched on in Settings: only the server's .env showed them
        conn.commit()
    env_file = base / "shared" / ".env"
    env_file.write_text(env_file.read_text().replace("CC_MODULES=notebook", "CURODAV_MODULES=university,finance"))
    new = tmp_path / "curo" / "data"
    assert imp.main(["--from", str(base), "--data", str(new), "--library", "skip"]) == 0
    assert {"curodemic", "purse"} <= set(plugins.on_keys())
    with sqlite3.connect(data / "cache.sqlite") as conn:
        assert conn.execute("SELECT value FROM app_meta WHERE key = 'modules_enabled'").fetchone()[0] == "", "Curodav is only read"


# --media=link: the big media files are hard links to Curodav's, so a 170 GB Curodav fits beside Curo on one disk.

BIG = b"x" * imp.LINK_MIN


def _with_media(data: Path, library: Path) -> None:
    for rel in ("libraries/Music/album/big.flac", "files/Videos/film.mkv"):
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(BIG)
    (library / "Author/Book/big.pdf").write_bytes(BIG)
    (library / "metadata.db").write_bytes(BIG)  # a database is copied whatever its size
    for rel in (".stversions/old.flac", "libraries/.stversions-calibre-1/b.epub", "files/Videos/.stversions/f.mkv"):
        (data / rel).parent.mkdir(parents=True, exist_ok=True)
        (data / rel).write_bytes(b"old" * 1000)


def _stats(folder: Path) -> dict[str, tuple[int, int, int]]:
    return {str(p.relative_to(folder)): (p.stat().st_mode, p.stat().st_uid, p.stat().st_nlink) for p in sorted(folder.rglob("*")) if p.is_file()}


def test_link_mode_links_media_copies_the_rest_and_leaves_curodav_as_it_was(curodav, tmp_path):
    base, data, library = curodav
    _with_media(data, library)
    before, stats = _tree_hash(base) + _tree_hash(library), _stats(base) | _stats(library)
    new = tmp_path / "srv" / "curo" / "data"
    for _ in range(2):  # safe to run twice
        assert imp.main(["--from", str(base), "--data", str(new), "--media", "link", "--replace"]) == 0
    assert _tree_hash(base) + _tree_hash(library) == before

    copied_library = library.with_name("curo-library")
    for old, mine in ((data / "libraries/Music/album/big.flac", new / "libraries/Music/album/big.flac"),
                      (data / "files/Videos/film.mkv", new / "files/Videos/film.mkv"),
                      (library / "Author/Book/big.pdf", copied_library / "Author/Book/big.pdf")):
        assert mine.samefile(old) and old.stat().st_nlink == 2, mine
    for old, mine in ((data / "secrets.json", new / "secrets.json"), (data / "libraries/Music/song.mp3", new / "libraries/Music/song.mp3"),
                      (library / "metadata.db", copied_library / "metadata.db")):
        assert mine.read_bytes() == old.read_bytes() and not mine.samefile(old), mine
    assert not list(new.rglob(".stversions*")) and not list(copied_library.rglob(".stversions*"))

    import shutil
    shutil.rmtree(new.parent)
    shutil.rmtree(copied_library)
    assert _stats(base) | _stats(library) == stats, "removing Curo leaves every file of Curodav's as it was, link counts too"


def test_auto_links_only_when_a_copy_would_not_fit_and_the_dry_run_says_so(curodav, tmp_path, capsys, monkeypatch):
    base, data, library = curodav
    _with_media(data, library)
    new = tmp_path / "srv" / "curo" / "data"
    p = imp.plan(base, new)
    assert p.media == "copy" and p.linkable == 3 * len(BIG) and p.bytes == p.total
    assert p.stversions == 3 * 3000

    monkeypatch.setattr(imp, "_free", lambda path: 5 * len(BIG))  # room for the databases and small files, not for the media too
    p = imp.plan(base, new)
    assert p.media == "link" and p.bytes == p.total - p.linkable
    assert imp.main(["--from", str(base), "--data", str(new), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Files: hard links (a full copy would not fit" in out and "Linked files stay Curodav's" in out
    assert ".stversions folders (8.8 KB)" in out and "NOT ENOUGH ROOM" not in out
    assert not new.exists(), "a dry run writes nothing"

    monkeypatch.setattr(imp, "_free", lambda path: 10)
    assert imp.main(["--from", str(base), "--data", str(new), "--dry-run", "--media", "copy"]) == 0
    assert "or run with --media=link" in capsys.readouterr().out


def test_link_mode_says_which_files_curos_user_could_not_read(curodav, tmp_path, capsys):
    base, data, library = curodav
    _with_media(data, library)
    (data / "files/Videos/film.mkv").chmod(0o640)
    (library / "Author/Book/big.pdf").chmod(0o600)
    (data / "libraries/Music/album/big.flac").chmod(0o666)
    assert imp.main(["--from", str(base), "--data", str(tmp_path / "curo"), "--dry-run", "--media", "link"]) == 0
    out = capsys.readouterr().out
    assert "2 of those files cannot be read by Curo's user" in out and "chmod o+r" in out
    assert "1 of those files may be written by every user" in out


def test_link_mode_refuses_two_filesystems(curodav, tmp_path, monkeypatch, capsys):
    base, data, library = curodav
    real = imp._device
    monkeypatch.setattr(imp, "_device", lambda path: 2 if "curo-other" in str(path) else real(path))
    assert imp.main(["--from", str(base), "--data", str(tmp_path / "curo-other"), "--dry-run", "--media", "link"]) == 1
    assert "needs Curodav and Curo's data on one filesystem" in capsys.readouterr().err


def test_curo_ctl_gives_curos_user_only_its_own_files_never_a_linked_one(tmp_path):
    import subprocess
    root = tmp_path / "data"
    (root / "dir").mkdir(parents=True)
    (root / "dir" / "own.md").write_text("mine")
    (tmp_path / "curodav.flac").write_bytes(b"x")
    (root / "dir" / "linked.flac").hardlink_to(tmp_path / "curodav.flac")
    script = Path(__file__).resolve().parents[2] / "scripts" / "ctl" / "import.sh"
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "chown").write_text('#!/bin/sh\nshift 2\nprintf "%s\\n" "$@"\n')  # find runs chown itself: a stand-in that lists the files
    (fake / "chown").chmod(0o755)
    done = subprocess.run(["bash", "-c", f"""set -euo pipefail; source '{script}'; APP_USER=curo; PATH='{fake}':$PATH
own_copies '{root}'"""], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    owned = {Path(line).name for line in done.stdout.split()}
    assert owned == {"data", "dir", "own.md"}


def test_a_big_real_copy_waits_for_yes_big_since_a_thin_disk_can_hold_less_than_it_shows(curodav, tmp_path, monkeypatch, capsys):
    base, data, library = curodav
    _with_media(data, library)
    new = tmp_path / "srv" / "curo" / "data"
    monkeypatch.setattr(imp, "BIG_COPY", len(BIG))  # 1 MB stands in for 20 GB
    assert imp.main(["--from", str(base), "--data", str(new), "--media", "copy", "--dry-run"]) == 0
    assert "This would write" in capsys.readouterr().out and "check `lvs` on the host first" in imp.big_copy(imp.plan(base, new, media="copy"))
    assert imp.main(["--from", str(base), "--data", str(new), "--media", "copy"]) == 1
    assert "check `lvs` on the host first" in capsys.readouterr().err and not (new / "curo.sqlite").exists()
    monkeypatch.setattr(imp, "_free", lambda path: 8 * len(BIG))  # a quarter of the room is less than the 20 GB
    monkeypatch.setattr(imp, "BIG_COPY", 100 * len(BIG))
    assert imp.big_copy(imp.plan(base, new, media="copy"))
    monkeypatch.setattr(imp, "_free", lambda path: 100 * len(BIG))
    assert imp.main(["--from", str(base), "--data", str(new), "--media", "link"]) == 0, "links leave only small real copies"


def test_curodavs_links_point_into_curo_and_a_rerun_after_a_half_done_import_finishes_it(curodav, tmp_path):
    """István's import (2026-12-27): Curo's fresh install had made files/System/Backups and files/Collections/Music, and
    Curodav's own links to the same places named /srv/curodav/...: copied as they were, they failed, and would have led
    Curo into Curodav's folders."""
    base, data, library = curodav
    _with_media(data, library)
    (data / "files/System").mkdir(parents=True)
    (data / "files/System/Backups").symlink_to(data / "backups")
    (data / "files/Collections/Music").symlink_to(data / "libraries/Music")
    (data / "files/Collections/Shared").symlink_to("/mnt/elsewhere/shared")  # outside Curodav: stays as it is
    (data / "files/Collections/Notes/same").symlink_to("Idea.md")  # relative: stays as it is
    (data / "apps").mkdir(exist_ok=True)
    (data / "files/Collections/Photos").symlink_to(data / "apps")  # Captures, left behind: no link to nothing in Curo
    before, stats = _tree_hash(base) + _tree_hash(library), _stats(base) | _stats(library)

    new = tmp_path / "srv" / "curo" / "data"
    (new / "files/System").mkdir(parents=True)  # what Curo's fresh install made
    (new / "files/System/Backups").symlink_to(new / "backups")
    (new / "files/Collections").mkdir(parents=True)
    (new / "files/Collections/Music").symlink_to(new / "libraries/Music")
    (new / "files/Collections/Empty").mkdir()
    # what the half-done first run had put in place: a link, a copy, and a copy cut short
    (new / "files/Videos").mkdir(parents=True)
    (new / "files/Videos/film.mkv").hardlink_to(data / "files/Videos/film.mkv")
    (new / "files/Collections/Notes").mkdir(parents=True)
    import shutil
    shutil.copy2(data / "files/Collections/Notes/Idea.md", new / "files/Collections/Notes/Idea.md")
    (new / "libraries/Music/album").mkdir(parents=True)
    (new / "libraries/Music/album/big.flac").write_bytes(b"cut")

    for again in ([], ["--replace"]):  # the first finishes the half-done run; once done, a new run needs --replace
        assert imp.main(["--from", str(base), "--data", str(new), "--media", "link", *again]) == 0
    assert _tree_hash(base) + _tree_hash(library) == before and _stats(base) | _stats(library) != stats  # links counted

    real = new.resolve()
    assert Path(os.readlink(new / "files/System/Backups")) == real / "backups"
    assert Path(os.readlink(new / "files/Collections/Music")) == real / "libraries/Music"
    assert os.readlink(new / "files/Collections/Shared") == "/mnt/elsewhere/shared"
    assert os.readlink(new / "files/Collections/Notes/same") == "Idea.md"
    assert not os.path.lexists(new / "files/Collections/Photos")
    for link in new.rglob("*"):
        if link.is_symlink():
            assert not os.readlink(link).startswith(str(base)), f"{link} leads into Curodav"
    assert (new / "libraries/Music/album/big.flac").samefile(data / "libraries/Music/album/big.flac"), "a cut copy is made again"
    assert (new / "files/Videos/film.mkv").samefile(data / "files/Videos/film.mkv")
    assert (new / "curo.sqlite").exists() and not (new / "curo.sqlite.importing").exists()


def test_a_folder_of_curos_with_files_where_curodav_has_a_link_stops_the_import(curodav, tmp_path, capsys):
    base, data, library = curodav
    (data / "files/System").mkdir(parents=True)
    (data / "files/System/Backups").symlink_to(data / "backups")
    new = tmp_path / "curo" / "data"
    (new / "files/System/Backups").mkdir(parents=True)
    (new / "files/System/Backups/mine.gz").write_bytes(b"keep")
    assert imp.main(["--from", str(base), "--data", str(new)]) == 1
    assert "holds files" in capsys.readouterr().err
    assert (new / "files/System/Backups/mine.gz").read_bytes() == b"keep"
    assert not (new / "curo.sqlite").exists(), "the database is put in place only after every file came over"


def test_a_stopped_import_continues_when_run_again_and_the_dry_run_says_space_and_time(curodav, tmp_path, monkeypatch, capsys):
    """István 2026-12-27: an import that stops (a full disk, a lost terminal, Curo's migrations) is not a dead end. The same
    command continues: what is copied stays and is not written twice, Curo's earlier database is set aside once, no --replace
    is asked for its own half-done work. The dry run says what is in place already, what it needs and how long it takes."""
    base, data, library = curodav
    new = tmp_path / "curo" / "data"
    assert imp.main(["--from", str(base), "--data", str(new), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Takes about a minute for " in out and " files (at about 80 MB/s" in out and "run the same command again" in out
    real, calls = imp._copy, []

    def stops(source, target, **kw):
        calls.append(source)
        if len(calls) == 2:
            raise OSError("No space left on device")
        real(source, target, **kw)

    monkeypatch.setattr(imp, "_copy", stops)
    with pytest.raises(OSError):
        imp.run(imp.plan(base, new), None, log=lambda *_: None)
    assert (new / imp.RUN_MARK).is_file() and not (new / imp.DB_NAME).exists()
    monkeypatch.setattr(imp, "_copy", real)
    again = imp.plan(base, new)
    assert again.done > 0 and again.remaining < again.bytes
    assert "An earlier run stopped" in "\n".join(imp.describe(again))
    target = imp.run(again, None, log=lambda *_: None)
    assert not (new / imp.RUN_MARK).exists()
    with db.connect(target) as conn:
        assert conn.execute("SELECT title FROM tasks WHERE uid = 't1'").fetchone()[0] == "Read Kant"


def test_an_import_stopped_in_curos_migrations_finishes_them_when_run_again(curodav, tmp_path, monkeypatch):
    base, data, library = curodav
    new = tmp_path / "curo" / "data"
    real = imp._finish
    monkeypatch.setattr(imp, "_finish", lambda *a: (_ for _ in ()).throw(RuntimeError("migration 31 stopped")))
    with pytest.raises(RuntimeError):
        imp.run(imp.plan(base, new), None, log=lambda *_: None)
    assert json.loads((new / imp.RUN_MARK).read_text())["stage"] == "migrations" and (new / imp.DB_NAME).exists()
    monkeypatch.setattr(imp, "_finish", real)
    said = []
    imp.run(imp.plan(base, new), None, log=said.append)  # its own database: no --replace asked
    assert any("continuing with them" in s for s in said) and not (new / imp.RUN_MARK).exists()
    assert not list(new.glob(imp.DB_NAME + ".before-import-*"))


def _rows(folder: Path) -> dict[str, list[tuple]]:
    """Every row of Curo's databases (the plugins' too), table by table, leaving out what only says when something ran."""
    import sqlite3

    moving = {"notifications", "processes", "api_activity", "module_activity", "perf_daily", "login_sessions", "schema_migrations", "app_meta"}
    out = {}
    for path in [folder / imp.DB_NAME, *sorted(folder.glob("plugins/*/*.sqlite"))]:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '%_fts%'"):
                if table not in moving and not table.endswith("_migrations"):
                    out[f"{path.name}:{table}"] = sorted(map(repr, conn.execute(f'SELECT * FROM "{table}"')))
        finally:
            conn.close()
    return out


def test_an_import_run_twice_gives_the_same_rows(curodav, tmp_path):
    """QA-3 (Q2): the importer matches on Curodav's own ids, so a second run writes the same data, row by row."""
    base, data, library = curodav
    new = tmp_path / "curo" / "data"
    assert imp.main(["--from", str(base), "--data", str(new)]) == 0
    first = _rows(new)
    assert imp.main(["--from", str(base), "--data", str(new), "--replace"]) == 0
    second = _rows(new)
    assert first.keys() == second.keys()
    assert {t: rows for t, rows in second.items() if rows != first[t]} == {}
