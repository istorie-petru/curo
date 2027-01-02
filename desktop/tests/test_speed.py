"""Speed and memory limits. They run only on the hidden display with a private session bus, as scripts/check.sh starts them,
so nothing appears on a real desktop: with every local check, and in CI once a week apart from the other tests, at a shared
runner's limits (.github/workflows/desktop-speed.yml). CURO_SPEED=off leaves them out; CURO_LIMIT_* and CURO_SPEED_PAUSE set
the limits and a rest before each measure.

Limits: the main window built and drawn in 0.3 s, Curo's own share of starting the window (above a bare libadwaita
window) under 0.15 s, a Sound page or search results with 3000 songs in 0.2 s, matching 3000
songs in 20 ms, and
the window process under 250 MB resident.
"""

import os
import time

import pytest

if not os.environ.get("BROADWAY_DISPLAY") or not os.environ.get("CURO_HIDDEN"):
    pytest.skip("speed limits run on the hidden display only (scripts/check.sh)", allow_module_level=True)
if os.environ.get("CURO_SPEED", "on") == "off":
    pytest.skip("speed limits turned off (CURO_SPEED=off)", allow_module_level=True)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib  # noqa: E402

WINDOW_S = float(os.environ.get("CURO_LIMIT_WINDOW", "0.3"))
PAGE_S = float(os.environ.get("CURO_LIMIT_PAGE", "0.2"))
SEARCH_S = float(os.environ.get("CURO_LIMIT_SEARCH", "0.02"))
OWN_START_S = float(os.environ.get("CURO_LIMIT_START", "0.15"))
RSS_MB = float(os.environ.get("CURO_LIMIT_RSS", "250"))
SONGS = 3000
PAUSE_S = float(os.environ.get("CURO_SPEED_PAUSE", "0"))  # a rest before each measure, on a shared machine


@pytest.fixture(autouse=True)
def _rest():
    if PAUSE_S:
        time.sleep(PAUSE_S)


def settle(seconds=0.05):
    """Lets GTK lay out and draw what is waiting."""
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)


def drawn(widget, limit=2.0):
    """Waits until the widget is on screen and GTK has nothing left to do for it."""
    ctx = GLib.MainContext.default()
    end = time.monotonic() + limit
    while time.monotonic() < end and not widget.get_mapped():
        ctx.iteration(True)
    while ctx.pending():
        ctx.iteration(False)


def best_of(n, fn):
    times = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t)
    return min(times)


def rss_mb() -> float:
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


def test_the_window_opens_fast_and_stays_small():
    from curo_desktop.gui import window as W

    Adw.init()
    app = Adw.Application(application_id="org.curo.SpeedTest")
    app.register(None)
    W.Window(app).destroy()  # the first one loads GTK's theme and icons once, as any GNOME app does at start
    settle()

    def open_one():
        win = W.Window(app)
        win.present()
        drawn(win)
        win.destroy()

    took = best_of(3, open_one)
    assert took < WINDOW_S, f"the window took {took:.3f} s (limit {WINDOW_S})"
    assert rss_mb() < RSS_MB, f"{rss_mb():.0f} MB resident (limit {RSS_MB})"


def _cold(which: str) -> float:
    import subprocess
    import sys
    from pathlib import Path

    here = Path(__file__).parent
    env = dict(os.environ, PYTHONPATH=str(here.parent / "src"))
    out = subprocess.run([sys.executable, str(here / "speed" / "cold.py"), which], capture_output=True, text=True, timeout=30,
                         env=env)
    return float(out.stdout.strip().splitlines()[-1])


def test_curodav_adds_little_to_gnomes_own_start():
    """From launch to on screen, against a bare libadwaita window started the same way (GTK's own start is most of it)."""
    bare = min(_cold("bare") for _ in range(3))  # the best of three: a busy machine slows one start, not all
    ours = min(_cold("curo") for _ in range(3))
    assert ours - bare < OWN_START_S, f"Curo took {ours:.3f} s against {bare:.3f} s for a bare window (limit +{OWN_START_S})"


def _fill(lib, n=SONGS):
    with lib.conn:
        lib.conn.executemany(
            "INSERT OR REPLACE INTO tracks (key, path, title, artist, album, albumartist, track, year, genre, duration, mtime)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [(f"file:/music/{i}.ogg", f"/music/{i}.ogg", f"Song {i}", f"Artist {i % 150}", f"Album {i % 300}",
              f"Artist {i % 150}", i % 12 + 1, str(1970 + i % 50), ("Rock", "Jazz", "Folk", "Pop")[i % 4], 200.0, 1.0)
             for i in range(n)])
    lib.gen += 1


def test_a_sound_page_with_3000_songs_opens_fast(monkeypatch):
    monkeypatch.setenv("CURO_AUDIO_SINK", "fakesink")
    from curo_desktop.gui import sound as SND

    app = SND.SoundApp()
    app.register(None)
    _fill(app.lib)
    win = app.window()
    win.present()
    settle()
    for key in ("songs", "albums", "artists", "genres"):
        win.pages.clear()  # a first visit, not the kept page

        def go(key=key):
            win.pages.clear()
            win.go(key)
            settle(0.0)

        took = best_of(3, go)
        assert took < PAGE_S, f"Sound's {key} page took {took:.3f} s (limit {PAGE_S})"
    from curo_desktop.gui.sound import matches

    tracks = app.lib.tracks()
    took = best_of(5, lambda: [t for t in tracks if matches(t, "song 12")])
    assert took < SEARCH_S, f"searching {SONGS} songs took {took * 1000:.0f} ms (limit {SEARCH_S * 1000:.0f})"

    def typed():
        win.search("song 12")
        settle(0.0)

    took = best_of(3, typed)
    assert took < PAGE_S, f"search results took {took:.3f} s to show (limit {PAGE_S})"
    if app.mpris:
        app.mpris.stop()
    win.destroy()
