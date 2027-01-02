"""QA-4 (Q3 Quiet when idle): an idle server walks no folder. A folder is walked again only when inotify saw a change in it."""

import time

import pytest

from src import folder_watch
from src.plugins.curonotes import files as notes_files


def _wait_for(check, seconds=3.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


def test_a_folder_is_walked_again_only_after_a_change(tmp_path, monkeypatch):
    if not folder_watch._get().ok:
        pytest.skip("no inotify here")
    monkeypatch.setattr(folder_watch, "SETTLE", 0.0)
    root = tmp_path / "films"
    root.mkdir()
    key = "test:" + str(root)
    assert folder_watch.changed(key, root)  # the first look walks
    assert not folder_watch.changed(key, root) and not folder_watch.changed(key, root)  # idle: no walk
    (root / "new.mkv").write_bytes(b"x")
    assert _wait_for(lambda: folder_watch.changed(key, root))
    assert not folder_watch.changed(key, root)
    (root / "Shows").mkdir()
    assert _wait_for(lambda: folder_watch.changed(key, root))
    (root / "Shows" / "e1.mkv").write_bytes(b"x")  # a folder made after the first walk is watched too
    assert _wait_for(lambda: folder_watch.changed(key, root))
    # a folder not walked for LOOK_EVERY is walked anyway (a change inotify cannot see)
    assert folder_watch.changed(key, root, now=time.time() + folder_watch.LOOK_EVERY + 1)


def test_the_background_pass_over_notes_walks_nothing_while_idle(tmp_path, monkeypatch):
    if not folder_watch._get().ok:
        pytest.skip("no inotify here")
    monkeypatch.setattr(folder_watch, "SETTLE", 0.0)
    monkeypatch.setattr(notes_files, "ACTIVE", True)
    root = tmp_path / "notes"
    root.mkdir()
    walks = []
    real = notes_files._disk_signature
    monkeypatch.setattr(notes_files, "_disk_signature", lambda r: walks.append(r) or real(r))
    notes_files._kept_disk_signature(root, watched=True)
    walks.clear()
    for _ in range(5):  # five idle passes
        notes_files._kept_disk_signature(root, watched=True)
    assert walks == []
    (root / "a.md").write_text("# A")
    assert _wait_for(lambda: notes_files._kept_disk_signature(root, watched=True) and bool(walks))
    notes_files._kept_disk_signature(root, watched=False)  # opening a note always looks now
    assert len(walks) == 2


def test_a_new_folder_is_watched_before_its_change_is_told(tmp_path):
    """The watcher said "changed" and only then watched a folder just made, so a file written in it right after was lost until
    the half-hourly look (seen as a test failing at random on CI). A tree moved in is watched whole."""
    import threading

    from src import sync_scan

    stop = threading.Event()
    w = sync_scan.Watcher(stop)
    if not w.ok:
        pytest.skip("no inotify here")
    root = tmp_path / "films"
    root.mkdir()
    w.watch("films", root)
    told_before_watched = []
    real = w._add

    def add(key, path):
        told_before_watched.append((path.name, key in w.dirty))
        real(key, path)

    w._add = add
    ready = tmp_path / "ready"
    (ready / "Season 1").mkdir(parents=True)
    (root / "Shows").mkdir()
    ready.rename(root / "Moved")
    assert _wait_for(lambda: {n for n, _ in told_before_watched} >= {"Shows", "Moved", "Season 1"})
    with w.lock:
        w.dirty.clear()
    assert told_before_watched[0] == ("Shows", False)
    watched = {p.name for _, p in w.wd.values()}
    stop.set()
    assert {"Shows", "Moved", "Season 1"} <= watched
