"""The translator (FS-12): tasks and events as .ics files in ~/Curo, both ways, with the grace window, the Bin and the
urgency block."""

import os
import time

from curo_desktop import config, urgency
from curo_desktop.cache import Cache
from curo_desktop.secretary import ics, translator

TASK = {"uid": "t1", "title": "Read chapter two", "description": "", "due_at": "2026-12-28T09:00:00", "status": "active",
        "updated_at": "2026-12-25T10:00:00"}
EVENT = {"uid": "e1", "title": "Seminar", "description": "", "location": "Room 4", "start_at": "2026-12-29T10:00:00",
         "end_at": "2026-12-29T12:00:00", "all_day": False, "status": "CONFIRMED", "updated_at": "2026-12-25T10:00:00"}


def _cfg(**on):
    cfg = config.Config()
    cfg.translator = on
    cfg.grace_seconds = 30
    return cfg


def _old(path, seconds=120):
    t = time.time() - seconds
    os.utime(path, (t, t))


def _setup(kinds=("tasks",)):
    cache = Cache()
    cache.replace_all("tasks", [dict(TASK)])
    cache.replace_all("events", [dict(EVENT)])
    b = translator.bridge(cache, _cfg(**{k: True for k in kinds}))
    b.publish()
    for p in (translator.folder(k) for k in kinds):
        for f in p.glob("*.ics"):
            _old(f)
    return cache, b


def test_off_by_default():
    assert translator.kinds(config.Config()) == ()
    assert translator.bridge(Cache(), config.Config()) is None


def test_items_are_written_as_plain_ics_files():
    cache, b = _setup(("tasks", "events"))
    task = translator.folder("tasks") / "Read chapter two.ics"
    event = translator.folder("events") / "Seminar.ics"
    assert task.exists() and event.exists()
    text = task.read_text()
    assert text.startswith("BEGIN:VCALENDAR") and "UID:t1@curodav" in text and "BEGIN:VTODO" in text
    assert "LOCATION:Room 4" in event.read_text()
    assert not [p for p in translator.folder("tasks").iterdir() if p.name.startswith(".")], "no temporary file left"
    assert b.collect() == {"new": 0, "changed": 0, "deleted": 0}, "our own files are not sent back"


def test_an_edit_goes_back_only_after_the_grace_window():
    cache, b = _setup()
    f = translator.folder("tasks") / "Read chapter two.ics"
    f.write_text(f.read_text().replace("SUMMARY:Read chapter two", "SUMMARY:Read chapter three"))
    assert b.collect()["changed"] == 0, "just written: still inside the grace window"
    _old(f)
    lock = translator.folder("tasks") / ".~lock.Read chapter two.ics#"
    lock.write_text("x")
    assert b.collect()["changed"] == 0, "an editor has the folder open"
    lock.unlink()
    assert b.collect()["changed"] == 1
    [entry] = cache.outbox()
    assert entry["op"] == "change" and entry["body"]["title"] == "Read chapter three"


def test_a_deleted_file_sends_the_delete_and_keeps_a_copy_in_the_bin():
    cache, b = _setup()
    (translator.folder("tasks") / "Read chapter two.ics").unlink()
    assert b.collect()["deleted"] == 1
    assert [e["op"] for e in cache.outbox()] == ["delete"]
    [kept] = list(translator.bin_dir("tasks").glob("*.ics"))
    assert kept.name.startswith("Read chapter two (") and "UID:t1@curodav" in kept.read_text()


def test_a_copy_dropped_back_from_the_bin_comes_back_as_new():
    cache, b = _setup()
    f = translator.folder("tasks") / "Read chapter two.ics"
    f.unlink()
    b.collect()
    for e in cache.outbox():
        cache.done(e["id"])  # the server took the delete
    cache.replace_all("tasks", [])
    b.publish()
    kept = next(translator.bin_dir("tasks").glob("*.ics"))
    back = translator.folder("tasks") / "Back.ics"
    back.write_text(kept.read_text())
    _old(back)
    assert b.collect()["new"] == 1
    assert [e["op"] for e in cache.outbox()] == ["create"]


def test_a_missing_folder_is_made_again_never_read_as_everything_deleted():
    cache, b = _setup()
    folder = translator.folder("tasks")
    for f in folder.iterdir():
        f.unlink()
    folder.rmdir()
    assert b.collect() == {"new": 0, "changed": 0, "deleted": 0}
    b.publish()
    assert (folder / "Read chapter two.ics").exists()


def test_a_new_file_from_another_program_becomes_a_task():
    cache, b = _setup()
    f = translator.folder("tasks") / "From elsewhere.ics"
    f.write_text(translator.wrap("tasks", "BEGIN:VTODO\r\nUID:abc-123@example\r\nSUMMARY:Buy ink\r\nEND:VTODO"))
    _old(f)
    assert b.collect()["new"] == 1
    [entry] = cache.outbox()
    assert entry["op"] == "create" and entry["body"]["title"] == "Buy ink"


def test_a_new_title_on_the_server_renames_the_file_unless_it_is_being_edited():
    cache, b = _setup()
    cache.replace_all("tasks", [{**TASK, "title": "Read chapter four", "updated_at": "2026-12-25T11:00:00"}])
    b.publish()
    names = sorted(p.name for p in translator.folder("tasks").glob("*.ics"))
    assert names == ["Read chapter four.ics"]
    f = translator.folder("tasks") / "Read chapter four.ics"
    f.write_text(f.read_text().replace("SUMMARY:Read chapter four", "SUMMARY:Mine"))  # being edited right now
    cache.replace_all("tasks", [{**TASK, "title": "Server", "updated_at": "2026-12-25T12:00:00"}])
    b.publish()
    assert "SUMMARY:Mine" in f.read_text(), "a file inside the grace window is not written over"


def test_titles_become_safe_file_names():
    assert translator.file_name("a/b\\c") == "a b c.ics"
    assert translator.file_name("..hidden") == "hidden.ics"
    assert translator.file_name("") == "Untitled.ics"
    assert len(translator.file_name("x" * 300)) == 84


def test_many_files_deleted_at_once_stop_at_the_urgency_block():
    cache = Cache()
    cache.replace_all("tasks", [{**TASK, "uid": f"t{i}", "title": f"Task {i}"} for i in range(60)])
    b = translator.bridge(cache, _cfg(tasks=True))
    b.publish()
    for f in translator.folder("tasks").glob("*.ics"):
        f.unlink()
    assert b.collect()["deleted"] == 60
    assert urgency.check_outbox(cache.outbox(), config.Config()) == "60 tasks are about to be deleted at once"
    assert len(list(translator.bin_dir("tasks").glob("*.ics"))) == 60, "every one is in the Bin"


def test_the_bin_keeps_ninety_days():
    translator.bin_dir("tasks").mkdir(parents=True)
    old, new = translator.bin_dir("tasks") / "old.ics", translator.bin_dir("tasks") / "new.ics"
    old.write_text("x")
    new.write_text("x")
    _old(old, 91 * 86400)
    assert translator.prune("tasks") == 1 and new.exists() and not old.exists()


def test_the_gnome_bridge_and_the_files_keep_their_own_fingerprints():
    cache, b = _setup()
    assert cache.bridge_digests("files:tasks") == {"t1": ics.digest("tasks", TASK)}
    assert cache.bridge_digests("tasks") == {}


def test_the_service_follows_the_switches():
    from curo_desktop import activity
    from curo_desktop.service import Service

    svc = Service()
    assert svc.files_bridge(_cfg()) is None
    on = svc.files_bridge(_cfg(tasks=True, events=True))
    assert on is not None and on.kinds == ("tasks", "events")
    assert svc.files_bridge(_cfg(tasks=True, events=True)) is on, "made once"
    assert svc.files_bridge(_cfg(tasks=True)).kinds == ("tasks",)
    assert any("Calendar is no longer kept as files" in e.get("text", "") for e in activity.recent(5))


def test_the_files_live_in_the_data_folder_and_can_move(home, tmp_path):
    assert translator.folder("tasks") == home / "data" / "files" / "Tasks", "not in the home folder"
    cache, b = _setup()
    elsewhere = tmp_path / "elsewhere"
    assert translator.move_root(elsewhere) == "Moved"
    assert (elsewhere / "Tasks" / "Read chapter two.ics").exists() and not (home / "data" / "files" / "Tasks").exists()
    assert translator.folder("tasks") == elsewhere / "Tasks"
    b = translator.bridge(cache, _cfg(tasks=True))
    assert b.collect() == {"new": 0, "changed": 0, "deleted": 0}, "a move is not an edit"
    (tmp_path / "full" / "Tasks").mkdir(parents=True)
    (tmp_path / "full" / "Tasks" / "x.ics").write_text("x")
    import pytest

    with pytest.raises(OSError):
        translator.move_root(tmp_path / "full")
    assert translator.move_root(home / "data" / "files") == "Moved"
    assert config.load().translator_dir == ""


def test_systemd_units_follow_xdg_config_home(monkeypatch, tmp_path):
    from curo_desktop import paths

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert paths.user_units() == tmp_path / "cfg" / "systemd" / "user"
