from __future__ import annotations

import sys
import time

from curo.app import prepare
from curo.contract import Worker

from helpers import plugin


def _sleeper(ctx):
    return [sys.executable, "-c", "import time; time.sleep(60)"]


def _wait(predicate, seconds=5.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_worker_follows_its_plugin_switch_and_comes_back(settings):
    runtime = prepare(settings, [plugin("track", workers=(Worker("index", _sleeper),))])
    sup = runtime.supervisor
    try:
        sup.start_enabled()
        assert sup.running() == []
        runtime.switch("track", True)
        assert sup.running() == ["track:index"]
        sup._running["track:index"].kill()
        assert _wait(lambda: sup._running["track:index"].poll() is not None)
        assert sup.supervise() == ["track:index"]
        assert sup.running() == ["track:index"]
        runtime.switch("track", False)
        assert sup.running() == []
    finally:
        sup.stop_all()
