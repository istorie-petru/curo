"""Audit section 2 (docs/AUDIT.md): the secretary window's edges that the other window tests leave out."""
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

_n = iter(range(100))


def _win(monkeypatch, paired=False):
    from curo_desktop import config
    from curo_desktop.gui import window as W

    if paired:
        cfg = config.load()
        cfg.server = "http://127.0.0.1:9"
        config.save(cfg)
    Adw.init()
    app = Adw.Application(application_id=f"org.curo.Audit{next(_n)}")
    app.register(None)
    win = W.Window(app)
    toasts = []
    monkeypatch.setattr(win, "toast", lambda text, undo=None: toasts.append((text, undo)))
    return W, win, toasts


def test_every_level_change_and_its_undo(monkeypatch):
    W, win, toasts = _win(monkeypatch)
    win.cache.put("tasks", {"uid": "t", "title": "Read", "status": "active"})
    for frm in [k for k, *_ in W.LEVELS]:
        for to in [k for k, *_ in W.LEVELS if k != frm]:
            win.cache.change("tasks", "t", {"status": frm})
            toasts.clear()
            win.set_level("t", to)
            assert win.cache.get("tasks", "t")["status"] == to
            text, undo = toasts[-1]
            assert text.startswith(W.LEVEL[to][0]) and undo
            undo()
            assert win.cache.get("tasks", "t")["status"] == frm, (frm, to)
    toasts.clear()
    win.set_level("t", win.cache.get("tasks", "t")["status"])
    assert not toasts, "the same level again changes nothing"


def test_the_toast_comes_only_once_the_server_answered(monkeypatch):
    from curo_desktop.api import Unreachable

    W, win, toasts = _win(monkeypatch, paired=True)
    jobs = []
    monkeypatch.setattr(W, "background", lambda work, done=None: jobs.append((work, done)))
    win.cache.put("tasks", {"uid": "t", "title": "Read", "status": "active"})
    win.set_level("t", "done")
    assert not toasts, "nothing said before the server has it"
    _work, done = jobs.pop()
    done(None, Unreachable("down"))
    assert toasts[-1][0].startswith("Not sent yet") and toasts[-1][1], "offline: said plainly, Undo still there"
    win.set_level("t", "active")
    win.set_level("t", "waiting")
    _work, done = jobs.pop()
    done({"sent": 1, "dropped": 0}, None)
    assert toasts[-1][0] == "To Do: Read", "one change at a time, each said once sent"
    _work, done = jobs.pop()  # the change made while the first was on its way goes next
    done({"sent": 1, "dropped": 0}, None)
    assert toasts[-1][0] == "Waiting: Read" and not jobs


def test_an_event_past_midnight_and_an_all_day_event(monkeypatch):
    W, win, _ = _win(monkeypatch)
    win.cache.put("events", {"uid": "e", "title": "Party", "start_at": "2027-01-10T22:00:00", "end_at": "2027-01-11T01:30:00",
                             "all_day": False})
    ev = W.NewItem(win, "event", item=win.cache.get("events", "e"))
    assert ev.ends.value == W.datetime(2027, 1, 11, 1, 30)
    ev.what.set_text("Party!")
    assert ev.go.get_sensitive(), "ending after midnight is fine"
    ev.save()
    assert win.cache.get("events", "e")["end_at"] == "2027-01-11T01:30:00"
    win.cache.put("events", {"uid": "d", "title": "Trip", "start_at": "2027-01-12T00:00:00", "end_at": "2027-01-14T00:00:00",
                             "all_day": True})
    win.fill_upcoming()
    trip = W.NewItem(win, "event", item=win.cache.get("events", "d"))
    trip.what.set_text("Trip north")
    trip.save()
    e = win.cache.get("events", "d")
    assert e["all_day"] and e["start_at"][:10] == "2027-01-12" and e["end_at"][:10] == "2027-01-14", e


class _Rect:
    def __init__(self, inside):
        self.inside = inside

    def contains_point(self, _p):
        return self.inside


def test_a_click_outside_closes_but_asks_first_when_something_was_typed(monkeypatch):
    W, win, _ = _win(monkeypatch)
    win.cache.put("tasks", {"uid": "t", "title": "Grade", "status": "active"})
    asked, closed = [], []
    monkeypatch.setattr(W, "confirm", lambda d, heading, *a: asked.append(heading))

    class G:
        def set_state(self, _s):
            pass

    for typed in (False, True):
        ed = W.NewItem(win, "task", item=win.cache.get("tasks", "t"))
        if typed:
            ed.what.set_text("Grade essays")
        monkeypatch.setattr(ed, "close", lambda typed=typed: closed.append(typed))
        monkeypatch.setattr(ed.get_child(), "compute_bounds", lambda _w: (True, _Rect(False)))
        monkeypatch.setattr(win, "get_visible_dialog", lambda ed=ed: ed)
        win.click_outside(G(), 1, 1, 1)
    assert closed == [False] and asked == ["Discard changes?"]


def test_every_dialog_has_its_size():
    import inspect

    from curo_desktop.gui import settings, window, window_habits

    dialogs = [c for m in (window, window_habits, settings) for _, c in inspect.getmembers(m, inspect.isclass)
               if issubclass(c, Adw.Dialog) and not issubclass(c, Adw.PreferencesDialog) and c.__module__ == m.__name__]
    assert len(dialogs) >= 5
    for c in dialogs:
        assert "sized(self" in inspect.getsource(c), c.__name__
