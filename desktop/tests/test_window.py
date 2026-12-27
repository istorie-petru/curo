"""The window and Settings build and fill every page (need libadwaita 1.9+ and a display; skipped otherwise)."""
import os

import pytest

gi = pytest.importorskip("gi")
if not any(os.environ.get(v) for v in ("DISPLAY", "WAYLAND_DISPLAY", "BROADWAY_DISPLAY")):
    pytest.skip("no display", allow_module_level=True)
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw
except (ValueError, ImportError):
    pytest.skip("no GTK 4 / libadwaita", allow_module_level=True)
if (Adw.MAJOR_VERSION, Adw.MINOR_VERSION) < (1, 9):
    pytest.skip("libadwaita older than 1.9", allow_module_level=True)


def test_every_page_and_setting_builds(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop import config
    from curo_desktop.gui import window as W
    from curo_desktop.gui.settings import Settings

    Adw.init()
    app = Adw.Application(application_id="org.curo.Test")
    app.register(None)
    win = W.Window(app)
    for key, *_ in W.PAGES:
        win.show(key)
        assert win.stack.get_visible_child_name() == key
    s = Settings(win, "reminders")
    assert s.get_visible_page_name() == "reminders"
    s.save(snooze_minutes=30, quiet_hours=True)
    assert config.load().snooze_minutes == 30 and config.load().quiet_hours
    d = W.NewItem(win, "task")
    d.what.set_text("Buy bread")
    d.when.set_text("tomorrow")
    d.save()
    task = [t for t in win.cache.items("tasks") if t["title"] == "Buy bread"][0]
    assert task["due_at"].endswith("T23:59:00")
    h = W.NewItem(win, "habit")
    h.habit.title.set_text("Stretch")
    h.save()
    made = [x for x in win.cache.items("habits") if x["title"] == "Stretch"][0]
    assert made["uid"].startswith("local-") or made["uid"]
    ed = W.HabitEditor(win, made)
    ed.form.title.set_text("Stretch well")
    ed.save()
    assert win.cache.get("habits", made["uid"])["title"] == "Stretch well"
    ops = [(o["op"], o["body"]) for o in win.cache.outbox() if o["kind"] == "habits"]
    assert ops[0] == ("create", {"title": "Stretch", "repeat": {"every": "day"}})
    assert ops[1] == ("change", {"title": "Stretch well"})
    e = W.NewItem(win, "event")
    e.what.set_text("Dinner")
    e.starts.set(W.datetime(2027, 1, 15, 18, 30))
    e.moved_start()
    e.save()
    ev = [x for x in win.cache.items("events") if x["title"] == "Dinner"][0]
    assert ev["start_at"] == "2027-01-15T18:30:00" and ev["end_at"] == "2027-01-15T19:30:00"
    win.close()


def test_habit_click_shows_details_and_amounts_can_be_taken_back(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.Test2")
    app.register(None)
    win = W.Window(app)
    win.cache.put("habits", {"uid": "h-steps", "title": "Steps", "is_quantity": True, "target": 8000, "unit": "steps",
                             "today": W.date.today().isoformat(), "today_value": 0})
    d = W.HabitEditor(win, win.cache.get("habits", "h-steps"))
    assert not d.go.get_sensitive() and d.cancel_button.get_label() == "Close"
    d.set_value(5000)
    assert win.cache.get("habits", "h-steps")["today_value"] == 5000
    d.set_value(5000 + 1200)
    d.set_value(6200 - 1)
    assert win.cache.get("habits", "h-steps")["today_value"] == 6199
    win.log_amount(win.cache.get("habits", "h-steps"), 0)
    assert win.cache.get("habits", "h-steps")["today_value"] == 0
    days = [o["body"]["value"] for o in win.cache.outbox() if o["kind"] == "habits" and o["op"] == "day"]
    assert days[-1] == 0


def test_dialogs_and_settings_build(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.gui import window as W
    from curo_desktop.gui.settings import ConnectDialog, Settings

    Adw.init()
    app = Adw.Application(application_id="org.curo.Test3")
    app.register(None)
    win = W.Window(app)
    for name in ("general", "reminders", "files", "advanced"):
        assert Settings(win, name).get_visible_page_name() == name
    c = ConnectDialog(win)
    assert not c.go.get_sensitive()
    c.server.set_text("curo.example")
    c.code.set_text("1234 5678")
    assert not c.go.get_sensitive()  # one code connects everything, with the password
    c.password.set_text("pw")
    assert c.go.get_sensitive()
    W.VolumeDialog(win, ["music", "notes"])
    win.show("manage")


def test_task_and_event_view_then_edit(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.Test4")
    app.register(None)
    win = W.Window(app)
    win.cache.put("tasks", {"uid": "t1", "title": "Grade", "status": "active", "due_at": "2027-01-10T23:59:00", "description": ""})
    win.cache.put("events", {"uid": "e1", "title": "Seminar", "start_at": "2027-01-10T10:00:00", "end_at": "2027-01-10T11:30:00",
                             "all_day": False, "location": "B2"})
    ed = W.NewItem(win, "task", item=win.cache.get("tasks", "t1"))
    assert ed.when.get_text() == "2027-01-10"
    assert not ed.go.get_sensitive() and ed.cancel_button.get_label() == "Close"
    ed.what.set_text("Grade essays")
    assert ed.go.get_sensitive() and ed.cancel_button.get_label() == "Cancel"
    ed.save()
    assert win.cache.get("tasks", "t1")["title"] == "Grade essays"
    assert win.cache.get("tasks", "t1")["due_at"] == "2027-01-10T23:59:00"
    ev = W.NewItem(win, "event", item=win.cache.get("events", "e1"))
    assert ev.starts.value == W.datetime(2027, 1, 10, 10, 0) and ev.ends.value == W.datetime(2027, 1, 10, 11, 30)
    ev.starts.set(W.datetime(2027, 1, 11, 10, 0))
    ev.moved_start()
    ev.save()
    e = win.cache.get("events", "e1")
    assert e["start_at"] == "2027-01-11T10:00:00" and e["end_at"] == "2027-01-11T11:30:00"  # length kept
    ev2 = W.NewItem(win, "event", item=win.cache.get("events", "e1"))
    ev2.ends.pick_time(13, 0)
    assert ev2.ends.value.hour == 13 and ev2.go.get_sensitive()
    ev2.ends.render()
    ev2.ends.pick_day(W.date(2027, 1, 12))
    assert ev2.ends.value == W.datetime(2027, 1, 12, 13, 0)
    ev2.ends.pick_day(W.date(2027, 1, 11))
    ev2.ends.pick_time(9, 0)
    assert not ev2.go.get_sensitive()  # ends before it starts
    changes = [o["body"] for o in win.cache.outbox() if o["kind"] == "events"]
    assert changes[-1] == {"start_at": "2027-01-11T10:00:00", "end_at": "2027-01-11T11:30:00"}


def test_task_levels(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.Test5")
    app.register(None)
    win = W.Window(app)
    win.cache.put("tasks", {"uid": "t2", "title": "Read", "status": "active", "due_at": W.date.today().isoformat() + "T23:59:00"})
    win.set_level("t2", "in_progress")
    assert win.cache.get("tasks", "t2")["status"] == "in_progress"
    ed = W.NewItem(win, "task", item=win.cache.get("tasks", "t2"))
    assert ed.go is not None
    win.set_level("t2", "waiting")
    win.set_level("t2", "done")
    assert [o["body"] for o in win.cache.outbox() if o["kind"] == "tasks"][-3:] == [
        {"status": "in_progress"}, {"status": "waiting"}, {"status": "done"}]


def test_tags_picker(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.Test6")
    app.register(None)
    win = W.Window(app)
    win.cache.set_meta("tags", '[{"name": "Work", "space": "", "color": "blue"}, {"name": "Reading", "space": "Hobbies", "color": "slate"}]')
    win.cache.put("tasks", {"uid": "t3", "title": "Plan", "status": "active", "due_at": "2027-01-10T23:59:00", "tags": ["Work"]})
    ed = W.NewItem(win, "task", item=win.cache.get("tasks", "t3"))
    ed.tags.search.set_text("hob")
    ed.tags.fill()
    assert [ed.tags.list.get_row_at_index(0).tag, ed.tags.list.get_row_at_index(1)] == ["Reading", None]
    ed.tags.pick_first()
    assert ed.tags.chosen == ["Work", "Reading"] and ed.go.get_sensitive()
    ed.save()
    assert [o["body"] for o in win.cache.outbox() if o["kind"] == "tasks"][-1] == {"tags": ["Work", "Reading"]}


def test_tag_icons_are_the_webs():
    from curo_desktop.gui import window as W

    assert (W.TAG_ICON_DIR / "briefcase.svg").exists() and (W.TAG_ICON_DIR / "LICENSE-lucide.txt").exists()
    work = W.tag_icon({"icon": "briefcase", "color": "blue"})
    assert work is not None and work.get_width() == 32
    assert W.tag_icon({"icon": "no-such-icon", "color": "red"}) is not None  # the web's stand-in, "tag"
    assert W.tag_icon({"icon": "", "color": "red"}) is None


def test_habit_opens_inline(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.Test7")
    app.register(None)
    win = W.Window(app)
    h = {"uid": "h9", "title": "Steps", "is_quantity": True, "target": 5000, "unit": "steps", "today_value": 2000,
         "current_streak": 3, "longest_streak": 9, "completion_rate": 0.5, "streak_unit": "day"}
    row = win.habit_row(h)
    assert isinstance(row, Adw.ExpanderRow)
    row.set_expanded(True)
    assert row.filled
    y = (W.date.today() - W.timedelta(days=1)).isoformat()
    bars = W.bar_values(h, [{"date": y, "value": 6000}])
    assert len(bars) == W.BAR_DAYS and bars[-1][1] == 2000 and bars[-2][1] == 6000
    h = dict(h, is_quantity=False, done_today=True)
    panel = W.HabitPanel(win, h)
    panel.show_days([{"date": y, "value": 1}])
    cells = []
    c = panel.grid.get_first_child()
    while c is not None:
        cells.append(c)
        c = c.get_next_sibling()
    assert len(cells) == W.HEAT_WEEKS * 7
    assert sum(c.has_css_class("done") for c in cells) == 2


def test_volume_made_here(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop import config
    from curo_desktop.files import folders

    folders._save_state({"computer_id": "c1", "server_device": "SERVER", "my_device": "ME", "folders": {}})
    made = {}

    class St:
        def running(self): return True
        def put_folder(self, folder_id, label, path, devices, kind="sendreceive", bin_dir=None, no_media=False):
            made.update(id=folder_id, label=label, path=path, devices=devices, kind=kind, bin=bin_dir)
        def remove_folder(self, folder_id): made["removed"] = folder_id

    class Sealed:
        def call(self, method, path, body):
            made["call"] = (method, path, body)
            return {"folder_id": body["folder_id"], "name": body["volume"]}

    monkeypatch.setattr(folders, "sealed", lambda cfg: Sealed())
    monkeypatch.setattr(folders.Fuse, "mark", lambda self, fid, root: None)
    monkeypatch.setattr(folders.Fuse, "forget", lambda self, fid: None)
    try:
        folders.new_volume(St(), config.load(), "Thesis")
        raise AssertionError("a volume needs a place picked for it")
    except folders.SyncthingError:
        pass
    kind = folders.new_volume(St(), config.load(), "  Thesis  ", tmp_path / "Documents" / "Thesis")
    assert made["label"] == "Thesis" and made["kind"] == "sendreceive" and made["devices"] == ["SERVER"]
    assert made["call"][1] == "/folders" and made["call"][2]["volume"] == "Thesis" and made["call"][2]["device_id"] == "ME"
    assert folders.label(kind) == "Thesis" and folders.local_path(kind).name == "Thesis"
    assert made["bin"].name == "Thesis" == folders.bin_dir(kind).name, "its Bin folder carries its name, not its id"
    assert folders.state()["folders"][kind] == made["id"]
    try:
        folders.new_volume(St(), config.load(), "thesis", tmp_path / "other")
        raise AssertionError("same name twice")
    except folders.SyncthingError:
        pass
    folders.stop_volume(St(), kind)
    assert made["removed"] == made["id"] and kind not in folders.state()["folders"]


def test_folder_pause_and_move(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.files import folders

    old = tmp_path / "Curo" / "Music"
    old.mkdir(parents=True)
    (old / "song.flac").write_text("x")
    folders._save_state({"computer_id": "c1", "server_device": "S", "my_device": "M", "folders": {"music": "m1", "notes": "n1"}})
    calls = []

    class St:
        def pause(self, fid, on): calls.append(("pause", fid, on))
        def rest(self, method, path, body=None, timeout=15): calls.append((method, path, body))

    folders.pause_folder(St(), "music", True)
    assert folders.state()["paused"] == ["music"] and ("pause", "m1", True) in calls
    new = tmp_path / "elsewhere" / "Songs"
    out = folders.move_folder(St(), "music", new)
    assert (new / "song.flac").exists() and not old.exists() and "Songs" in out
    assert folders.local_path("music") == new and ("PATCH", "/rest/config/folders/m1", {"path": str(new)}) in calls
    assert calls[-1] != ("pause", "m1", False)  # paused by hand: stays paused after the move
    full = tmp_path / "full"
    full.mkdir()
    (full / "a").write_text("x")
    try:
        folders.move_folder(St(), "notes", full)
        raise AssertionError("a two-way folder moved into a folder that isn't empty")
    except folders.SyncthingError:
        pass
    folders.pause_folder(St(), "music", False)
    assert calls[-1] == ("pause", "m1", False)
    folders.set_place("photos", tmp_path / "Pics")
    assert folders.local_path("photos") == tmp_path / "Pics"


def test_old_music_folders_key_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop import config

    config._file().parent.mkdir(parents=True, exist_ok=True)
    config._file().write_text('{"music_dirs": ["/home/x/Downloads/Music"], "snooze_minutes": 10}')
    cfg = config.load()
    assert not hasattr(cfg, "music_dirs")
    config.save(cfg)
    assert "music_dirs" not in config._file().read_text()


def test_rename_volume(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.files import folders

    folders._save_state({"folders": {"vol-a": "a1", "vol-b": "b1", "music": "m1"},
                         "volumes": {"vol-a": {"name": "Thesis", "path": "/x"}, "vol-b": {"name": "Notes", "path": "/y"}}})

    class St:
        def rest(self, *a, **k): pass

    assert folders.rename_volume(St(), "vol-a", " Doctorate ") == "Renamed to Doctorate"
    assert folders.label("vol-a") == "Doctorate"
    for kind, name in (("vol-a", "notes"), ("vol-a", ""), ("music", "Songs")):
        try:
            folders.rename_volume(St(), kind, name)
            raise AssertionError(name)
        except folders.SyncthingError:
            pass


def test_mirror_needs_an_empty_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.files import folders

    full = tmp_path / "Songs"
    full.mkdir()
    (full / "mine.flac").write_text("x")
    try:
        folders.set_place("music", full)
        raise AssertionError("a mirror took a folder with files in it")
    except folders.SyncthingError:
        pass
    folders.set_place("notes", full)  # two-way folders may start with files
    assert folders.local_path("notes") == full


def test_storage_window_shows_every_folder_and_the_disk(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.StorageTest")
    app.register(None)
    win = W.Window(app)
    win.storage_info = {"folders": [{"kind": "music", "label": "Music", "files": 3200, "bytes": 40e9},
                                    {"kind": "notes", "label": "Notes", "files": 180, "bytes": 2e6}],
                        "disk_total": 500e9, "disk_free": 30e9, "disk_used_share": 0.94, "warn": True,
                        "bin_bytes": 1e9, "bin_path": str(tmp_path / "bin")}
    d = W.StorageWindow(win)
    rows = []
    child = d.box.get_first_child()
    while child:
        rows.append(type(child).__name__)
        child = child.get_next_sibling()
    assert rows[0] == "Banner", "almost full shows first"
    group = [c for c in [d.box.get_first_child().get_next_sibling().get_next_sibling()] if c][0]
    titles = []

    def walk(w):
        if isinstance(w, Adw.ActionRow):
            titles.append(w.get_title())
        c = w.get_first_child()
        while c:
            walk(c)
            c = c.get_next_sibling()

    walk(group)
    assert titles == ["Music", "Notes", "Bin", "Other files", "Free"], "biggest first, then the Bin, other files and free room"
    win.destroy()


def _widgets(root):
    from gi.repository import Gtk

    out, todo = [], [root]
    while todo:
        w = todo.pop()
        out.append(w)
        c = w.get_first_child()
        while c is not None:
            todo.append(c)
            c = c.get_next_sibling()
    return out


def test_an_empty_window_has_no_waiting_input_only_a_status_page(tmp_path, monkeypatch):
    """István 2026-12-25: no empty task input by default; adding is the header's +."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from gi.repository import Gtk

    from curo_desktop import config
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.TestEmpty")
    app.register(None)
    win = W.Window(app)
    page = win.pages["overview"]
    assert not [w for w in _widgets(page) if isinstance(w, (Adw.EntryRow, Gtk.Entry, Gtk.Text))]
    titles = [w.get_title() for w in _widgets(page) if isinstance(w, Adw.StatusPage)]
    assert titles == ["Not Connected"]
    cfg = config.load()
    cfg.server = "https://curo.example"
    config.save(cfg)
    win.cfg = config.load()
    win.fill_overview()
    win.fill_upcoming()
    assert [w.get_title() for w in _widgets(page) if isinstance(w, Adw.StatusPage)] == ["Nothing Today"]
    assert [w.get_title() for w in _widgets(win.pages["upcoming"]) if isinstance(w, Adw.StatusPage)] == ["Two Free Weeks"]
    assert not [w for w in _widgets(page) if isinstance(w, (Adw.EntryRow, Gtk.Entry, Gtk.Text))]


def test_the_syncing_group_shows_the_server_link_and_the_records(tmp_path, monkeypatch):
    """Secretary's syncing manager (Curo 6): the server's link, the records' last sync, Pause All, Activity and Sync Now, all
    from the service's status file; a change in that file fills the page again."""
    import json

    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    monkeypatch.setenv("CURO_NO_KEYRING", "1")
    from curo_desktop import config, paths
    from curo_desktop.files import folders
    from curo_desktop.gui import window as W
    from curo_desktop.service import status_file

    cfg = config.load()
    cfg.server = "https://curo.example"
    config.save(cfg)
    folders._save_state({"computer_id": "c1", "server_device": "SERVER", "where": "home", "folders": {}})
    paths.state_dir().mkdir(parents=True, exist_ok=True)
    status_file().write_text(json.dumps({"message": "Everything is up to date", "waiting": 2, "last_sync": "2026-12-27T09:30:00",
                                         "server_link": {"connected": False, "last_seen": "2026-12-27T09:31:00Z"}, "folders": []}))
    Adw.init()
    app = Adw.Application(application_id="org.curo.TestSyncing")
    app.register(None)
    win = W.Window(app)
    win.show("manage")
    win.folder_sig = None
    win.fill_manage()

    def rows():
        out, stack = [], [win.pages["manage"]]
        while stack:
            w = stack.pop()
            if isinstance(w, Adw.PreferencesRow):
                out.append((w.get_title(), w.get_subtitle() if isinstance(w, Adw.ActionRow) else ""))
            child = w.get_first_child()
            while child is not None:
                stack.append(child)
                child = child.get_next_sibling()
        return dict(out)

    got = rows()
    assert got["Server"].startswith("Last seen ")
    assert got["Tasks, events and contacts"].startswith("Everything is up to date · 2 waiting · synced ")
    assert {"Pause All Folders", "Activity", "Sync Now"} <= set(got)
    status_file().write_text(json.dumps({"message": "Everything is up to date", "server_link": {"connected": True, "last_seen": ""}}))
    win.fill_manage()
    assert rows()["Server"] == "Connected at home"
    win.close()


def test_seen_words():
    from curo_desktop.gui import window as W

    assert W.seen_words("") == "Not reached yet" and W.seen_words("", "synced") == ""
    assert W.seen_words(W.datetime.now().replace(hour=9, minute=5).isoformat()) == "Last seen 09:05"


def test_the_server_link_comes_from_syncthing_and_never_raises(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.files import folders
    from curo_desktop.files.syncthing import SyncthingError

    class St:
        up, fail = True, False

        def running(self):
            return self.up

        def connected(self, device):
            if self.fail:
                raise SyncthingError("no")
            return device == "SERVER"

        def last_seen(self, device):
            return "2026-12-27T09:31:00Z"

    st = St()
    assert folders.server_link(st) == {"connected": False, "last_seen": ""}, "not set up yet"
    folders._save_state({"server_device": "SERVER"})
    assert folders.server_link(st) == {"connected": True, "last_seen": "2026-12-27T09:31:00Z"}
    st.fail = True
    assert folders.server_link(st) == {"connected": False, "last_seen": ""}
    st.up = False
    assert folders.server_link(st) == {"connected": False, "last_seen": ""}


def test_a_copy_of_the_servers_moves_into_a_folder_that_has_some_of_it_and_fills_from_another(tmp_path, monkeypatch):
    # István, 2026-12-27: Music from the HDD to the SSD meant downloading 120 GB anew; the move and the fill reuse what is here.
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.files import folders, relocate

    old = tmp_path / "hdd" / "Music"
    (old / "A").mkdir(parents=True)
    (old / "A" / "one.flac").write_bytes(b"1" * 10)
    (old / "A" / "two.flac").write_bytes(b"2" * 20)
    (old / ".stfolder").mkdir()
    folders._save_state({"computer_id": "c1", "folders": {"music": "m1", "notes": "n1"}, "paths": {"music": str(old)}})
    calls, steps, trashed = [], [], []

    class St:
        def pause(self, fid, on): calls.append(("pause", fid, on))
        def rest(self, method, path, body=None, timeout=15): calls.append((method, path, body))
        def scan(self, fid): calls.append(("scan", fid))

    monkeypatch.setattr(relocate, "to_trash", lambda p: trashed.append(p) or True)
    new = tmp_path / "ssd" / "Curomusic"
    (new / "A").mkdir(parents=True)
    (new / "A" / "one.flac").write_bytes(b"1" * 10)  # already there: kept, not copied again
    out = folders.move_folder(St(), "music", new, progress=lambda d, t, w: steps.append((d, t)))
    assert (new / "A" / "two.flac").read_bytes() == b"2" * 20 and "1 files were already there" in out
    assert steps[-1] == (20, 20) and trashed == [old] and not (new / ".stfolder").exists()
    assert folders.local_path("music") == new and ("scan", "m1") in calls and calls[-1] == ("pause", "m1", False)

    clash = tmp_path / "clash"
    (clash / "A").mkdir(parents=True)
    (clash / "A" / "two.flac").write_bytes(b"other")
    try:
        folders.move_folder(St(), "music", clash)
        raise AssertionError("overwrote a file with other contents")
    except folders.SyncthingError as exc:
        assert "nothing was moved" in str(exc)
    assert (new / "A" / "two.flac").exists() and (clash / "A" / "two.flac").read_bytes() == b"other"

    library = tmp_path / "Music"
    (library / "B").mkdir(parents=True)
    (library / "B" / "three.flac").write_bytes(b"3" * 30)
    (library / "A").mkdir()
    (library / "A" / "one.flac").write_bytes(b"1" * 10)
    said = folders.fill_from(St(), "music", library)
    assert (new / "B" / "three.flac").read_bytes() == b"3" * 30 and "1 files" in said
    assert (library / "B" / "three.flac").exists()  # the source is only read
    try:
        folders.fill_from(St(), "notes", library)
        raise AssertionError("filled a two-way folder")
    except folders.SyncthingError:
        pass
