"""The bell every desktop app has beside its menu: notifications (one per key, read, cleared) and processes (progress, a
short load leaving no card, failures staying and told once), and the button's count and busy dot."""

import time

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib  # noqa: E402

from curo_desktop.gui.bell import Board, when_text  # noqa: E402


def settle(seconds=0.1):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)


def test_a_note_with_a_key_replaces_the_one_before_and_stays_read_if_unchanged():
    b = Board()
    b.note("Offline", "kept list", key="offline")
    b.read()
    b.note("Offline", "kept list", key="offline")  # the same again: still one, still read
    assert len(b.notes) == 1 and b.unread == 0
    b.note("Offline", "kept list, 3 changes wait", key="offline")
    assert len(b.notes) == 1 and b.unread == 1
    b.note("Not saved", "disk full", problem=True)
    assert b.unread == 2 and b.notes[0].title == "Not saved"
    b.drop("offline")
    assert [n.title for n in b.notes] == ["Not saved"]
    b.read(b.notes[0])
    b.clear_read()
    assert not b.notes


def test_processes_progress_and_what_stays():
    b = Board()
    quick = b.start("Loading books", key="library")
    assert b.running == 1 and b.start("Loading books", key="library") is quick, "a second start of the same work joins it"
    quick.finish()
    assert not b.runs, "a short load that ends well leaves no card"

    long = b.start("Keeping 3 offline", total=3, keep=True)
    long.step(done=2, note="Akira 2")
    assert (long.done, long.total, long.note) == (2, 3, "Akira 2")
    long.finish("3 kept offline")
    assert b.runs == [long] and long.state == "finished" and b.running == 0

    failed = []
    b.on_failed.append(failed.append)
    bad = b.start("Refreshing the shelves", key="refresh")
    bad.fail("Server not reached")
    settle()
    assert bad in b.runs and bad.state == "failed" and failed == [bad], "a failure stays and is told once"
    bad.finish()  # already ended: nothing changes
    assert bad.state == "failed"
    b.clear_finished()
    assert not b.runs


def test_listeners_hear_once_on_the_main_loop_and_threads_may_feed_it():
    import threading

    b = Board()
    heard = []
    b.listen(lambda: heard.append(b.running))
    run = b.start("Reading the music folder")
    threading.Thread(target=lambda: [run.step(note=f"{n} songs") for n in range(50)]).start()
    time.sleep(0.05)
    settle()
    assert 1 <= len(heard) <= 3, "many changes, few repaints"


def test_when_text():
    import locale
    from datetime import datetime

    was = locale.setlocale(locale.LC_TIME)
    locale.setlocale(locale.LC_TIME, "C")  # the month is the desktop's own language: GTK sets it from LC_TIME, Romanian says "dec"
    try:
        _when_text_in_english()
    finally:
        locale.setlocale(locale.LC_TIME, was)


def _when_text_in_english():
    from datetime import datetime

    now = datetime(2026, 12, 26, 15, 0)
    assert when_text(datetime(2026, 12, 26, 14, 5), now) == "14:05"
    assert when_text(datetime(2026, 12, 3, 9, 30), now) == "3 Dec, 09:30"


def test_the_button_shows_the_count_and_a_dot_while_working():
    from gi.repository import Gtk

    if not Gtk.init_check():
        pytest.skip("no display")
    from curo_desktop.gui.bell import BellButton

    b = Board()
    button = BellButton(b)
    settle()
    assert not button.count.get_visible() and not button.busy.get_visible()
    b.note("Offline", key="offline")
    run = b.start("Syncing")
    settle()
    assert button.count.get_visible() and button.count.get_label() == "1" and button.busy.get_visible()
    run.finish()
    b.read()
    settle()
    assert not button.count.get_visible() and not button.busy.get_visible()
    button.tab = "runs"
    run = b.start("Syncing", keep=True)
    run.fail("Server not reached")
    button.fill()
    cards = []
    child = button.list.get_first_child()
    while child is not None:
        cards.append(child)
        child = child.get_next_sibling()
    assert len(cards) == 1 and "cb-card" in cards[0].get_css_classes()
