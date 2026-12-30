"""The background service (`curo service run`, started by the systemd user unit): keeps everything in step while no window
is open.

Every few minutes (config.sync_minutes, and right away when woken): GNOME edits -> outbox, outbox -> server, server -> cache,
cache -> GNOME, folders checked through the delete fuse (also ~10 s after inotify sees a change). Every 20 seconds: reminders. Writes status.json for the command line, the text
interface and (later) the GNOME window. One service per user (a lock file). SIGTERM stops it and Curo's Syncthing cleanly.
"""

from __future__ import annotations

import fcntl
import json
import os
import signal
import subprocess
import threading
import time
from datetime import datetime
from typing import Any

from . import activity, config, notify, paths, tokens
from .api import AuthError, Unreachable, connect
from .cache import Cache
from .secretary import dnd, reminders
from .secretary import sync as secretary


OFFLINE_NOTICE_MIN = 10  # minutes out of reach before the one notification: a short dip says nothing


def installed_mark() -> tuple[int, int] | None:
    """Which copy of Curodesk is installed: an update writes new files, so their inode and time change."""
    import curo_desktop

    try:
        st = os.stat(curo_desktop.__file__)
        return (st.st_ino, st.st_mtime_ns)
    except OSError:
        return None


def status_file():
    return paths.state_dir() / "status.json"


def read_status() -> dict[str, Any]:
    try:
        return json.loads(status_file().read_text())
    except (OSError, ValueError):
        return {}


_STATUS_LOCK = __import__("threading").Lock()


def _write_status(**fields: Any) -> None:
    with _STATUS_LOCK:  # the loop and the status thread both write: one read-change-write at a time
        current = read_status()
        current.update(fields, updated=datetime.now().isoformat(timespec="seconds"), pid=os.getpid())
        tmp = status_file().with_suffix(f".{__import__('threading').get_native_id()}.tmp")
        tmp.write_text(json.dumps(current, indent=2, ensure_ascii=False))
        os.replace(tmp, status_file())


def wake_file():
    return paths.runtime_dir() / "wake"


def wake() -> None:
    """Asks a running service to sync now (the CLI and TUI call this after an edit)."""
    wake_file().touch()


def autostart_enabled() -> bool:
    """Whether the service starts with the session (the systemd user unit `curo service install` writes)."""
    try:
        out = subprocess.run(["systemctl", "--user", "is-enabled", "curo-desktop.service"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.stdout.strip() == "enabled"


def set_autostart(on: bool) -> str:
    """Turns starting with the session on or off; installs the user unit the first time."""
    from .cli import install_unit

    if on:
        if install_unit() == "skipped":
            return "Curodesk would start with your session (left alone in a throwaway home)"
        return "Curodesk starts with your session"
    subprocess.run(["systemctl", "--user", "disable", "--now", "curo-desktop.service"], capture_output=True, timeout=15, check=False)
    return "Curodesk no longer starts by itself"


class Service:
    def __init__(self):
        self.cfg = config.load()
        self.cache = Cache()
        self.stop = threading.Event()
        self.kick = threading.Event()
        self.bridge = None
        self.files = None  # the translator's bridge (FS-12), and the kinds it was made for
        self.files_kinds: tuple[str, ...] = ()
        self.syncthing = None
        self._bridge_error_said = False
        self._offline_said = False
        self._offline_notified = False
        self._offline_since = 0.0
        self._auth_said = False
        self.sound_asked = True  # the first round asks Curo for Sound's data at once
        self.watcher = None
        self.pipe = None
        self.woken = ""  # why the service was woken early (Events), said once in the activity log
        self.events = None
        self.bus = None
        from .events import SleepClock, Waker

        self.clock = time.monotonic
        self.waker = Waker(self.woken_by, clock=lambda: self.clock())
        self.sleep_clock = SleepClock()
        self.next_sync = 0.0
        self.next_tell = 0.0
        self.next_folders_look = 0.0
        self.status_thread = None

    def files_bridge(self, cfg):
        """Tasks and events as .ics files, for the kinds switched on in Settings, Files (all off by default)."""
        from .secretary import translator

        on = translator.kinds(cfg)
        where = getattr(cfg, "translator_dir", "")
        if on != self.files_kinds or where != getattr(self, "files_where", ""):
            self.files_where = where
            for kind in set(self.files_kinds) - set(on):
                translator.switched_off(kind)
            self.files, self.files_kinds = translator.bridge(self.cache, cfg), on
        return self.files

    def once(self) -> dict[str, Any]:
        """One full round. Never raises: problems become status and activity lines."""
        cfg = self.cfg = config.load()
        if not cfg.paired:
            _write_status(state="not_paired", message="Not paired yet: run curo pair")
            return {}
        api = connect(cfg.server, tokens.load())
        out: dict[str, Any] = {}
        if cfg.features.get("calendar") and self.bridge is None:
            try:
                from .secretary.eds import Bridge

                self.bridge = Bridge(self.cache)
            except Exception as exc:  # noqa: BLE001 - EDS missing or not running: the rest goes on
                if not self._bridge_error_said:
                    activity.log(f"GNOME's calendar and contacts are not reachable, so they are skipped: {exc}", "warning")
                    self._bridge_error_said = True
        try:
            if self.bridge:
                from .secretary.eds import Unavailable

                try:
                    out["from_gnome"] = self.bridge.collect()
                except Unavailable as exc:  # GNOME's side is out of reach: the server sync goes on without it
                    if not self._bridge_error_said:
                        activity.log(f"GNOME's calendar and contacts are skipped: {exc}", "warning")
                        self._bridge_error_said = True
                    self.bridge = None
            files = self.files_bridge(cfg)
            if files:
                out["from_files"] = files.collect()
            out["server"] = secretary.sync(api, self.cache, cfg)
            if self.bridge:
                out["to_gnome"] = self.bridge.publish()
            if files:
                out["to_files"] = files.publish()
            if self._offline_said:
                activity.log("The server is back; everything is sent")
                self._offline_said = self._offline_notified = False
            self._auth_said = False
            _write_status(state="ok", message="Everything is up to date", last_sync=datetime.now().isoformat(timespec="seconds"),
                          waiting=len(self.cache.outbox()))
        except secretary.Held as exc:
            _write_status(state="urgency", message=f"Sync stopped: {exc}", waiting=len(self.cache.outbox()))
        except Unreachable as exc:
            if not self._offline_said:
                activity.log(f"Working from this computer: {exc}. Edits wait and go when the server is back.", "warning")
                self._offline_said = True
                self._offline_since = self.clock()
            if (cfg.offline_notice and not self._offline_notified
                    and self.clock() - self._offline_since >= OFFLINE_NOTICE_MIN * 60):
                notify.send("Working offline", "Curodesk can't reach the server. Everything keeps working and is sent later.",
                            icon="network-offline-symbolic")
                self._offline_notified = True
            _write_status(state="offline", message="Server not reachable; working from this computer", waiting=len(self.cache.outbox()))
        except AuthError as exc:
            from . import connect as connecting

            if connecting.removed_on_server():
                _write_status(state="not_paired", message="Removed in Curodesk; connect again at home")
                notify.send("This computer was removed in Curodesk", "Connect again at home to sync.", icon="dialog-warning")
                return
            if not self._auth_said:  # said once, not every round
                activity.log(f"The server refused this computer's connection ({exc})", "error")
                self._auth_said = True
            _write_status(state="auth", message="The server refused this computer's connection")
        except Exception as exc:  # noqa: BLE001 - never let one bad round stop the service
            activity.log(f"Sync problem: {exc}", "error")
            _write_status(state="error", message=str(exc))
        try:
            from . import crash

            crash.send(api)
        except Exception:  # noqa: BLE001
            pass
        self.sound_round(api, cfg, out)
        self.folders_round(api)
        self.disk_check(cfg)
        return out

    def disk_check(self, cfg) -> None:
        """Rings once a day while the disk Curo syncs to is fuller than the setting allows (Settings, Files)."""
        import shutil

        if not cfg.disk_warn_percent:
            return
        from .files import folders

        try:
            du = shutil.disk_usage(folders.sync_disk())
        except OSError:
            return
        if du.free / du.total >= cfg.disk_warn_percent / 100:
            return
        day = datetime.now().date().isoformat()
        if self.cache.meta("disk_warned") == day:
            return
        self.cache.set_meta("disk_warned", day)
        from .files.fuse import size_words

        notify.send("The disk is almost full", f"{size_words(du.free)} free where Curodesk syncs.", icon="drive-harddisk-symbolic")

    def sound_round(self, api, cfg, out: dict[str, Any]) -> None:
        """Sound's likes, plays and playlist changes sent, and Curo's likes, playlists and mixes kept for it (Sound never
        goes online itself). A round of its own, so a calendar problem never holds Sound back."""
        from .music import sync as sound

        try:
            if sound.pending():
                out["sound"] = sound.flush(api)
                sound._pulled[0] = 0.0  # what was sent shows in the server's next answer
            if cfg.features.get("sound", True) and sound.pull(api, 0 if self.sound_asked else 300):
                out["sound_from_curodav"] = True
            self.sound_asked = False
            if cfg.features.get("sound", True) and getattr(cfg, "sound_latin", False):
                out["sound_latin_lyrics"] = sound.fetch_latin_lyrics(api)  # a few each round, kept for Sound offline
        except Unreachable:
            pass  # offline: the outbox waits, Sound shows what was kept
        except Exception as exc:  # noqa: BLE001
            activity.log(f"Sound: {exc}", "warning")

    def folders_round(self, api) -> None:
        if not any(mode == "keep" for mode in self.cfg.folders.values()):
            return
        if not self.cfg.server:  # disconnected: Curo's Syncthing has no one to sync with, and stays stopped
            if self.syncthing is not None:
                self.syncthing.stop()
                self.syncthing = None
            return
        try:
            from .files import folders
            from .files.syncthing import Syncthing

            self.syncthing = self.syncthing or Syncthing()
            if not self.syncthing.running():
                self.syncthing.start()
            folders.apply(api, self.syncthing, self.cfg)
            server = folders.sealed_or_none(self.cfg)
            if server is not None:
                folders.send_renames(server)  # names given here while offline
                try:
                    folders.server_volumes(server)  # names given on other computers
                except Exception:  # noqa: BLE001  offline or an older server
                    pass
            self.route_folders()
            self.check_folders()
        except Exception as exc:  # noqa: BLE001
            _write_status(folders_error=str(exc))
        self.mirror_round()

    def mirror_round(self) -> None:
        """Music, Books and Films by rsync at home, in a thread of its own: a first copy takes a while, and reminders and the
        other rounds go on meanwhile. One run at a time."""
        import threading

        from .files import mirrors_run

        if getattr(self, "_mirroring", None) and self._mirroring.is_alive():
            return

        def work() -> None:
            try:
                if mirrors_run.register(self.cfg):
                    mirrors_run.run(self.cfg)
            except Exception as exc:  # noqa: BLE001  said, and tried again next round
                activity.log(f"rsync: {exc}", "warning")

        self._mirroring = threading.Thread(target=work, name="curo-mirror", daemon=True)
        self._mirroring.start()

    def route_folders(self) -> None:
        """Home or away: starts the local end of the pipe once, then points Syncthing at the LAN or at the pipe."""
        from .files import folders
        from .files.pipe import Pipe

        if not folders.state().get("computer_id"):
            return
        if self.pipe is None:
            self.pipe = Pipe(self.cfg.server, folders.sealed(self.cfg))
            try:
                self.pipe.start()
            except OSError as exc:
                activity.log(f"The away pipe can't listen on 127.0.0.1:{self.pipe.port} ({exc})", "warning")
                self.pipe = None
                return
        folders.route(self.syncthing, self.pipe)

    def check_folders(self, busy: set[str] | None = None) -> None:
        """Curo's own scan round (Syncthing never scans by itself): the fuse looks first, then Syncthing sends."""
        from .files import folders
        from .files.watch import Watcher

        if self.watcher is None:
            self.watcher = Watcher()
        self.watcher.grace = max(5, int(self.cfg.grace_seconds))
        for kind, folder_id in (folders.state().get("folders") or {}).items():
            self.watcher.watch(folder_id, folders.local_path(kind))
        for kind, verdict in folders.check(self.syncthing, busy=busy if busy is not None else self.watcher.busy()):
            name = folders.LABELS.get(kind, kind)
            st = self.syncthing

            def answer(key: str, kind: str = kind, st=st) -> None:
                if key in ("yes", "restore"):
                    folders.resolve(st, kind, key, server=folders.sealed_or_none(self.cfg))
                    _write_status(folders=folders.status(st))

            notify.send(f"Curodesk paused {name}", f"{verdict.reason[:1].upper()}{verdict.reason[1:]}. Remove them on the server too, or bring them back?",
                        actions={"restore": "Restore", "yes": "Yes, remove"}, on_action=answer, urgency="critical", icon="dialog-warning")
        self.server_trips()
        _write_status(folders=folders.status(self.syncthing), server_link=folders.server_link(self.syncthing))

    def server_trips(self) -> None:
        """Folders the server's own fuse paused (a device deleted too much there): told once, with Restore / Yes."""
        from .files import folders

        if not folders.state().get("computer_id"):
            return
        try:
            server = folders.sealed(self.cfg)
            items = server.trips()
        except Exception:  # noqa: BLE001  offline or not paired: nothing to tell
            return
        told = set(json.loads(self.cache.meta("server_trips_told", "[]")))
        for t in items:
            key = f"{t['folder_id']}:{t['at']}"
            if key in told:
                continue
            told.add(key)

            def answer(choice: str, folder_id: str = t["folder_id"], server=server) -> None:
                if choice in ("yes", "restore"):
                    activity.log(server.answer_trip(folder_id, choice))

            notify.send(f"The server paused {t['label']}", f"{t['reason'][:1].upper()}{t['reason'][1:]}.",
                        actions={"restore": "Restore", "yes": "Yes, remove"}, on_action=answer, urgency="critical", icon="dialog-warning")
            activity.log(f"The server paused {t['label']}: {t['reason']}", "warning")
        self.cache.set_meta("server_trips_told", json.dumps(sorted(told)[-200:]))

    def woken_by(self, reason: str) -> None:
        """Woke from suspend or the network changed: sync now, home or away chosen again."""
        self.woken = reason
        self.kick.set()

    def step(self) -> None:
        """One turn of the loop (every 5 s): a round when it is time or something woke it, folders after inotify, reminders,
        Do Not Disturb, and what the bus tells GNOME. Separate from run() so a soak test can drive it on a fake clock."""
        woke = wake_file().exists()
        if woke:
            wake_file().unlink(missing_ok=True)
        if self.sleep_clock.slept():
            self.waker("woke")
        if self.woken:
            activity.log("Woke up; syncing now" if self.woken == "woke" else "The network changed; syncing now")
            self.woken = ""
        if woke or self.clock() >= self.next_sync or self.kick.is_set():
            self.kick.clear()
            self.once()
            self.next_sync = self.clock() + 60 * max(1, int(self.cfg.sync_minutes))
        if self.watcher and self.syncthing and self.watcher.take():
            try:
                self.check_folders()
            except Exception as exc:  # noqa: BLE001
                _write_status(folders_error=str(exc))
        if self.syncthing and self.clock() >= self.next_folders_look and not self.status_thread:
            self.next_folders_look = self.clock() + 15
            self.look_at_folders()
        if self.cfg.features.get("notifications"):
            reminders.fire(self.cache, wake=self.kick.set, cfg=self.cfg)
        try:
            dnd.tick(self.cfg)
        except Exception as exc:  # noqa: BLE001  Do Not Disturb is a nicety: never stop the service for it
            activity.log(f"Do Not Disturb: {exc}", "warning")
        if self.bus and self.clock() >= self.next_tell:
            self.next_tell = self.clock() + 10
            self.bus.changed()
            try:
                from .files import folders

                folders.sidebar(self.cfg)
            except Exception:  # noqa: BLE001  the sidebar is a nicety
                pass

    def look_at_folders(self) -> bool:
        """Secretary's rows follow Syncthing between rounds, and while a round is busy (István, 2026-12-27: the volume
        screen stood still while a big Music folder came in, the loop held by its scan). Local calls only. Answers whether
        a folder is syncing, so the thread looks again sooner."""
        from .files import folders

        try:
            if not (self.syncthing and self.syncthing.running()):
                return False
            rows = folders.status(self.syncthing)
            host = folders.state().get("server_host") or ""
            _write_status(folders=rows, server_link=folders.server_link(self.syncthing), link_mbit=folders.link_mbit(host) if host else 0)
            return any(str(r.get("state") or "").startswith("Syncing") for r in rows)
        except Exception:  # noqa: BLE001  the next look writes them again
            return False

    def watch_folders(self) -> None:
        while not self.stop.is_set():
            self.stop.wait(3 if self.look_at_folders() else 15)

    def run(self) -> None:
        lock = open(paths.runtime_dir() / "service.lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("Curodesk's service is already running") from None
        from . import crash

        crash.install("desktop-service")
        if crash.started():
            notify.send("Curodesk's service keeps stopping", "It started again by itself. curo doctor says what is wrong.",
                        icon="dialog-warning")
        signal.signal(signal.SIGTERM, lambda *_: self.stop.set())
        signal.signal(signal.SIGINT, lambda *_: self.stop.set())
        activity.log("Curodesk's service started")
        bus = None
        try:  # GNOME Files and the top bar ask the service over the session bus
            from .dbus import Bus

            bus = Bus(lambda: self.syncthing, lambda: self.cfg, self.kick.set)
            bus.service = self
            bus.start()
        except Exception as exc:  # noqa: BLE001  no session bus (a server, a test): everything else still runs
            activity.log(f"Not on the session bus: {exc}", "warning")
        from .events import Events

        self.events = Events(self.waker)
        self.events.start()
        import threading

        self.status_thread = threading.Thread(target=self.watch_folders, name="curo-status", daemon=True)
        self.status_thread.start()
        self.bus = bus
        self.installed = installed_mark()
        while not self.stop.is_set():
            self.step()
            if self.updated():
                break
            self.stop.wait(5)
        self.events.stop()
        if bus:
            bus.stop()
        if self.pipe:
            self.pipe.stop()
        if self.syncthing:
            self.syncthing.stop()
        _write_status(state="stopped", message="The service is stopped")
        activity.log("Curodesk's service stopped")
        crash.stopped()
        if getattr(self, "restart_after_update", False):
            import sys

            activity.log("Curodesk was updated: its service starts again with the new version")
            lock.close()
            os.execv(sys.executable, [sys.executable, *sys.orig_argv[1:]])  # the same command line, the same process for systemd

    def updated(self) -> bool:
        """True once an update replaced the installed code (pacman, apt, pip): the service then starts again on its own, so a
        fix never waits for a log-out (István, 2026-12-29: the rsync fix sat unused until a restart). Never mid-copy: a
        Music run in progress finishes first."""
        mark = installed_mark()
        if not mark or mark == getattr(self, "installed", mark):
            return False
        if getattr(self, "_mirroring", None) and self._mirroring.is_alive():
            return False
        self.restart_after_update = True
        return True
