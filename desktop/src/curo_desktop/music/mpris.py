"""MPRIS for the desktop Sound, so GNOME's media controls, the lock screen and the media keys drive the player
(org.mpris.MediaPlayer2.CurodavSound). It runs in the Sound app's own process, on its GLib loop."""

from __future__ import annotations

from typing import Any, Callable

from gi.repository import Gio, GLib

NAME = "org.mpris.MediaPlayer2.CurodavSound"
PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
LOOPS = {"off": "None", "all": "Playlist", "one": "Track"}
XML = f"""<node>
<interface name="{ROOT}">
  <method name="Raise"/><method name="Quit"/>
  <property name="CanQuit" type="b" access="read"/><property name="CanRaise" type="b" access="read"/>
  <property name="HasTrackList" type="b" access="read"/><property name="Identity" type="s" access="read"/>
  <property name="DesktopEntry" type="s" access="read"/>
  <property name="SupportedUriSchemes" type="as" access="read"/><property name="SupportedMimeTypes" type="as" access="read"/>
</interface>
<interface name="{PLAYER}">
  <method name="Next"/><method name="Previous"/><method name="Pause"/><method name="PlayPause"/><method name="Stop"/><method name="Play"/>
  <method name="Seek"><arg type="x" name="Offset" direction="in"/></method>
  <method name="SetPosition"><arg type="o" name="TrackId" direction="in"/><arg type="x" name="Position" direction="in"/></method>
  <method name="OpenUri"><arg type="s" name="Uri" direction="in"/></method>
  <signal name="Seeked"><arg type="x" name="Position"/></signal>
  <property name="PlaybackStatus" type="s" access="read"/><property name="LoopStatus" type="s" access="readwrite"/>
  <property name="Rate" type="d" access="readwrite"/><property name="Shuffle" type="b" access="readwrite"/>
  <property name="Metadata" type="a{{sv}}" access="read"/><property name="Volume" type="d" access="readwrite"/>
  <property name="Position" type="x" access="read"/><property name="MinimumRate" type="d" access="read"/>
  <property name="MaximumRate" type="d" access="read"/><property name="CanGoNext" type="b" access="read"/>
  <property name="CanGoPrevious" type="b" access="read"/><property name="CanPlay" type="b" access="read"/>
  <property name="CanPause" type="b" access="read"/><property name="CanSeek" type="b" access="read"/>
  <property name="CanControl" type="b" access="read"/>
</interface></node>"""


class Mpris:
    """`player` is music.player.Player; `cover(track)` gives a cover file or None; `raise_window` brings the window back."""

    def __init__(self, player, cover: Callable[[dict[str, Any]], Any], raise_window: Callable[[], None], quit_app: Callable[[], None],
                 set_volume: Callable[[float], None] | None = None):
        self.set_volume = set_volume
        self.player, self.cover, self.raise_window, self.quit_app = player, cover, raise_window, quit_app
        self.conn: Gio.DBusConnection | None = None
        self.owner = 0

    def start(self) -> None:
        nodes = Gio.DBusNodeInfo.new_for_xml(XML)

        def acquired(conn, _name):
            self.conn = conn
            for iface in nodes.interfaces:
                conn.register_object(PATH, iface, self._call, self._get, self._set)

        self.owner = Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, acquired, None, None)

    def stop(self) -> None:
        if self.owner:
            Gio.bus_unown_name(self.owner)
            self.owner = 0

    # ----------------------------------------------------------------------------------------------------------------

    def _trackid(self) -> str:
        return f"/org/curo/Sound/track/{max(self.player.index, 0)}"

    def metadata(self) -> dict[str, GLib.Variant]:
        t = self.player.current
        if not t:
            return {"mpris:trackid": GLib.Variant("o", "/org/mpris/MediaPlayer2/TrackList/NoTrack")}
        md = {"mpris:trackid": GLib.Variant("o", self._trackid()),
              "xesam:title": GLib.Variant("s", t.get("title") or ""),
              "xesam:artist": GLib.Variant("as", [t.get("artist") or ""]),
              "xesam:album": GLib.Variant("s", t.get("album") or ""),
              "mpris:length": GLib.Variant("x", int((t.get("duration") or self.player.position()[1]) * 1e6))}
        art = self.cover(t)
        if art:
            md["mpris:artUrl"] = GLib.Variant("s", art.as_uri())
        return md

    def status(self) -> str:
        if self.player.current is None:
            return "Stopped"
        return "Paused" if self.player.paused else "Playing"

    def _props(self, iface: str) -> dict[str, GLib.Variant]:
        p = self.player
        if iface == ROOT:
            return {"CanQuit": GLib.Variant("b", True), "CanRaise": GLib.Variant("b", True), "HasTrackList": GLib.Variant("b", False),
                    "Identity": GLib.Variant("s", "Curosound"), "DesktopEntry": GLib.Variant("s", "org.curo.Sound"),
                    "SupportedUriSchemes": GLib.Variant("as", ["file"]), "SupportedMimeTypes": GLib.Variant("as", ["audio/flac", "audio/mpeg", "audio/ogg"])}
        return {"PlaybackStatus": GLib.Variant("s", self.status()), "LoopStatus": GLib.Variant("s", LOOPS[p.repeat]),
                "Rate": GLib.Variant("d", 1.0), "Shuffle": GLib.Variant("b", p.shuffled),
                "Metadata": GLib.Variant("a{sv}", self.metadata()), "Volume": GLib.Variant("d", p.volume),
                "Position": GLib.Variant("x", int(p.position()[0] * 1e6)),
                "MinimumRate": GLib.Variant("d", 1.0), "MaximumRate": GLib.Variant("d", 1.0),
                "CanGoNext": GLib.Variant("b", p.index + 1 < len(p.queue)), "CanGoPrevious": GLib.Variant("b", p.current is not None),
                "CanPlay": GLib.Variant("b", bool(p.queue)), "CanPause": GLib.Variant("b", p.current is not None),
                "CanSeek": GLib.Variant("b", p.current is not None), "CanControl": GLib.Variant("b", True)}

    def _get(self, _conn, _sender, _path, iface, prop):
        return self._props(iface).get(prop)

    def _set(self, _conn, _sender, _path, iface, prop, value) -> bool:
        if iface == PLAYER and prop == "Volume":
            (self.set_volume or self.player.set_volume)(max(0.0, min(1.0, value.unpack())))  # the app's slider follows
        elif iface == PLAYER and prop == "LoopStatus":
            self.player.set_repeat({v: k for k, v in LOOPS.items()}.get(value.unpack(), "off"))
        elif iface == PLAYER and prop == "Shuffle":
            self.player.set_shuffle(bool(value.unpack()))
        self.changed()
        return True

    def _call(self, _conn, _sender, _path, iface, method, params, invocation) -> None:
        p = self.player
        if iface == ROOT:
            (self.raise_window if method == "Raise" else self.quit_app)()
        elif method == "PlayPause" or (method == "Play" and (p.paused or p.current is None)) or (method == "Pause" and not p.paused and p.current):
            p.toggle()
        elif method == "Next":
            p.next()
        elif method == "Previous":
            p.previous()
        elif method == "Stop":
            p.play([], 0)
        elif method == "Seek":
            pos = max(0.0, p.position()[0] + params.unpack()[0] / 1e6)
            p.seek(pos)
            self.seeked(pos)
        elif method == "SetPosition":
            _tid, at = params.unpack()
            p.seek(at / 1e6)
            self.seeked(at / 1e6)
        invocation.return_value(None)

    def changed(self) -> None:
        """Tells GNOME what's playing now (called on every change of the player, on the GLib loop)."""
        if not self.conn:
            return
        props = {k: v for k, v in self._props(PLAYER).items() if k != "Position"}
        self.conn.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                              GLib.Variant("(sa{sv}as)", (PLAYER, props, [])))

    def seeked(self, seconds: float) -> None:
        if self.conn:
            self.conn.emit_signal(None, PATH, PLAYER, "Seeked", GLib.Variant("(x)", (int(seconds * 1e6),)))
