"""Sound: the application (its actions, the windows it opens, the media keys) and the helpers its cards share; split from sound.py."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from .. import config, paths  # noqa: E402
from ..music import art, sync  # noqa: E402
from ..music.library import Library  # noqa: E402
from ..music.player import Player  # noqa: E402
from .bell import board_of  # noqa: E402
from .sound_art import covers  # noqa: E402,F401
from .widgets import background  # noqa: E402

from .sound import APP_ID, CSS, SoundWindow  # noqa: E402


FACE_ORDER = "plays DESC, added DESC, COALESCE(NULLIF(server_path, ''), path)"


def face_card(lib: Library, name: str, row: dict[str, Any] | None = None) -> dict[str, Any]:
    """An artist's face, the one rule of the web and the phone (István, 2026-12-26): their own picture, else the cover of
    their most played song on their own records (else on anyone's), then the newest added, then by path."""
    row = row or {}
    own = lib.where("COALESCE(NULLIF(albumartist, ''), artist) = ?", (name,), order=FACE_ORDER)
    picked = (own or lib.where("artist = ?", (name,), order=FACE_ORDER))[:8]
    candidates = [{"path": t.get("path") or "", "server_id": t.get("server_id")} for t in picked]
    first = next((t["path"] for t in picked if t.get("path")), row.get("path"))
    card = art.artist_card(name, first, candidates, row.get("server_id"), sync.artist_pictures().get(name))
    here = art.LOCAL_FACES.get(name)
    if here == "":  # removed here: their covers until the server's answer says so too
        card["picture"], card["version"] = None, None
    elif here:  # chosen here: shown at once, before the server's answer and the synced artist.jpg have it
        card["version"] = here
    return card


def album_firsts(a: dict[str, Any]) -> list[str]:
    """One song from each of an artist's folders (albums), at most eight: where their picture may come from."""
    seen, out = set(), []
    for p in (a.get("paths") or "").split("\n"):
        folder = p.rsplit("/", 1)[0]
        if p and folder not in seen:
            seen.add(folder)
            out.append(p)
    return out[:8]


def greeting() -> str:
    from datetime import datetime

    h = datetime.now().hour
    return "Good morning" if 5 <= h < 12 else "Good afternoon" if 12 <= h < 18 else "Good evening"


def volume_icon(v: float) -> str:
    return "audio-volume-" + ("muted" if v <= 0 else "low" if v < 0.34 else "medium" if v < 0.67 else "high") + "-symbolic"


class SoundApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("startup", self.on_startup)
        self.connect("activate", self.on_activate)
        self.player_listeners: list[Callable[[], None]] = []
        self.held = False
        self.listened = 0.0
        self.counted: dict[str, Any] | None = None

    def on_startup(self, _app) -> None:
        from .. import crash

        crash.install("desktop-sound")
        from .widgets import app_icon
        from .window import CSS as MAIN_CSS
        app_icon(APP_ID)
        from ..music.mpris import Mpris

        cfg = config.load()
        css = Gtk.CssProvider()
        css.load_from_string(MAIN_CSS + CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        Adw.StyleManager.get_default().set_color_scheme({"light": Adw.ColorScheme.FORCE_LIGHT, "dark": Adw.ColorScheme.FORCE_DARK}
                                                        .get(cfg.appearance, Adw.ColorScheme.DEFAULT))
        self.lib = Library(paths.data_dir() / "sound.sqlite")  # its own: the terminal player's library also holds server songs
        # The file here when there is one; else the server's original file, streamed (Range, so seeking is instant). Played
        # from here again whenever the server can't be reached and the song is here.
        from .. import tokens

        self.player = Player(cfg.server if cfg.paired else "", (tokens.load() or "") if cfg.paired else "")
        self.player.on_change = lambda _p: GLib.idle_add(lambda: (self.changed(), False)[1])
        cfg = config.load()
        self.player.volume = max(0.0, min(1.0, cfg.sound_volume))
        self.player.gapless, self.player.loudness, self.player.step_back = cfg.sound_gapless, cfg.sound_loudness, cfg.sound_step_back
        self.player.crossfade = max(0.0, min(12.0, cfg.sound_crossfade))
        self.player.set_volume(self.player.volume)
        if cfg.sound_device:
            try:
                self.player.use_device(cfg.sound_device)
            except Exception:  # noqa: BLE001  that output is gone: the system's own choice
                pass
        self.player.on_volume = lambda v: GLib.idle_add(lambda: (self.volume_moved(v), False)[1])  # GNOME's mixer moved Sound
        self.mpris = Mpris(self.player, lambda t: art.cover(t), lambda: self.window().present(), self.quit, self.set_volume)
        self.mpris.start()
        for name, accels, fn in (("quit", ["<Control>q"], self.quit), ("web", [], self.open_web),
                                 ("refresh", ["<Control>r", "F5"], self.refresh), ("shortcuts", ["<Control>question"], self.shortcuts),
                                 ("toggle", [], lambda: self.window().toggle()),
                                 ("preferences", ["<Control>comma"], self.preferences)):
            a = Gio.SimpleAction(name=name)
            a.connect("activate", lambda *_x, fn=fn: fn())
            self.add_action(a)
            if accels:
                self.set_accels_for_action("app." + name, accels)
        play_key = Gio.SimpleAction(name="play-key", parameter_type=GLib.VariantType.new("s"))  # a song picked in GNOME's search
        play_key.connect("activate", lambda _a, p: self.play_key(p.get_string()))
        self.add_action(play_key)
        sleep = Gio.SimpleAction(name="sleep", parameter_type=GLib.VariantType.new("s"))
        sleep.connect("activate", lambda _a, p: self.sleep(p.get_string()))
        self.add_action(sleep)
        self.sleep_id = 0
        self.sleep_at_end = False
        GLib.timeout_add_seconds(1, self.count)
        self.refresh()
        GLib.timeout_add_seconds(60, lambda: (self.refresh(), True)[1])  # new files in the folder meanwhile
        self.listen_curodav()

    def listen_curodav(self) -> None:
        """Curo's likes, playlists and mixes come from the background service: asked for when Sound opens, shown again
        when the service says they changed (its Changed "sound"). Without the service, the last answer it kept shows."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            bus.signal_subscribe("org.curo.Service", "org.curo.Service", "Changed", "/org/curo/Service", None,
                                 Gio.DBusSignalFlags.NONE, lambda *a: a[5].unpack()[0] == "sound" and self.refresh())
            bus.call("org.curo.Service", "/org/curo/Service", "org.curo.Service", "SoundRefresh", None, None,
                     Gio.DBusCallFlags.NO_AUTO_START, 1500, None, None)
        except GLib.Error:
            pass

    def latin_changed(self) -> None:
        """Names in Latin letters or the files' own, at once; the service is asked for the lyrics it hasn't kept yet."""
        self.refresh()
        try:
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call("org.curo.Service", "/org/curo/Service", "org.curo.Service",
                                                             "SoundRefresh", None, None, Gio.DBusCallFlags.NO_AUTO_START, 1500, None, None)
        except GLib.Error:
            pass
        for w in self.get_windows():
            if isinstance(w, SoundWindow) and w.full is not None:
                w.load_lyrics()

    def on_activate(self, _app) -> None:
        self.window().present()
        key = os.environ.pop("CURO_PLAY", "")
        if key:
            GLib.idle_add(lambda: (self.play_key(key), False)[1])

    def play_key(self, key: str) -> None:
        """Plays one song and goes on with its album, as clicking it on the album's page does."""
        win = self.window()
        win.present()
        tracks = self.lib.tracks()
        song = next((t for t in tracks if t.get("key") == key), None)
        if song is None:
            return
        album = [t for t in tracks if (t.get("albumartist") or t.get("artist"), t.get("album")) ==
                 (song.get("albumartist") or song.get("artist"), song.get("album"))] if song.get("album") else [song]
        album.sort(key=lambda t: (t.get("disc") or 0, t.get("track") or 0))
        win.play(album, next(i for i, t in enumerate(album) if t.get("key") == key))

    def window(self) -> SoundWindow:
        return self.props.active_window or next((w for w in self.get_windows() if isinstance(w, SoundWindow)), None) or SoundWindow(self)

    # library -------------------------------------------------------------------------------------------------------

    def refresh(self) -> None:
        """Reads the Music folder only (new and changed files, then the data the server keeps in Music/.curodav/sound/).
        Sound never goes online itself: what it changes waits in the background service's queue, which sends it."""

        if getattr(self, "reading", False):
            return
        self.reading = True
        first = not getattr(self, "drawn", False)
        run = board_of(self).start("Reading the music folder", key="read", keep=first)

        before = self.lib.gen

        def work():
            root = sync.music_root()
            out = self.lib.scan([root], progress=lambda n: run.step(note=f"{n:,} new or changed songs"))
            sync.read_curodav(self.lib, root)
            return out

        def done(out, err) -> None:
            self.reading = False
            if err is not None:
                run.fail(str(err)[:120])
            else:
                bits = [f"{out[k]:,} {w}" for k, w in (("added", "new"), ("changed", "changed"), ("removed", "gone")) if out and out.get(k)]
                # a read that found something stays as a card; the minute-by-minute look that found nothing leaves none
                run.finish(", ".join(bits) or f"{self.lib.counts()['tracks']:,} songs", keep=first or bool(bits))
            if self.lib.gen != before or not getattr(self, "drawn", False):
                self.drawn = True
                self.redraw()  # only when something changed: a page you scrolled stays where it is
            self.warm()

        background(work, done)

    def warm(self) -> None:
        """Covers made ahead in the background, at low priority, once per library change."""
        if getattr(self, "warmed", None) == self.lib.gen:
            return
        self.warmed = gen = self.lib.gen
        albums = self.lib.albums()
        artists = self.lib.artists()

        def work():
            import os
            import threading

            try:
                os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 15)
            except (AttributeError, OSError):
                pass
            made = art.warm(albums, stop=lambda: self.lib.gen != gen)
            return made + art.warm([face_card(self.lib, a["artist"], a) for a in artists], stop=lambda: self.lib.gen != gen)

        background(work)

    def preferences(self) -> None:
        """Which folder Sound plays. Sound only reads it: nothing in it is written, renamed or tagged (its index and covers
        stay in Sound's own data). Another folder than the synced Music works on this computer only (sync.local_mode)."""
        synced = sync.synced_music()
        page = Adw.PreferencesPage()
        self.playback_group(page)
        self.output_group(page)
        group = Adw.PreferencesGroup(title="Library")
        page.add(group)
        row = Adw.ActionRow(title="Music Folder", activatable=True)
        reset = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Use the Synced Music Folder", valign=Gtk.Align.CENTER,
                           css_classes=["flat"])
        row.add_suffix(reset)
        row.add_suffix(Gtk.Image(icon_name="folder-open-symbolic"))
        group.add(row)

        def show() -> None:
            picked = config.load().sound_folder
            if not picked or Path(picked).expanduser() == synced:
                row.set_subtitle("Synced Music (from Curodesk)")
                reset.set_visible(False)
            else:
                row.set_subtitle(picked.replace(str(Path.home()), "~", 1) + " · this computer only")
                reset.set_visible(True)

        def use(path: str) -> None:
            cfg = config.load()
            cfg.sound_folder = path
            config.save(cfg)
            show()
            self.refresh()

        def pick(_r) -> None:
            dialog = Gtk.FileDialog(title="Music Folder", initial_folder=Gio.File.new_for_path(str(sync.music_root())))

            def done(d, res) -> None:
                try:
                    f = d.select_folder_finish(res)
                except GLib.Error:
                    return  # cancelled
                use("" if Path(f.get_path()) == synced else f.get_path())

            dialog.select_folder(self.window(), None, done)

        row.connect("activated", pick)
        reset.connect("clicked", lambda _b: use(""))
        show()
        self.library_rows(group)
        self.lyrics_start_groups(page)
        self.curodav_group(page)
        dlg = Adw.PreferencesDialog(title="Settings", content_width=560, content_height=640)
        dlg.add(page)
        dlg.present(self.window())

    def setting(self, name: str, value: Any) -> None:
        cfg = config.load()
        setattr(cfg, name, value)
        config.save(cfg)

    def switch(self, group: Adw.PreferencesGroup, title: str, name: str, subtitle: str = "",
               then: Callable[[bool], None] | None = None) -> Adw.SwitchRow:
        row = Adw.SwitchRow(title=title, subtitle=subtitle, active=bool(getattr(config.load(), name)))
        row.connect("notify::active", lambda r, _p: (self.setting(name, r.get_active()), then and then(r.get_active())))
        group.add(row)
        return row

    def choice(self, group: Adw.PreferencesGroup, title: str, name: str, options: list[tuple[str, str]], subtitle: str = "",
               then: Callable[[str], None] | None = None) -> Adw.ComboRow:
        keys = [k for k, _l in options]
        row = Adw.ComboRow(title=title, subtitle=subtitle, model=Gtk.StringList.new([lab for _k, lab in options]))
        now = getattr(config.load(), name)
        row.set_selected(keys.index(now) if now in keys else 0)

        def picked(r, _p) -> None:
            key = keys[r.get_selected()]
            self.setting(name, key)
            if then:
                then(key)

        row.connect("notify::selected", picked)
        group.add(row)
        return row

    def playback_group(self, page: Adw.PreferencesPage) -> None:
        g = Adw.PreferencesGroup(title="Playback")
        page.add(g)
        self.switch(g, "Gapless", "sound_gapless", "",
                    lambda on: setattr(self.player, "gapless", on))
        fade = Adw.SpinRow(title="Crossfade", digits=0, numeric=True,
                           adjustment=Gtk.Adjustment(lower=0, upper=12, step_increment=1, page_increment=3,
                                                     value=config.load().sound_crossfade))
        fade.connect("notify::value", lambda r, _p: (self.setting("sound_crossfade", float(r.get_value())),
                                                     setattr(self.player, "crossfade", float(r.get_value()))))
        g.add(fade)

        def loud(key: str) -> None:
            self.player.loudness = key
            self.player._level()

        self.choice(g, "Even Loudness", "sound_loudness", [("off", "Off"), ("track", "Each Song")],
                    "", loud)
        self.switch(g, "Volume at 0 Pauses", "sound_zero_pauses")
        self.switch(g, "Step Back After a Long Pause", "sound_step_back", "",
                    lambda on: setattr(self.player, "step_back", on))

    def output_group(self, page: Adw.PreferencesPage) -> None:
        g = Adw.PreferencesGroup(title="Output")
        page.add(g)
        found = []
        try:
            found = self.player.devices()
        except Exception:  # noqa: BLE001
            found = []
        options = [("", "System Default")] + [(key, name) for name, key in found]

        def use(key: str) -> None:
            try:
                self.player.use_device(key)
            except Exception as exc:  # noqa: BLE001
                self.window().toast(f"That output can't be used: {exc}")

        self.choice(g, "Play To", "sound_device", options, "", use if self.player.backend == "gst" else None)

    def library_rows(self, group: Adw.PreferencesGroup) -> None:
        again = Adw.ButtonRow(title="Read the Folder Again")
        again.connect("activated", lambda _r: self.refresh())
        group.add(again)
        self.switch(group, "Show Songs Not in This Folder", "sound_show_missing", "",
                    lambda _on: [w.drop_pages() for w in self.get_windows() if isinstance(w, SoundWindow)])
        size = sum(f.stat().st_size for d in ("covers", "lyrics") for f in (paths.cache_dir() / d).glob("*") if f.is_file())
        cache = Adw.ActionRow(title="Covers and Lyrics Kept", subtitle=f"{size / 1e6:.0f} MB")
        clear = Gtk.Button(label="Clear", valign=Gtk.Align.CENTER)

        def wipe(_b) -> None:
            import shutil

            for d in ("covers", "lyrics"):
                shutil.rmtree(paths.cache_dir() / d, ignore_errors=True)
            art._lyrics.clear()
            covers().forget()
            cache.set_subtitle("0 MB")

        clear.connect("clicked", wipe)
        cache.add_suffix(clear)
        group.add(cache)

    def lyrics_start_groups(self, page: Adw.PreferencesPage) -> None:
        g = Adw.PreferencesGroup(title="Lyrics")
        page.add(g)
        self.choice(g, "Text Size", "sound_lyrics_size", [("small", "Small"), ("normal", "Normal"), ("large", "Large")], "",
                    lambda key: [w.full is not None and w.full.set_css_classes(["full-lyrics", "lyrics-" + key])
                                 for w in self.get_windows() if isinstance(w, SoundWindow)])
        self.switch(g, "Latin Readings", "sound_latin", "", lambda _on: self.latin_changed())
        g = Adw.PreferencesGroup(title="Start")
        page.add(g)
        self.choice(g, "Open On", "sound_start", [("home", "Home"), ("last", "The Last Page")])
        self.switch(g, "Keep Playing When Closed", "sound_keep_playing")

    def curodav_group(self, page: Adw.PreferencesPage) -> None:
        g = Adw.PreferencesGroup(title="Curodesk")
        page.add(g)
        import time as _t

        try:
            ago = int((_t.time() - sync.server_file().stat().st_mtime) / 60)
            when = "just now" if ago < 1 else f"{ago} min ago" if ago < 120 else f"{ago // 60} h ago"
            line = f"Last answer {when}"
        except OSError:
            line = "No answer from Curodesk yet"
        waiting = sync.pending()
        if waiting:
            line += f" · {waiting} change" + ("s" if waiting != 1 else "") + " waiting to be sent"
        row = Adw.ActionRow(title="Updated", subtitle=line)
        now = Gtk.Button(label="Refresh", valign=Gtk.Align.CENTER)

        def ask(_b) -> None:
            self.kick_sync()
            try:
                Gio.bus_get_sync(Gio.BusType.SESSION, None).call("org.curo.Service", "/org/curo/Service", "org.curo.Service",
                                                               "SoundRefresh", None, None, Gio.DBusCallFlags.NO_AUTO_START, 1500, None, None)
                row.set_subtitle("Refreshing…")
            except GLib.Error:
                row.set_subtitle("Curodesk's service isn't running")

        now.connect("clicked", ask)
        row.add_suffix(now)
        g.add(row)

    def kick_sync(self) -> None:
        """Wakes the background service, which sends the queue (likes, plays, playlists) when the server answers."""
        try:
            from ..service import wake

            wake()
        except Exception:  # noqa: BLE001  no service: the queue waits for it
            pass

    def redraw(self) -> None:
        for w in self.get_windows():
            if isinstance(w, SoundWindow):
                w.fill_places()
                if w.nav.get_navigation_stack().get_n_items() <= 1:
                    w.go(w.place)

    # player ----------------------------------------------------------------------------------------------------------

    def mute(self) -> None:
        """The speaker button: silent and back, the song going on (the slider at 0 pauses instead)."""
        if self.player.volume > 0:
            self.unmuted = self.player.volume
            self.set_volume(0, muting=True)
        else:
            self.set_volume(getattr(self, "unmuted", 0) or 0.5, muting=True)

    def set_volume(self, v: float, muting: bool = False) -> None:
        """The slider: at 0 the song pauses, moved up again it plays on (as the web and the phone). Kept between runs."""
        if abs(v - self.player.volume) < 0.001:
            return
        was = self.player.volume
        self.player.set_volume(v)
        self.player.volume = v
        if self.player.current is not None and not muting and config.load().sound_zero_pauses:
            if v == 0 and not self.player.paused:
                self.player.toggle()
                self.paused_by_volume = True
            elif was == 0 and v > 0 and self.player.paused and getattr(self, "paused_by_volume", False):
                self.player.toggle()
                self.paused_by_volume = False
        self.volume_shown(v)
        GLib.source_remove(self.vol_save) if getattr(self, "vol_save", 0) else None
        self.vol_save = GLib.timeout_add(600, self.keep_volume)

    def keep_volume(self) -> bool:
        self.vol_save = 0
        cfg = config.load()
        cfg.sound_volume = round(self.player.volume, 3)
        config.save(cfg)
        return False

    def volume_moved(self, v: float) -> None:
        if abs(v - self.player.volume) < 0.01:
            return  # our own change coming back
        self.player.volume = v
        self.volume_shown(v)

    def volume_shown(self, v: float) -> None:
        for w in self.get_windows():
            if isinstance(w, SoundWindow):
                if abs(w.vol.get_value() - v) > 0.01:
                    w.vol.set_value(v)
                w.vol_button.set_icon_name(volume_icon(v))

    def changed(self) -> None:
        cur = self.player.current
        if self.counted is not None and (cur is None or cur.get("key") != self.counted.get("key")):
            sync.played(self.counted, self.listened)  # the song that just ended or was skipped
            self.kick_sync()
            self.counted, self.listened = None, 0.0
            if self.sleep_at_end:
                self.sleep_at_end = False
                if cur is not None and not self.player.paused:
                    self.player.toggle()
        if cur is not None and self.counted is None:
            self.counted = cur
        self.mpris.changed()
        for fn in self.player_listeners:
            fn()
        if cur is None and self.held:
            self.held = False
            self.release()

    def count(self) -> bool:
        if self.player.current is not None and not self.player.paused:
            self.listened += 1
        return True

    def keep_playing(self) -> None:
        if not self.held:
            self.held = True
            self.hold()

    def sleep(self, when: str) -> None:
        if self.sleep_id:
            GLib.source_remove(self.sleep_id)
            self.sleep_id = 0
        self.sleep_at_end = when == "song"
        if when.isdigit():
            def stop():
                self.sleep_id = 0
                if self.player.current is not None and not self.player.paused:
                    self.player.toggle()
                return False

            self.sleep_id = GLib.timeout_add_seconds(int(when) * 60, stop)
        w = self.props.active_window
        if isinstance(w, SoundWindow):
            w.toast({"off": "Sleep timer off", "song": "Stops at the end of this song"}.get(when, f"Stops in {when} minutes"))

    def open_web(self) -> None:
        cfg = config.load()
        if cfg.server:
            Gtk.UriLauncher(uri=cfg.server.rstrip("/") + "/sound").launch(self.props.active_window, None, None)

    def shortcuts(self) -> None:
        from .widgets import shortcuts_dialog

        shortcuts_dialog([("Sound", [("Play or pause", "space"), ("Refresh library", "<Control>r"),
                                     ("Quit", "<Control>q")])]).present(self.props.active_window)

    def do_shutdown(self) -> None:
        if self.counted is not None:
            sync.played(self.counted, self.listened)
        self.mpris.stop()
        self.player.close()
        Adw.Application.do_shutdown(self)
