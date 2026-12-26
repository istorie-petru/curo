"""curo-ctl import (src/curodav_import.py): a Curodav server's data comes over once, Curodav is only read, and what Curo dropped or
must not share with a Curodav that keeps running stays behind."""

from __future__ import annotations

import hashlib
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
""")
    with db.connect(data / "cache.sqlite") as conn:
        db.set_app_meta(conn, "modules_enabled", "notebook,library,finance,feeds")
        db.set_app_meta(conn, "syncthing_on", "1")
        db.set_app_meta(conn, "music_folder", f"{data}/libraries/Music")
        conn.execute("INSERT INTO tasks (uid, title) VALUES ('t1', 'Read Kant')")
        conn.execute("INSERT INTO push_subscriptions (endpoint, p256dh, auth, created_at) VALUES ('https://push.example/1', 'k', 'a', '2026-12-01')")
        conn.commit()
    for rel, body in {"files/Collections/Notes/Idea.md": b"# Idea\n", "banners/b.jpg": b"jpg", "secrets.json": b"{}",
                      "libraries/Music/song.mp3": b"ID3", "libraries/Art/pic.png": b"png", "libraries/Photos/2026/p.jpg": b"jpg",
                      "backups/cache-1.sqlite.gz": b"gz", "syncthing/config.xml": b"<x/>", "apps/captures/captures.sqlite": b"c",
                      "accounts.kdbx": b"vault", "photo_cache/x.jpg": b"c"}.items():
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
    for gone in ("backups", "syncthing", "apps", "accounts.kdbx", "photo_cache", "cache.sqlite"):
        assert not (new / gone).exists(), gone
    copied_library = library.with_name("curo-library")
    assert (copied_library / "Author/Book/book.epub").read_bytes() == b"epub"

    with sqlite3.connect(new / "curo.sqlite") as conn:
        meta = dict(conn.execute("SELECT key, value FROM app_meta").fetchall())
        assert conn.execute("SELECT title FROM tasks").fetchall() == [("Read Kant",)]
        assert conn.execute("SELECT COUNT(*) FROM push_subscriptions").fetchone()[0] == 0
    assert meta["syncthing_on"] == "0" and meta["music_folder"] == f"{new.resolve()}/libraries/Music"
    assert set(plugins.on_keys()) >= {"curodav", "curonotes", "curodemic", "purse", "curotrack", "curocast"}

    text = env.read_text()
    assert "CURO_AUTH_SECRET=new-secret" in text and "old-secret" not in text, "Curo keeps its own sign-in secret"
    assert "CURO_OCR_LANGS=eng+ron" in text and "CURO_PIPER_URL=http://127.0.0.1:5150" in text
    assert f"CURO_LIBRARY_PATH={copied_library}" in text and "CURO_SYNCTHING_GUI_PORT=8395" in text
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
