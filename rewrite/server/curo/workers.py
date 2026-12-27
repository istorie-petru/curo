"""Runs the worker processes that enabled plugins declare, and keeps them alive.

Curotrack and its plugins run this way (a process of their own inside Curo, never installed alone). A worker starts when its
plugin is on and the app runs, stops when the plugin is turned off or the app stops, and is started again with a growing
wait (supervise.Backoff) if it dies by itself. Its log lines join the shell's log (log.relay).
"""

from __future__ import annotations

import os
import subprocess
import threading
from typing import IO, Callable

from . import supervise
from .log import PIPE, get_logger, relay
from .contract import Context, Worker

logger = get_logger(__name__)


class Supervisor:
    def __init__(self, contexts: Callable[[], dict[str, Context]], is_on: Callable[[str], bool]) -> None:
        self._contexts = contexts
        self._is_on = is_on
        self._running: dict[str, subprocess.Popen] = {}
        self._backoffs: dict[str, supervise.Backoff] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _name(key: str, worker: Worker) -> str:
        return f"{key}:{worker.name}"

    def running(self) -> list[str]:
        return sorted(n for n, p in self._running.items() if p.poll() is None)

    def _start_one(self, ctx: Context, worker: Worker) -> bool:
        name = self._name(ctx.key, worker)
        process = self._running.get(name)
        if process is not None and process.poll() is None:
            return False
        try:
            env = {**os.environ, PIPE: "1", **(worker.env(ctx) if worker.env else {})}
            process = subprocess.Popen(list(worker.command(ctx)), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.PIPE, cwd=ctx.folder if ctx.folder.is_dir() else None)
        except OSError:
            logger.exception("Worker %s did not start", name)
            return False
        self._running[name] = process
        threading.Thread(target=self._listen, args=(name, process.stderr), daemon=True, name=f"log-{name}").start()
        return True

    @staticmethod
    def _listen(name: str, stderr: IO[bytes]) -> None:
        with stderr:
            for line in stderr:
                relay(name, line.decode("utf-8", "replace"))

    def _stop_name(self, name: str) -> None:
        process = self._running.pop(name, None)
        self._backoffs.pop(name, None)
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    def sync(self, key: str) -> None:
        """Brings one plugin's workers in line with its switch."""
        ctx = self._contexts().get(key)
        if ctx is None:
            return
        with self._lock:
            for worker in ctx.plugin.workers:
                if self._is_on(key):
                    self._start_one(ctx, worker)
                else:
                    self._stop_name(self._name(key, worker))

    def start_enabled(self) -> None:
        for key in self._contexts():
            self.sync(key)

    def stop_all(self) -> None:
        with self._lock:
            for name in list(self._running):
                self._stop_name(name)

    def supervise(self) -> list[str]:
        """Called every minute: starts again a worker that died by itself. Returns the names started again."""
        revived = []
        with self._lock:
            contexts = self._contexts()
            for name, process in list(self._running.items()):
                if process.poll() is None:
                    self._backoffs.pop(name, None)
                    continue
                key, wname = name.split(":", 1)
                ctx = contexts.get(key)
                worker = next((w for w in ctx.plugin.workers if w.name == wname), None) if ctx else None
                if worker is None or not self._is_on(key):
                    self._running.pop(name, None)
                    continue
                backoff = self._backoffs.setdefault(name, supervise.Backoff())
                if not backoff.ready():
                    continue
                logger.warning("Worker %s stopped by itself; starting it again", name)
                self._running.pop(name, None)
                if self._start_one(ctx, worker):
                    backoff.failed()  # counts the death; a worker that stays up resets it on the next pass
                    revived.append(name)
        return revived
