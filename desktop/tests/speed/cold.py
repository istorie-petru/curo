"""Prints how long from this process starting until a window is on screen: Curo's (`curo`) or a bare libadwaita one
(`bare`), so the test can tell Curo's own share from GNOME's."""
import sys
import time

t0 = time.perf_counter()
import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

if sys.argv[1] == "curodav":
    from curo_desktop.gui.window import App

    app = App()
    make = lambda a: a.win()  # noqa: E731
else:
    app = Adw.Application(application_id="org.curo.Bare")
    make = lambda a: Adw.ApplicationWindow(application=a, content=Gtk.Label(label="x"))  # noqa: E731


def activate(a):
    win = make(a)
    win.present()

    def check():
        if win.get_mapped():
            print(f"{time.perf_counter() - t0:.4f}")
            a.quit()
            return False
        return True

    GLib.timeout_add(1, check)


app.connect("activate", activate)
app.run([])
