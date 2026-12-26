"""Search from GNOME's Activities overview: open tasks, coming events, notes and songs, from what this computer keeps."""

import os
import sqlite3
import time

import pytest

from curo_desktop import config, paths, search
from curo_desktop.cache import Cache


def _songs():
    db = sqlite3.connect(paths.data_dir() / "sound.sqlite")
    db.execute("CREATE TABLE tracks (key TEXT PRIMARY KEY, path TEXT, title TEXT, artist TEXT, album TEXT)")
    db.executemany("INSERT INTO tracks VALUES (?,?,?,?,?)", [
        ("file:/m/1.ogg", "/m/1.ogg", "Plimbare de seară", "Ana", "Drumuri"),
        ("file:/m/2.ogg", "/m/2.ogg", "Morning", "Bob", "Plimbări"),
        ("server:9", "", "Plimbare far away", "Cid", "X")])  # not on this computer: not offered
    db.commit()


def test_every_kind_found_offline_best_first(home):
    c = Cache()
    c.put("tasks", {"uid": "t1", "title": "Plimbare cu câinele", "status": "active", "due_at": "2026-12-26T18:00:00"})
    c.put("tasks", {"uid": "t2", "title": "Old walk plimbare", "status": "done"})
    c.put("events", {"uid": "e1", "title": "Plimbare în parc", "start_at": "2999-01-02T10:00:00", "end_at": "2999-01-02T11:00:00"})
    c.put("events", {"uid": "e2", "title": "Plimbare veche", "start_at": "2000-01-02T10:00:00", "end_at": "2000-01-02T11:00:00"})
    notes = home / "Curo" / "Notes" / "Jurnal"
    notes.mkdir(parents=True)
    (notes / "Plimbări de iarnă.md").write_text("# x\n")
    (notes / "Other.md").write_text("A walk: plimbare lungă\n")
    (notes / ".hidden.md").write_text("plimbare\n")
    _songs()
    found = search.find(["plimbare"])
    ids = [r["id"] for r in found]
    assert "task:t1" in ids and "task:t2" not in ids, "done tasks are not offered"
    assert "event:e1" in ids and "event:e2" not in ids, "past events are not offered"
    assert any(i.endswith("Other.md") for i in ids), "a note found by its first lines"
    assert "song:file:/m/1.ogg" in ids and "song:server:9" not in ids
    assert not any("hidden" in i for i in ids)
    names = {r["id"]: r for r in found}
    assert names["task:t1"]["description"].startswith("26 ") and names["task:t1"]["description"].endswith(", 18:00")  # month in the locale's words
    assert search.find(["plimbari"]) and search.find(["PLIMBĂRI"]), "accents and case ignored"
    assert search.find(["p"]) == [], "one letter asks nothing"


def test_a_kind_turned_off_is_not_searched(home):
    Cache().put("tasks", {"uid": "t1", "title": "Walk", "status": "active"})
    cfg = config.load()
    cfg.search["tasks"] = False
    config.save(cfg)
    assert search.find(["walk"]) == []


def test_a_big_notes_folder_answers_fast(home):
    notes = home / "Curo" / "Notes"
    notes.mkdir(parents=True)
    for i in range(3000):
        (notes / f"note {i}.md").write_text(f"text {i}\n")
    t = time.perf_counter()
    found = search.find(["note", "2999"])
    assert time.perf_counter() - t < 0.5 and found


@pytest.mark.skipif(not os.environ.get("CURO_HIDDEN"), reason="needs the private session bus of scripts/check.sh")
def test_gnome_asks_over_the_bus(home):
    from gi.repository import Gio, GLib

    from curo_desktop.dbus import NAME, SEARCH_PATH, Bus

    Cache().put("tasks", {"uid": "t1", "title": "Walk the dog", "status": "active"})
    bus = Bus(lambda: None, config.load, lambda: None)
    bus.start()
    conn = Gio.bus_get_sync(Gio.BusType.SESSION)
    for _ in range(50):
        if bus.conn:
            break
        time.sleep(0.1)
    ids = conn.call_sync(NAME, SEARCH_PATH, "org.gnome.Shell.SearchProvider2", "GetInitialResultSet",
                         GLib.Variant("(as)", (["walk"],)), None, Gio.DBusCallFlags.NONE, 5000).unpack()[0]
    assert ids == ["task:t1"]
    metas = conn.call_sync(NAME, SEARCH_PATH, "org.gnome.Shell.SearchProvider2", "GetResultMetas",
                           GLib.Variant("(as)", (ids,)), None, Gio.DBusCallFlags.NONE, 5000).unpack()[0]
    assert metas[0]["name"] == "Walk the dog"
    bus.stop()
