"""What makes the service sync at once instead of at its next round: the computer waking from suspend (logind's
PrepareForSleep), the network coming back or changing (GLib's network monitor, which follows NetworkManager or the kernel),
and, as a fallback where neither can be heard, a jump of the wall clock against the monotonic one (the monotonic clock
stands still while the computer sleeps). Bursts are folded into one wake: a network change often comes three times in a row.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

QUIET = 3.0  # seconds: wakes closer together than this are one
JUMP = 30.0  # seconds the wall clock may run ahead of the monotonic one before it counts as a sleep


class Waker:
    """Folds bursts of reasons into one call of `on_wake(reason)`; the first reason of a burst is the one given."""

    def __init__(self, on_wake: Callable[[str], None], clock: Callable[[], float] = time.monotonic):
        self.on_wake, self.clock = on_wake, clock
        self.last = -QUIET * 10

    def __call__(self, reason: str) -> bool:
        now = self.clock()
        if now - self.last < QUIET:
            return False
        self.last = now
        self.on_wake(reason)
        return True


class SleepClock:
    """The fallback: `slept()` is true once after the computer slept, read from the two clocks."""

    def __init__(self, wall: Callable[[], float] = time.time, mono: Callable[[], float] = time.monotonic):
        self.wall, self.mono = wall, mono
        self.at = (wall(), mono())

    def slept(self) -> bool:
        w, m = self.wall(), self.mono()
        gap = (w - self.at[0]) - (m - self.at[1])
        self.at = (w, m)
        return gap > JUMP


class Events:
    """Listens on its own GLib loop; any failure (no system bus, no logind) leaves the clock fallback to do the job."""

    def __init__(self, wake: Waker):
        self.wake = wake
        self.loop = None
        self.heard: list[str] = []  # what could be listened to, for `curo doctor`

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="events").start()

    def _run(self) -> None:
        try:
            from gi.repository import Gio, GLib
        except ImportError:
            return
        ctx = GLib.MainContext.new()
        ctx.push_thread_default()
        try:
            system = Gio.bus_get_sync(Gio.BusType.SYSTEM)
            system.signal_subscribe("org.freedesktop.login1", "org.freedesktop.login1.Manager", "PrepareForSleep",
                                    "/org/freedesktop/login1", None, Gio.DBusSignalFlags.NONE,
                                    lambda _c, _s, _p, _i, _n, args: None if args.unpack()[0] else self.wake("woke"))
            self.heard.append("sleep")
        except Exception:  # noqa: BLE001  no system bus here: the clock fallback still notices a sleep
            pass
        try:
            monitor = Gio.NetworkMonitor.get_default()
            monitor.connect("network-changed", lambda _m, available: available and self.wake("network"))
            self.heard.append("network")
        except Exception:  # noqa: BLE001
            pass
        self.loop = GLib.MainLoop(ctx)
        self.loop.run()

    def stop(self) -> None:
        if self.loop:
            self.loop.quit()
