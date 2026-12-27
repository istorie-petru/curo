"""Makes an upgrade fixture: runs an OLDER Curo (its installed code, e.g. unpacked from a package) in a throwaway home,
lets it write what a real install writes (settings, the cache with edits waiting, Sound's library and queue, folder state),
and keeps that home as text under tests/upgrade/<name>/ (databases as SQL), so tests/test_upgrade.py can check that today's
code takes it over cleanly.

    python scripts/make_upgrade_fixture.py <old site-packages folder> <name>
"""

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

OLD_RUN = r'''
from curo_desktop import config, paths
from curo_desktop.cache import Cache
cfg = config.load()
cfg.server = "https://curo.example"
cfg.snooze_minutes = 25
cfg.sync_minutes = 7
config.save(cfg)
c = Cache()
c.put("tasks", {"uid": "t1", "title": "Water plants", "level": "todo", "updated_at": "2026-12-24T10:00:00+00:00"})
c.put("events", {"uid": "e1", "title": "Dentist", "start_at": "2026-12-27T09:00:00", "end_at": "2026-12-27T10:00:00",
                 "updated_at": "2026-12-24T10:00:00+00:00"})
c.change("tasks", "t1", {"level": "in_progress"})
made = c.create("tasks", {"title": "Call the bank"})
c.change("tasks", made["uid"], {"title": "Call the bank today"})
c.set_meta("last_sync", "2026-12-24T10:00:00")
try:
    from curo_desktop.music.library import Library
    lib = Library(paths.data_dir() / "sound.sqlite")
    with lib.conn:
        lib.conn.execute("INSERT INTO tracks (key, path, title, artist, album, albumartist, track, duration, mtime) VALUES "
                         "('file:/m/a.ogg', '/m/a.ogg', 'Song A', 'Artist', 'Album', 'Artist', 1, 200, 1)")
except Exception as exc:
    print("no library:", exc)
try:
    from curo_desktop.music import sync as sound
    sound.like({"path": "/m/a.ogg", "server_path": "Artist/Album/a.ogg"}, True)
except Exception as exc:
    print("no sound queue:", exc)
import json
(paths.data_dir() / "folders.json").write_text(json.dumps({"folders": {"notes": "abcd-notes"}, "computer_id": "pc-1",
                                                          "paused": [], "trips": {}}))
print("old home written")
'''


def main(old: str, name: str) -> None:
    out = Path(__file__).resolve().parent.parent / "tests" / "upgrade" / name
    home = Path(tempfile.mkdtemp(prefix="curodav-old-"))
    env = dict(os.environ, PYTHONPATH=old, CURO_HOME=str(home), CURO_NO_KEYRING="1")
    subprocess.run([sys.executable, "-c", OLD_RUN], env=env, check=True)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for f in home.rglob("*"):
        if f.is_file():
            rel = f.relative_to(home)
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if f.suffix == ".sqlite":
                con = sqlite3.connect(f)
                target.with_suffix(".sql").write_text("\n".join(con.iterdump()) + "\n")
                con.close()
            elif f.suffix in (".json", ".log", ".txt", ""):
                shutil.copy(f, target)
    shutil.rmtree(home)
    print("fixture:", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
