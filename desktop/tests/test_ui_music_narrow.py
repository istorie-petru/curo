"""Music narrows like the other apps: at 360 px nothing asks for more width than the window has (the player bar and the
header used to hold it at 1008 px), the sidebar folds behind a button and comes back when the window widens."""

import time

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402


def settle(seconds=0.6):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.01)


def test_music_fits_a_narrow_window(monkeypatch):
    monkeypatch.setenv("CURO_AUDIO_SINK", "fakesink")
    from curo_desktop.gui import sound as SND

    Adw.init()
    app = SND.SoundApp()
    app.set_application_id("org.curo.TestMusicNarrow")  # the speed test registers org.curo.Music in this process too
    app.register(None)
    win = app.window()
    win.set_default_size(1180, 760)
    win.present()
    settle()
    assert not win.split.get_collapsed()
    for key in ("home", "albums", "songs"):
        win.set_default_size(360, 760)
        win.go(key)
        settle()
        need = win.get_content().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
        assert need <= 360, f"{key} asks for {need} px in a 360 px window"
        assert win.split.get_collapsed() and not win.split.get_show_sidebar()
    win.set_default_size(1180, 760)
    settle(1.0)
    assert not win.split.get_collapsed() and win.split.get_show_sidebar(), "wide again, the sidebar is back"
    win.destroy()
