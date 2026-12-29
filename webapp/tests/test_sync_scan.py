"""FS-5: Curodav, not Syncthing, decides when the server's folders are scanned. A look that passes scans; a folder emptied,
unmarked, on another disk or losing many files is held before any device hears of it, and asks once."""

import os
import shutil

import pytest

from src import db, sync_fuse, sync_scan
from src import syncthing_service as st


class Fake:
    def __init__(self, folders):
        self.folders, self.calls, self.status = folders, [], {"state": "idle"}

    def __call__(self, conn, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/rest/config/folders":
            return [dict(f) for f in self.folders]
        for f in self.folders:
            if path == "/rest/config/folders/" + f["id"]:
                if method == "PATCH":
                    f.update(body)
                return dict(f)
        if path.startswith("/rest/db/status"):
            return self.status
        return None

    def scans(self):
        return [p for m, p, _ in self.calls if p.startswith("/rest/db/scan")]


class NoWatch:
    ok = False

    def watch(self, *a):
        pass

    def take(self, now=None):
        return []


def fill(root, n):
    (root / ".stfolder").mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (root / f"f{i}.md").write_text("x" * 100)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_FILES_DIR", str(tmp_path / "files"))
    root = tmp_path / "files" / "Collections" / "Notes"
    fill(root, 200)
    fake = Fake([{"id": "notes", "label": "Notes", "path": str(root), "fsWatcherEnabled": True, "rescanIntervalS": 3600}])
    monkeypatch.setattr(st, "_call", fake)
    monkeypatch.setattr(st, "running", lambda conn=None: True)
    with db.connect(tmp_path / "c.sqlite") as conn:
        yield conn, tmp_path / "c.sqlite", root, fake


def test_the_verdict():
    known = sync_scan.Look(1, {f"a{i}": (10, 1, i) for i in range(100)}, "/r")
    same = sync_scan.Look(1, dict(known.files), "/r")
    assert sync_scan.verdict(known, same, True).ok
    assert not sync_scan.verdict(known, None, True).ok
    assert "marker" in sync_scan.verdict(known, same, False).reason
    assert "another disk" in sync_scan.verdict(known, sync_scan.Look(2, dict(known.files), "/r"), True).reason
    assert sync_scan.verdict(known, sync_scan.Look(2, dict(known.files), "/moved"), True).ok, "a folder Curodav moved"
    assert "all 100" in sync_scan.verdict(known, sync_scan.Look(1, {}, "/r"), True).reason
    fewer = sync_scan.Look(1, {k: v for k, v in known.files.items() if int(k[1:]) >= 20}, "/r")
    assert "20 files were removed" in sync_scan.verdict(known, fewer, True).reason
    renamed = sync_scan.Look(1, {("b" + k if int(k[1:]) < 20 else k): v for k, v in known.files.items()}, "/r")
    assert sync_scan.verdict(known, renamed, True).ok, "renamed files keep their inode"
    assert sync_scan.verdict(known, fewer, True, kept=set(range(20))).ok, "in a Bin, not lost"
    few = sync_scan.Look(1, {k: v for k, v in known.files.items() if int(k[1:]) >= 19}, "/r")
    assert sync_scan.verdict(known, few, True).ok, "19 files are under the floor"


def test_a_round_turns_syncthings_watcher_off_and_scans_after_a_look(setup):
    conn, db_path, root, fake = setup
    done = sync_scan.round_once(conn, db_path, NoWatch(), {}, now=10_000)
    assert done == {"notes": "scanned"}
    assert fake.folders[0]["fsWatcherEnabled"] is False and fake.folders[0]["rescanIntervalS"] == 0
    assert sync_scan.load(db_path, "notes") is not None
    assert sync_scan.round_once(conn, db_path, NoWatch(), {"notes": 10_000}, now=10_001) == {}, "nothing changed, no look"


def test_a_big_removal_on_the_server_is_held_and_restore_pulls_it_back(setup, monkeypatch):
    conn, db_path, root, fake = setup
    sync_scan.check(conn, db_path, fake.folders[0])
    for i in range(30):
        (root / f"f{i}.md").unlink()
    before = len(fake.scans())
    assert sync_scan.check(conn, db_path, fake.folders[0]).startswith("held: 30 files")
    assert len(fake.scans()) == before, "no scan: the devices never hear of it"
    assert fake.folders[0]["paused"] is True and sync_fuse.trips(conn)["notes"]["local"] is True
    assert sync_scan.round_once(conn, db_path, NoWatch(), {}, now=99_999) == {}, "a held folder is left alone"
    monkeypatch.setattr(sync_scan.time, "sleep", lambda s: None)
    said = sync_fuse.resolve(conn, "notes", "restore")
    assert "brought back" in said
    types = [b.get("type") for m, p, b in fake.calls if m == "PATCH" and b and "type" in b]
    assert types == ["receiveonly", "sendreceive"], "receive-only while files come back, then sending again"
    assert any(p.startswith("/rest/db/revert") for _, p, _ in fake.calls)


def test_restore_that_cannot_finish_stays_receive_only(setup, monkeypatch):
    conn, db_path, root, fake = setup
    fake.status = {"state": "syncing", "needFiles": 5}
    monkeypatch.setattr(sync_scan.time, "sleep", lambda s: None)
    fake.folders[0]["type"] = "sendreceive"
    assert sync_scan.pull_back(conn, "notes", wait=0) is False
    assert fake.folders[0]["type"] == "receiveonly", "it never sends a delete while files are missing"


def test_yes_sends_the_folder_as_it_is(setup):
    conn, db_path, root, fake = setup
    sync_scan.check(conn, db_path, fake.folders[0])
    for i in range(30):
        (root / f"f{i}.md").unlink()
    sync_scan.check(conn, db_path, fake.folders[0])
    before = len(fake.scans())
    sync_fuse.resolve(conn, "notes", "yes")
    assert len(fake.scans()) == before + 1 and fake.folders[0]["paused"] is False
    assert len(sync_scan.load(db_path, "notes").files) == 170


def test_an_emptied_or_unmounted_folder_is_held(setup):
    conn, db_path, root, fake = setup
    sync_scan.check(conn, db_path, fake.folders[0])
    shutil.rmtree(root)
    assert "missing" in sync_scan.check(conn, db_path, fake.folders[0])
    sync_fuse.trips(conn).clear()


def test_deletes_through_the_explorer_bin_and_curodav_own_note_deletes_are_not_losses(setup):
    conn, db_path, root, fake = setup
    sync_scan.check(conn, db_path, fake.folders[0])
    bin_dir = root.parents[1] / "System" / "Bin"
    bin_dir.mkdir(parents=True)
    for i in range(40):
        os.replace(root / f"f{i}.md", bin_dir / f"f{i}.md")
    assert sync_scan.check(conn, db_path, fake.folders[0]) == "scanned"
    gone = [f"f{i}.md" for i in range(40, 80)]
    for rel in gone:
        (root / rel).unlink()
    sync_scan.noted(db_path, "notes", root, gone)
    assert sync_scan.check(conn, db_path, fake.folders[0]) == "scanned"


def test_scan_notes_scans_only_those_files_and_the_index_follows(setup):
    conn, db_path, root, fake = setup
    fake.folders[0]["path"] = str(st.target(db_path, "notes"))
    st.target(db_path, "notes").mkdir(parents=True, exist_ok=True)
    sync_scan.check(conn, db_path, fake.folders[0])
    (root / "f1.md").unlink()
    st.scan_notes(conn, ["f1.md"])
    assert fake.scans()[-1].endswith("&sub=f1.md")
    assert "f1.md" not in sync_scan.load(db_path, "notes").files


def test_the_watcher_hands_out_quiet_folders():
    w = sync_scan.Watcher.__new__(sync_scan.Watcher)
    import threading

    w.lock, w.dirty, w.since = threading.Lock(), {}, {}
    w.touch("a", now=100)
    assert w.take(now=105) == []
    assert w.take(now=111) == ["a"] and w.take(now=200) == []
    w.touch("b", now=0)
    for t in range(0, 700, 5):
        w.touch("b", now=t)
    assert w.take(now=700) == ["b"], "a folder busy for ten minutes is looked at anyway"


def test_songs_put_in_sounds_bin_are_not_losses(setup, monkeypatch, tmp_path):
    conn, db_path, root, fake = setup
    from src.plugins.curosound import care as music_care

    holder = tmp_path / "sound-bin"
    holder.mkdir()
    monkeypatch.setattr(music_care, "bin_folder", lambda: holder)
    sync_scan.check(conn, db_path, fake.folders[0])
    for i in range(50):
        os.replace(root / f"f{i}.md", holder / f"f{i}.md")
    assert sync_scan.check(conn, db_path, fake.folders[0]) == "scanned"
