"""Desktop notifications through the freedesktop service GNOME's notification center shows. With buttons when `notify-send`
(libnotify 0.8+) is there: it waits for the click in a thread and hands the chosen action back. Without a session bus (a
server, SSH) notifications are skipped quietly; the activity log still has everything."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from typing import Callable

APP = "Curodesk"


def available() -> bool:
    return bool(os.environ.get("DBUS_SESSION_BUS_ADDRESS")) and bool(shutil.which("notify-send"))


def send(title: str, body: str = "", actions: dict[str, str] | None = None, on_action: Callable[[str], None] | None = None,
         urgency: str = "normal", icon: str = "x-office-calendar") -> bool:
    """Shows one notification. `actions` maps an action key to its button label; the clicked key goes to `on_action`."""
    if not available():
        return False
    cmd = ["notify-send", "--app-name", APP, "--urgency", urgency, "--icon", icon]
    if actions:
        cmd += [f"--action={key}={label}" for key, label in actions.items()] + ["--wait"]
    cmd += [title, body]

    def run() -> None:
        try:
            done = subprocess.run(cmd, capture_output=True, timeout=None if actions else 10)
        except (OSError, subprocess.SubprocessError):
            return
        chosen = done.stdout.decode().strip()
        if chosen and on_action:
            on_action(chosen)

    if actions:
        threading.Thread(target=run, daemon=True).start()
    else:
        run()
    return True
