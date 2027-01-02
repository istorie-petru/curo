"""Settings the window offers really change what the service does."""
from datetime import datetime

from curo_desktop.config import Config
from curo_desktop.secretary import reminders


def test_dnd_schedule(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.secretary import dnd

    class Fake:  # never GNOME's real setting
        def __init__(self): self.on = True; self.sets = []
        def banners(self): return self.on
        def set_banners(self, on): self.on = on; self.sets.append(on)

    cfg = Config(quiet_hours=True, dnd_from="22:30", dnd_to="07:00")
    gs = Fake()
    assert dnd.window_start(cfg, datetime(2026, 12, 24, 6, 59)) == datetime(2026, 12, 23, 22, 30)
    assert dnd.window_start(cfg, datetime(2026, 12, 24, 7, 0)) is None
    assert dnd.tick(cfg, datetime(2026, 12, 24, 21, 0), gs) == "" and gs.on
    assert dnd.tick(cfg, datetime(2026, 12, 24, 22, 30), gs) == "on" and not gs.on
    assert dnd.tick(cfg, datetime(2026, 12, 24, 23, 0), gs) == "" and gs.sets == [False]
    assert dnd.tick(cfg, datetime(2026, 12, 25, 7, 0), gs) == "off" and gs.on
    # turned off by hand in the night: left alone, and not turned on again that night
    dnd.tick(cfg, datetime(2026, 12, 25, 22, 30), gs)
    gs.on = True
    assert dnd.tick(cfg, datetime(2026, 12, 25, 23, 0), gs) == "" and gs.on
    assert dnd.tick(cfg, datetime(2026, 12, 26, 7, 0), gs) == "" and gs.on
    # already on by hand before the night: not ours, so not switched off in the morning
    gs.on = False
    dnd.tick(cfg, datetime(2026, 12, 26, 22, 30), gs)
    assert dnd.tick(cfg, datetime(2026, 12, 27, 7, 0), gs) == "" and not gs.on
    # the schedule turned off inside the hours puts back what was ours
    gs.on = True
    dnd.tick(cfg, datetime(2026, 12, 27, 23, 0), gs)
    assert not gs.on
    assert dnd.tick(Config(quiet_hours=False), datetime(2026, 12, 27, 23, 5), gs) == "off" and gs.on


def test_reminder_kinds_can_be_turned_off(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.cache import Cache

    c = Cache()
    c.put("tasks", {"uid": "t", "title": "Due", "due_at": "2026-12-23T10:00:00", "status": "active"})
    c.put("events", {"uid": "e", "title": "Meet", "start_at": "2026-12-23T10:10:00", "reminders": [10]})
    now = datetime(2026, 12, 23, 10, 5)
    assert {r["kind"] for r in reminders.due(c, now, Config())} == {"tasks", "events"}
    assert {r["kind"] for r in reminders.due(c, now, Config(remind_tasks=False))} == {"events"}
    assert reminders.due(c, now, Config(remind_tasks=False, remind_events=False)) == []


def test_habits_go_to_the_server_as_made_changed_paused(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.cache import Cache
    from curo_desktop.secretary import sync

    calls = []

    class T:
        def request(self, method, path, query=None, body=None):
            calls.append((method, path, body))
            if method == "POST" and path == "/api/v1/habits":
                return {"uid": "srv1", "title": body["title"]}
            if method == "PATCH":
                return {"uid": path.rsplit("/", 1)[1], "archived": bool(body.get("archived"))}
            return {"uid": path.split("/")[4], "title": "x"}

    class A:
        t = T()

        def set_habit_day(self, uid, day, body):
            calls.append(("PUT", f"/api/v1/habits/{uid}/days/{day}", body))

    c = Cache()
    h = c.create("habits", {"title": "Stretch", "repeat": {"every": "day"}})
    c.change("habits", h["uid"], {"title": "Stretch well"})
    c.pause_habit(h["uid"], "2027-01-01")
    c.change("habits", h["uid"], {"archived": True})
    assert sync.push(A(), c) == {"sent": 4, "dropped": 0}
    assert calls[0] == ("POST", "/api/v1/habits", {"title": "Stretch", "repeat": {"every": "day"}})
    assert calls[1] == ("PATCH", "/api/v1/habits/srv1", {"title": "Stretch well"})
    assert calls[2] == ("POST", "/api/v1/habits/srv1/pause", {"end": "2027-01-01"})
    assert calls[3] == ("PATCH", "/api/v1/habits/srv1", {"archived": True})
    assert c.get("habits", "srv1") is None  # archived: off the list, kept on the server


def test_every_setting_is_used_and_survives_a_restart(tmp_path, monkeypatch):
    """Audit 7.1/7.2: each setting is read by the code it steers, and every value comes back as saved."""
    import dataclasses
    import re
    from pathlib import Path

    from curo_desktop import config

    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    src = Path(config.__file__).parent
    code = "\n".join(p.read_text() for p in src.rglob("*.py") if p.name != "config.py")
    prefixes = set(re.findall(r'"([a-z]+_)" \+', code))  # getattr(cfg, "curoread_" + key) reads curoread_<key> for each key it names

    def read_by_prefix(name):
        return any(name.startswith(p) and f'"{name[len(p):]}"' in code for p in prefixes)

    unused = [f.name for f in dataclasses.fields(config.Config)
              if not re.search(rf"\.{f.name}\b|\b{f.name}=|\"{f.name}\"", code) and not read_by_prefix(f.name)]
    assert unused == [], f"settings nothing reads: {unused}"
    changed = {}
    for f in dataclasses.fields(config.Config):
        v = getattr(config.Config(), f.name)
        changed[f.name] = (not v if isinstance(v, bool) else v + 1 if isinstance(v, (int, float)) else
                           {**v, "x": "keep" if f.name == "folders" else False} if isinstance(v, dict) else
                           [*v, "changed"] if isinstance(v, list) else v + "-changed")
    config.save(config.Config(**changed))
    again = config.load()
    assert {k: getattr(again, k) for k in changed} == changed
