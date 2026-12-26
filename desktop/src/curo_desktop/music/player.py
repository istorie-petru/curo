"""Plays a queue of tracks: the local file when there is one, the server stream when not. GStreamer (playbin, through
PyGObject) when it is installed; mpv as a fallback for machines without it. The player never blocks the caller: a small
thread watches for the end of a track and moves on.

MPRIS (GNOME's media controls with the real cover) belongs to the GNOME window and the service; it hooks onto `on_change`.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable


class PlayerError(RuntimeError):
    pass


def _uri(track: dict[str, Any], server: str) -> tuple[str, bool]:
    """(uri, needs the token)."""
    if track.get("path") and Path(track["path"]).exists():
        return Path(track["path"]).as_uri(), False
    if track.get("server_id") is not None and server:
        return f"{server.rstrip('/')}/api/v1/media/music/tracks/{track['server_id']}/stream", True
    raise PlayerError(f"{track.get('title') or 'This track'} is not on this computer and the server is not set")


class _Gst:
    def __init__(self, token: str, on_end: Callable[[], None]):
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst

        Gst.init(None)
        self.Gst = Gst
        self.token, self.on_end = token, on_end
        self.bin = Gst.ElementFactory.make("playbin", "curodav")
        if self.bin is None:
            raise PlayerError("GStreamer has no playbin (install gst-plugins-base)")
        self.bin.connect("source-setup", self._source)
        sink = os.environ.get("CURO_AUDIO_SINK")  # fakesink in tests and checks: never out loud
        if sink:
            out = Gst.ElementFactory.make(sink, "out")
            if out.find_property("sync"):
                out.set_property("sync", True)  # in real time, as a speaker would
            self.bin.set_property("audio-sink", out)
        self._needs_token = False
        self._loaded = 0.0
        self.factor = 1.0  # even loudness: this song's gain on top of the slider
        self.fade = 1.0  # crossfade: how far in (or out) this song is
        self.quiet = False  # while fading, the volume moving is ours, not GNOME's mixer
        self.next_uri: Callable[[], str | None] | None = None  # gapless: the next song, asked as this one is about to end
        self.on_advance: Callable[[], None] | None = None
        self._switching = False
        self.bin.connect("about-to-finish", self._about_to_finish)
        self.on_volume: Callable[[float], None] | None = None
        self.bin.connect("notify::volume", self._volume_moved)  # GNOME's mixer moved this app's volume
        self._stop = threading.Event()
        threading.Thread(target=self._watch, daemon=True).start()

    def _about_to_finish(self, _bin) -> None:
        uri = self.next_uri() if self.next_uri else None
        if uri:
            self._switching = True
            self.bin.set_property("uri", uri)  # no gap: the next file follows on in the same stream

    def devices(self) -> list[tuple[str, str]]:
        """The sound outputs (name shown, id), as PipeWire or PulseAudio list them."""
        mon = self.Gst.DeviceMonitor()
        mon.add_filter("Audio/Sink", None)
        mon.start()
        try:
            out = []
            for d in mon.get_devices() or []:
                props = d.get_properties()
                key = (props.get_string("node.name") if props else None) or d.get_display_name()
                out.append((d.get_display_name(), key))
            return out
        finally:
            mon.stop()

    def use_device(self, key: str) -> None:
        """Plays to this output ("" for the system's own choice), carrying on from where the song was."""
        if os.environ.get("CURO_AUDIO_SINK"):
            return  # tests and checks stay silent
        sink = None
        if key:
            mon = self.Gst.DeviceMonitor()
            mon.add_filter("Audio/Sink", None)
            mon.start()
            for d in mon.get_devices() or []:
                props = d.get_properties()
                if ((props.get_string("node.name") if props else None) or d.get_display_name()) == key:
                    sink = d.create_element(None)
            mon.stop()
        _ok, state, _p = self.bin.get_state(0)
        pos = self.position()[0]
        uri = self.bin.get_property("current-uri")
        self.bin.set_state(self.Gst.State.NULL)
        self.bin.set_property("audio-sink", sink)
        if uri and state in (self.Gst.State.PLAYING, self.Gst.State.PAUSED):
            self.bin.set_state(self.Gst.State.PAUSED)
            self.bin.get_state(2 * self.Gst.SECOND)
            self.seek(pos)
            self.bin.set_state(state)

    def _volume_moved(self, *_a) -> None:
        if self.on_volume and not self.quiet:
            self.on_volume(self.get_volume())

    def _source(self, _bin, source) -> None:
        if self._needs_token and source.find_property("extra-headers"):
            headers = self.Gst.Structure.new_empty("headers")
            headers.set_value("Authorization", "Bearer " + self.token)
            source.set_property("extra-headers", headers)

    def _watch(self) -> None:
        bus = self.bin.get_bus()
        while not self._stop.is_set():
            msg = bus.timed_pop_filtered(200 * self.Gst.MSECOND, self.Gst.MessageType.EOS | self.Gst.MessageType.ERROR
                                         | self.Gst.MessageType.STREAM_START)
            if msg is None:
                continue
            if msg.type == self.Gst.MessageType.STREAM_START:
                if self._switching:
                    self._switching = False
                    if self.on_advance:
                        self.on_advance()
                continue
            if msg.type == self.Gst.MessageType.ERROR:
                err, _dbg = msg.parse_error()
                self.error = str(err)
            elif time.monotonic() - self._loaded < 0.5:
                continue  # the end of the song before: a quick click must not skip the new one
            self.on_end()

    def load(self, uri: str, needs_token: bool) -> None:
        self._needs_token = needs_token
        self._loaded = time.monotonic()
        self._switching = False
        self.bin.set_state(self.Gst.State.NULL)
        self.bin.set_property("uri", uri)
        self.bin.set_state(self.Gst.State.PLAYING)  # asynchronous: the click never waits for the file to open

    def pause(self, paused: bool) -> None:
        self.bin.set_state(self.Gst.State.PAUSED if paused else self.Gst.State.PLAYING)

    def stop(self) -> None:
        self.bin.set_state(self.Gst.State.NULL)

    def position(self) -> tuple[float, float]:
        ok, pos = self.bin.query_position(self.Gst.Format.TIME)
        ok2, dur = self.bin.query_duration(self.Gst.Format.TIME)
        return (pos / 1e9 if ok else 0.0, dur / 1e9 if ok2 else 0.0)

    def seek(self, seconds: float) -> bool:
        """Paused too. A file without a seek table can't jump to a key frame: it's moved through exactly instead."""
        at = int(max(0.0, seconds) * 1e9)
        flags = self.Gst.SeekFlags.FLUSH
        return bool(self.bin.seek_simple(self.Gst.Format.TIME, flags | self.Gst.SeekFlags.KEY_UNIT, at)
                    or self.bin.seek_simple(self.Gst.Format.TIME, flags | self.Gst.SeekFlags.ACCURATE, at))

    def set_volume(self, volume: float) -> None:
        """On the same cubic scale as GNOME's mixer, so the slider here and there agree."""
        self.bin.set_property("volume", max(0.0, min(1.0, volume)) ** 3 * self.factor * self.fade)  # cubic, as GNOME's

    def get_volume(self) -> float:
        return max(0.0, self.bin.get_property("volume") / ((self.factor * self.fade) or 1.0)) ** (1 / 3)

    def close(self) -> None:
        self._stop.set()
        self.stop()


class _Mpv:
    def __init__(self, token: str, on_end: Callable[[], None]):
        exe = shutil.which("mpv")
        if not exe:
            raise PlayerError("Neither GStreamer (python-gobject + gst-plugins) nor mpv is installed")
        self.sock = os.path.join(tempfile.mkdtemp(prefix="curodav-mpv-"), "ipc")
        self.proc = subprocess.Popen([exe, "--idle=yes", "--no-video", "--really-quiet", f"--input-ipc-server={self.sock}"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.on_end = on_end
        for _ in range(50):
            if os.path.exists(self.sock):
                break
            time.sleep(0.1)
        self._cmd("set_property", "http-header-fields", [f"Authorization: Bearer {token}"])  # never on the command line, where ps shows it
        threading.Thread(target=self._watch, daemon=True).start()

    def _cmd(self, *args: Any) -> Any:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(self.sock)
            s.sendall((json.dumps({"command": list(args)}) + "\n").encode())
            return json.loads(s.makefile().readline() or "{}").get("data")

    def _watch(self) -> None:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(self.sock)
            for line in s.makefile():
                if '"end-file"' in line and '"eof"' in line:
                    self.on_end()

    def load(self, uri: str, needs_token: bool) -> None:
        self._cmd("loadfile", uri, "replace")

    def pause(self, paused: bool) -> None:
        self._cmd("set_property", "pause", paused)

    def stop(self) -> None:
        self._cmd("stop")

    def position(self) -> tuple[float, float]:
        return (float(self._cmd("get_property", "time-pos") or 0), float(self._cmd("get_property", "duration") or 0))

    def seek(self, seconds: float) -> None:
        self._cmd("seek", seconds, "absolute")

    def set_volume(self, volume: float) -> None:
        self._cmd("set_property", "volume", volume * 100)

    def close(self) -> None:
        self.proc.terminate()


class Player:
    def __init__(self, server: str = "", token: str = "", backend: str = ""):
        self.server = server
        self.queue: list[dict[str, Any]] = []
        self.index = -1
        self.paused = False
        self._paused_at = 0.0
        self.volume = 1.0
        self.repeat = "off"  # off, all (the queue again), one (this song again)
        self.gapless = True
        self.step_back = True  # after a pause of 5 minutes or more, a few seconds back
        self.loudness = "off"  # off, or track: each song at the level Curo measured
        self.crossfade = 0.0  # seconds; 0 is off. Songs of one album that run into each other never fade
        self.device = ""
        self._spare = None  # the second playbin: the song fading out
        self._fading = threading.Event()
        self._cut = threading.Event()  # a click during a fade ends it at once
        self._volume_cb: Callable[[float], None] | None = None
        self._pending = -1
        self.shuffled = False
        self._order: list[dict[str, Any]] = []  # the queue as it was before shuffling
        self.on_change: Callable[["Player"], None] | None = None
        choice = backend or os.environ.get("CURO_PLAYER", "")
        self._token = token
        try:
            self.engine = _Mpv(token, self._ended) if choice == "mpv" else self._new_engine()
        except (ImportError, ValueError, PlayerError):
            self.engine = _Mpv(token, self._ended)
        self.backend = type(self.engine).__name__.strip("_").lower()
        if isinstance(self.engine, _Gst):
            threading.Thread(target=self._fade_watch, daemon=True).start()

    def _new_engine(self) -> "_Gst":
        """A playbin whose ends, gapless turns and volume count only while it is the one playing."""
        e = _Gst(self._token, lambda: None)
        e.on_end = lambda: self._ended() if e is self.engine else None
        e.next_uri = lambda: self._gapless_next() if e is self.engine else None
        e.on_advance = lambda: self._advanced() if e is self.engine else None
        e.on_volume = lambda v: self._volume_cb(v) if self._volume_cb and e is self.engine else None
        if self.device:
            e.use_device(self.device)
        return e

    @property
    def on_volume(self) -> Callable[[float], None] | None:
        return self._volume_cb

    @on_volume.setter
    def on_volume(self, fn: Callable[[float], None] | None) -> None:
        self._volume_cb = fn

    def devices(self) -> list[tuple[str, str]]:
        return self.engine.devices() if hasattr(self.engine, "devices") else []

    def use_device(self, key: str) -> None:
        self.device = key
        for e in (self.engine, self._spare):
            if e is not None and hasattr(e, "use_device"):
                e.use_device(key)

    # crossfade ----------------------------------------------------------------------------------------------------

    def _next_index(self) -> int:
        i = self.index if self.repeat == "one" else self.index + 1
        if i >= len(self.queue) and self.repeat == "all":
            i = 0
        return i if 0 <= i < len(self.queue) else -1

    def _fades_into(self, i: int) -> bool:
        """Crossfade on, a next song, and not the next track of the same album (those run into each other)."""
        if self.crossfade <= 0 or i < 0 or self.repeat == "one" or not isinstance(self.engine, _Gst):
            return False
        a, b = self.current or {}, self.queue[i]
        if a.get("album") and a.get("album") == b.get("album") and _who(a) == _who(b):
            na, nb = _number(a.get("track")), _number(b.get("track"))
            if na is None or nb is None or nb == na + 1:
                return False
        return True

    def _fade_watch(self) -> None:
        while True:
            time.sleep(0.1)
            if self._fading.is_set() or self.paused or self.current is None or self.crossfade <= 0:
                continue
            i = self._next_index()
            if not self._fades_into(i):
                continue
            pos, dur = self.position()
            if dur <= 0 or pos <= 0.5 or dur - pos > self.crossfade:
                continue
            try:
                uri, needs = _uri(self.queue[i], self.server)
            except PlayerError:
                continue
            if not needs:
                self._fade_to(i, uri, max(0.3, dur - pos))

    def _fade_to(self, i: int, uri: str, left: float) -> None:
        """The next song starts on the second playbin, the two cross over (equal power), then the old one stops."""
        self._fading.set()
        self._cut.clear()
        old = self.engine
        new = self._spare or self._new_engine()
        old.quiet = new.quiet = True
        new.fade = 0.0
        self.engine, self._spare = new, old
        self.index, self.paused = i, False
        self._level()
        new.load(uri, False)
        self._told()
        length, t0 = min(self.crossfade, left), time.monotonic()
        while not self._cut.is_set():
            t = min(1.0, (time.monotonic() - t0) / length)
            old.fade, new.fade = math.cos(t * math.pi / 2), math.sin(t * math.pi / 2)
            old.set_volume(self.volume)
            new.set_volume(self.volume)
            if t >= 1.0:
                break
            time.sleep(0.05)
        old.stop()
        old.fade = new.fade = 1.0
        new.set_volume(self.volume)
        old.quiet = new.quiet = False
        self._fading.clear()

    def _end_fade(self) -> None:
        if self._fading.is_set():
            self._cut.set()
            if self._spare is not None:
                self._spare.stop()

    def _gapless_next(self) -> str | None:
        i = self._next_index()
        if not self.gapless or i < 0 or self._fades_into(i):
            return None
        try:
            uri, needs = _uri(self.queue[i], self.server)
        except PlayerError:
            return None
        if needs:
            return None
        self._pending = i
        return uri

    def _advanced(self) -> None:
        if 0 <= self._pending < len(self.queue):
            self.index = self._pending
            self._pending = -1
            self.paused = False
            self._level()
            self._told()

    def _level(self) -> None:
        """Even loudness: Curo's measured gain for the song, only when asked for (never twice)."""
        if not isinstance(self.engine, _Gst):
            return
        gain = (self.current or {}).get("gain") if self.loudness == "track" else None
        try:
            self.engine.factor = min(2.0, 10 ** (float(gain) / 20)) if gain not in (None, "") else 1.0
        except (TypeError, ValueError):
            self.engine.factor = 1.0
        self.engine.set_volume(self.volume)

    @property
    def current(self) -> dict[str, Any] | None:
        return self.queue[self.index] if 0 <= self.index < len(self.queue) else None

    def play(self, tracks: list[dict[str, Any]], start: int = 0) -> None:
        self.queue, self.index = list(tracks), start
        self._load(clicked=True)

    def jump(self, index: int) -> None:
        if 0 <= index < len(self.queue):
            self.index = index
            self._load(clicked=True)

    def play_next(self, tracks: list[dict[str, Any]]) -> None:
        """Puts songs right after the one playing (or starts them when nothing plays)."""
        if self.current is None:
            self.play(tracks)
            return
        self.queue[self.index + 1:self.index + 1] = tracks
        self._told()

    def enqueue(self, tracks: list[dict[str, Any]]) -> None:
        if self.current is None:
            self.play(tracks)
            return
        self.queue.extend(tracks)
        self._told()

    def remove(self, index: int) -> None:
        if 0 <= index < len(self.queue) and index != self.index:
            del self.queue[index]
            if index < self.index:
                self.index -= 1
            self._told()

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, volume))
        self.engine.set_volume(self.volume)
        if self._fading.is_set() and self._spare is not None:
            self._spare.set_volume(self.volume)
        self._told()

    def _told(self) -> None:
        if self.on_change:
            self.on_change(self)

    def _load(self, clicked: bool = False) -> None:
        """Starts the song at `index`. A clicked song that can't be played says why (PlayerError); one reached by itself
        (the song before ended, Next) that is gone from the disk is skipped, and when none of the queue can be played it
        stops instead of going round."""
        self._end_fade()
        for _ in range(max(1, len(self.queue))):
            track = self.current
            if track is None:
                self.engine.stop()
                if self.on_change:
                    self.on_change(self)
                return
            try:
                uri, needs_token = _uri(track, self.server)
                break
            except PlayerError as exc:
                if clicked:
                    raise
                self.error = str(exc)
                self.index = self.index + 1 if self.index + 1 < len(self.queue) else (0 if self.repeat == "all" else len(self.queue))
        else:
            self.index = len(self.queue)
            self.engine.stop()
            if self.on_change:
                self.on_change(self)
            return
        self._level()
        self.engine.load(uri, needs_token)
        self.paused = False
        if self.on_change:
            self.on_change(self)

    def _ended(self) -> None:
        if self.repeat == "one" and self.current is not None:
            self._load()
            return
        self.next()

    def set_repeat(self, mode: str) -> None:
        self.repeat = mode if mode in ("off", "all", "one") else "off"
        self._told()

    def set_shuffle(self, on: bool) -> None:
        """Shuffles what comes after the song playing; off brings back the order it had, from the same song."""
        import random

        if on == self.shuffled:
            return
        self.shuffled = on
        now = self.current
        if on:
            self._order = list(self.queue)
            rest = self.queue[self.index + 1:]
            random.shuffle(rest)
            self.queue = self.queue[:self.index + 1] + rest
        elif self._order:
            self.queue = self._order
            self.index = next((i for i, t in enumerate(self.queue) if t is now), max(0, self.index))
            self._order = []
        self._told()

    def toggle(self) -> None:
        if self.current is None:  # the queue played to its end: Play starts it again
            if self.queue:
                self.index = 0
                self._load()
            return
        self.paused = not self.paused
        if not self.paused and self.step_back and self._paused_at and time.monotonic() - self._paused_at > 300:
            self.seek(max(0.0, self.position()[0] - 3))  # after a long pause, a few seconds back to find the thread
        self._paused_at = time.monotonic() if self.paused else 0.0
        if self.paused:
            self._end_fade()
        self.engine.pause(self.paused)
        if self.on_change:
            self.on_change(self)

    def next(self) -> None:
        if self.index + 1 < len(self.queue):
            self.index += 1
            self._load()
        elif self.repeat == "all" and self.queue:
            self.index = 0
            self._load()
        else:
            self._end_fade()
            self.index = len(self.queue)
            self.engine.stop()
            if self.on_change:
                self.on_change(self)

    def previous(self) -> None:
        if self.position()[0] > 3 or self.index <= 0:
            self.engine.seek(0)
        else:
            self.index -= 1
            self._load()

    def position(self) -> tuple[float, float]:
        try:
            return self.engine.position()
        except Exception:  # noqa: BLE001 - nothing loaded yet
            return (0.0, 0.0)

    def seek(self, seconds: float) -> bool:
        return self.engine.seek(seconds) is not False

    def close(self) -> None:
        self._end_fade()
        self.engine.close()
        if self._spare is not None:
            self._spare.close()


def _who(t: dict[str, Any]) -> str:
    return (t.get("albumartist") or t.get("artist") or "").casefold()


def _number(v: Any) -> int | None:
    try:
        return int(str(v).split("/")[0]) or None  # 0: not known
    except (TypeError, ValueError):
        return None
