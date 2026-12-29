"""Curosound on the desktop: its own window and app (org.curo.Music), playing the synced Music folder from the disk,
offline too, and the server's other songs as streams. Laid out as the web's Sound: a sidebar (Home, Songs, Albums,
Artists, Genres, Liked Songs, playlists), the page, the queue as a right panel and a flat player bar. GNOME's media
controls drive it through MPRIS. Closing the window while music plays keeps it playing; Raise brings the window back.

It plays a song from the synced Music folder when the song is there, offline too; a song that isn't streams from the server
as its original file (never re-encoded, Range for instant seeking). The songs carry their covers and lyrics; the
data the web's Sound has besides (likes, playlists, mixes, play counts, genres) is in Music/.curodav/sound/, which the
server writes and Syncthing brings down. A like, a playlist change or a play is kept in a small queue that Curo's
background service sends (music/sync.py); Sound shows it at once. The files are never changed. Library care, adding songs,
editing details and covers, Guess the song and statistics stay on the web (⋯ → Open on the Web).
"""

from __future__ import annotations

import os
import time

import re
import sys
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk  # noqa: E402

from .. import config, paths  # noqa: E402
from ..music import art, filters, sync  # noqa: E402
from ..music.library import Library  # noqa: E402
from ..music.player import Player, PlayerError  # noqa: E402
from .bell import BellButton, board_of, toast_failures  # noqa: E402
from .sound_filters import FilterButton, filterable  # noqa: E402
from .widgets import background, esc, flat_button  # noqa: E402
from .window import scroller, section, vbox  # noqa: E402

APP_ID = "org.curo.Music"
PLACES = (("home", "Home", "go-home-symbolic"), ("songs", "Songs", "folder-music-symbolic"),
          ("albums", "Albums", "media-optical-symbolic"), ("artists", "Artists", "system-users-symbolic"),
          ("genres", "Genres", "view-grid-symbolic"), ("liked", "Liked Songs", "emote-love-symbolic"))
CSS = """
.cover { border-radius: 8px; }
.cover-small { border-radius: 4px; }
picture.cover.round { border-radius: 9999px; }
.album-card { padding: 6px; border-radius: 12px; }
.album-card:hover { background: alpha(currentColor, 0.06); }
.player-bar { padding: 8px 14px; border-top: 1px solid alpha(currentColor, 0.1); }
.time { font-feature-settings: "tnum"; font-size: 0.85em; opacity: 0.6; }
.liked { color: #e01b24; }
.lyric { font-size: 1.35em; font-weight: 600; opacity: 0.38; padding: 6px 0; }
.lyric.now { opacity: 1; }
.lyric.plain { opacity: 0.9; font-weight: 400; font-size: 1.15em; }
.queue-now { font-weight: 700; }
.calm-list { background: none; }
.page-title { font-size: 2em; font-weight: 800; }
.big-title { font-size: 2.6em; font-weight: 800; line-height: 1.05; }
.big-play { min-width: 52px; min-height: 52px; }
.big-play image { -gtk-icon-size: 22px; }
.mosaic { border-radius: 12px; }
.on-art { color: white; opacity: 0.92; }
.link-like { padding: 0 2px; min-height: 0; font-weight: 700; }
.calm-list > row, .song-list > row { border-radius: 8px; padding: 4px 8px; margin: 1px 0; }
.calm-list > row:hover, .song-list > row:hover { background: alpha(currentColor, 0.05); }
.calm-list > row:selected, .song-list > row:selected { background: alpha(@accent_bg_color, 0.22); }
.calm-list > row.drop-here { box-shadow: inset 0 2px @accent_bg_color; }
.pick-bar { background: @popover_bg_color; border-radius: 999px; padding: 6px 10px; box-shadow: 0 4px 18px alpha(black, 0.35); }
.song-list { background: none; }
.hover-only { opacity: 0; }
row:hover .hover-only, .hover-only:focus, .hover-only:checked, .hover-only.liked { opacity: 1; }
.grey { opacity: 0.55; font-feature-settings: "tnum"; font-size: 0.9em; }
.album-grid { background: none; }
.album-grid > child { padding: 8px; border-radius: 12px; }
.album-grid > child:hover { background: alpha(currentColor, 0.05); }
.chip { border-radius: 99px; padding: 2px 12px; min-height: 26px; }
.group-title { font-weight: 700; opacity: 0.7; margin-top: 8px; }
.full-lyrics { background: @window_bg_color; }
.full-name { font-size: 1.6em; font-weight: 800; }
/* Every line is laid out at the size of the sung line (so it wraps and takes its room as that line) and drawn smaller
   while it is not sung: the line that grows never pushes the others, overlaps them or runs past the edge. */
.full-lyrics .lyric { font-size: 2.3em; font-weight: 700; opacity: 0.32; padding: 8px 0; transform-origin: left center;
  transform: scale(0.739); transition: opacity 250ms, transform 250ms; }
.full-lyrics.lyrics-small .lyric { font-size: 1.7em; transform: scale(0.765); }
.full-lyrics.lyrics-large .lyric { font-size: 2.9em; transform: scale(0.724); }
.full-lyrics .lyric.past { opacity: 0.2; }
.full-lyrics .lyric.now { opacity: 1; transform: none; }
.full-lyrics .lyric.plain { font-size: 1.3em; font-weight: 500; opacity: 0.9; transform: none; }
"""


MIX_COLOURS = ["#7c5cff", "#14b8a6", "#ff7a59", "#4f46e5", "#f59e0b", "#d946ef", "#38bdf8", "#22c55e", "#f43f5e"]
MIX_ICONS = {"on-repeat": "media-playlist-repeat-symbolic", "recently-played": "document-open-recent-symbolic",
             "most-played": "starred-symbolic", "favourites": "emote-love-symbolic"}


class MadeArt(Gtk.Widget):
    """A playlist's or mix's picture when it has no four album covers (the web's): three colours from its name blended as
    soft shapes."""

    def __init__(self, name: str, size: int):
        super().__init__(width_request=size, height_request=size, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        import zlib

        n = zlib.crc32(name.encode())
        k = len(MIX_COLOURS)
        one, two, three = n % k, (n % k + 1 + (n >> 5) % (k - 1)) % k, (n >> 9) % k
        self.colours = [MIX_COLOURS[one], MIX_COLOURS[two], MIX_COLOURS[three]]
        self.shape = (n >> 11) % 4

    def do_snapshot(self, snapshot) -> None:
        from gi.repository import Gsk

        w, h = self.get_width(), self.get_height()
        rect = Graphene.Rect().init(0, 0, w, h)
        clip = Gsk.RoundedRect()
        clip.init_from_rect(rect, 12)
        snapshot.push_rounded_clip(clip)
        a, b, c = (Gdk.RGBA() for _ in range(3))
        a.parse(self.colours[0]), b.parse(self.colours[1]), c.parse(self.colours[2])
        snapshot.append_color(a, rect)
        spots = [((0.85, 0.15, 0.75), b), ((0.1, 0.95, 0.65), c)] if self.shape % 2 == 0 else [((0.15, 0.2, 0.7), b), ((0.9, 0.85, 0.7), c)]
        for (x, y, r), col in spots:
            col.alpha = 0.85
            circle = Gsk.RoundedRect()
            circle.init_from_rect(Graphene.Rect().init(x * w - r * w, y * h - r * h, 2 * r * w, 2 * r * h), r * w)
            snapshot.push_rounded_clip(circle)
            snapshot.append_color(col, Graphene.Rect().init(0, 0, w, h))
            snapshot.pop()
        snapshot.pop()


def made_art(name: str, size: int, icon: str = "") -> Gtk.Widget:
    over = Gtk.Overlay(child=MadeArt(name, size), halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    over.add_overlay(Gtk.Image(icon_name=icon or "starred-symbolic", pixel_size=max(16, size // 4), css_classes=["on-art"],
                               halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER))
    return over


def collection_art(tracks: list[dict[str, Any]], size: int, name: str, icon: str = "", made: bool = False) -> Gtk.Widget:
    """Four of its albums' covers in a grid; with fewer than four albums (or always, for tops and liked songs), made art."""
    firsts, seen = [], set()
    for t in tracks:
        k = art.album_key(t)
        if (t.get("path") or t.get("server_id")) and k not in seen:  # a song that streams has its cover on the server
            seen.add(k)
            firsts.append(t)
        if len(firsts) == 4:
            break
    if made or len(firsts) < 4:
        return made_art(name, size, icon)
    grid = Gtk.Grid(css_classes=["mosaic"], overflow=Gtk.Overflow.HIDDEN, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    for i, t in enumerate(firsts):
        c = Cover(t, size // 2)
        c.set_css_classes([])
        grid.attach(c, i % 2, i // 2, 1, 1)
    return grid


def own_picture(under: Gtk.Widget, uid: str, stamp: str, size: int) -> Gtk.Widget:
    over = Gtk.Overlay(child=under, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    shown = Gtk.Picture(width_request=size, height_request=size, can_shrink=True, content_fit=Gtk.ContentFit.COVER,
                        css_classes=["cover"], visible=False)
    over.add_overlay(shown)

    def got(path) -> bool:
        if path:
            shown.set_filename(str(path))
            shown.set_visible(True)
        return False

    import threading

    threading.Thread(target=lambda: GLib.idle_add(got, art.playlist_picture(uid, stamp)), name="sound-playlist-picture", daemon=True).start()
    return over


class Blurred(Gtk.Widget):
    """The cover, blurred and darkened, behind the full-window lyrics (as the web Sound's full screen)."""

    def __init__(self):
        super().__init__(hexpand=True, vexpand=True, can_target=False)
        self.texture: Gdk.Texture | None = None

    def set_texture(self, texture: Gdk.Texture | None) -> None:
        self.texture = texture
        self.queue_draw()

    def do_snapshot(self, sn) -> None:
        w, h = self.get_width(), self.get_height()
        if self.texture is not None:
            side = max(w, h) * 1.3
            sn.push_blur(70)
            sn.append_texture(self.texture, Graphene.Rect().init((w - side) / 2, (h - side) / 2, side, side))
            sn.pop()
            sn.append_color(Gdk.RGBA(red=0.06, green=0.06, blue=0.08, alpha=0.62), Graphene.Rect().init(0, 0, w, h))


def clock(seconds: float) -> str:
    s = int(seconds or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def who(t: dict[str, Any]) -> str:
    return t.get("albumartist") or t.get("artist") or ""


# Search language, as the web's: artist:, album:, genre:, year:>1990, is:liked, -word, plain words ---------------------

TERM = re.compile(r'(-?)(?:(\w+):)?("[^"]*"|\S+)')


def matches(t: dict[str, Any], query: str) -> bool:
    text = f"{t.get('title', '')} {t.get('artist', '')} {t.get('albumartist', '')} {t.get('album', '')}".casefold()
    for neg, key, value in TERM.findall(query.strip()):
        value = value.strip('"').casefold()
        if not value:
            continue
        if key == "is":
            ok = value == "liked" and bool(t.get("favourite"))
        elif key == "year":
            m = re.match(r"([<>]=?|=)?(\d{4})", value)
            year = int(t.get("year") or 0)
            if not m or not year:
                ok = False
            else:
                op, n = m.group(1) or "=", int(m.group(2))
                ok = {"<": year < n, "<=": year <= n, ">": year > n, ">=": year >= n, "=": year == n}[op]
        elif key in ("artist", "album", "genre", "title"):
            field = (f"{t.get('artist', '')} {t.get('albumartist', '')}" if key == "artist" else str(t.get(key, ""))).casefold()
            ok = value in field
        else:
            ok = (f"{key}:{value}" if key else value) in text
        if ok == bool(neg):
            return False
    return True


class Covers:
    """One worker for every cover on screen, newest asks first (what was just scrolled to), pictures kept in memory by
    album. A thread per cover made thousands of threads on a big library (István, 2026-12-24: "it is very slow")."""

    def __init__(self) -> None:
        import collections
        import threading

        self.asks: collections.deque = collections.deque()
        self.ready = threading.Event()
        self.textures: collections.OrderedDict = collections.OrderedDict()
        threading.Thread(target=self.work, name="sound-covers", daemon=True).start()

    def forget(self) -> None:
        self.textures.clear()

    def ask(self, widget: "Cover", track: dict[str, Any], size: int) -> None:
        key = (art.album_key(track), 128 if size <= 128 else 256 if size <= 256 else 512)
        widget.want = key
        if key in self.textures:
            self.textures.move_to_end(key)
            widget.set_content_fit(Gtk.ContentFit.COVER)
            widget.set_paintable(self.textures[key])
            return
        self.asks.append((key, dict(track), size, widget))
        if len(self.asks) > 400:  # long scrolled past: never drawn
            self.asks.popleft()
        self.ready.set()

    def work(self) -> None:
        import os
        import threading

        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        except (AttributeError, OSError):
            pass
        while True:
            self.ready.wait()
            try:
                key, track, size, widget = self.asks.pop()
            except IndexError:
                self.ready.clear()
                continue
            if widget.want != key:
                continue  # the row shows another song now
            try:
                path = art.cover(track, size)
            except Exception:  # noqa: BLE001
                path = None
            if path:
                GLib.idle_add(self.show, key, str(path), widget)

    def show(self, key, path: str, widget: "Cover") -> bool:
        tex = self.textures.get(key)
        if tex is None:
            try:
                tex = Gdk.Texture.new_from_filename(path)
            except GLib.Error:
                return False
            self.textures[key] = tex
            while len(self.textures) > 500:
                self.textures.popitem(last=False)
        if widget.want == key:
            widget.set_content_fit(Gtk.ContentFit.COVER)
            widget.set_paintable(tex)
        return False


COVERS: Covers | None = None


class Cover(Gtk.Picture):
    """A song's or album's cover at a size; a music note until it is there."""

    def __init__(self, track: dict[str, Any] | None, size: int):
        super().__init__(width_request=size, height_request=size, can_shrink=True, content_fit=Gtk.ContentFit.COVER,
                         css_classes=["cover" if size > 56 else "cover-small", "card"], hexpand=False, vexpand=False,
                         halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        self.size = size
        self.want = None
        self.set_track(track)

    def do_measure(self, orientation, for_size):  # always its own size, whatever the picture's
        return self.size, self.size, -1, -1

    def do_snapshot(self, snapshot) -> None:
        if not self.has_css_class("round"):
            return Gtk.Picture.do_snapshot(self, snapshot)
        from gi.repository import Gsk

        w, h = self.get_width(), self.get_height()
        clip = Gsk.RoundedRect()
        clip.init_from_rect(Graphene.Rect().init(0, 0, w, h), min(w, h) / 2)
        snapshot.push_rounded_clip(clip)  # an artist's picture is a circle
        tint = Gdk.RGBA()
        tint.parse("rgba(127,127,127,0.16)")
        snapshot.append_color(tint, Graphene.Rect().init(0, 0, w, h))
        Gtk.Picture.do_snapshot(self, snapshot)
        snapshot.pop()

    def set_track(self, track: dict[str, Any] | None) -> None:
        global COVERS
        self.want = None
        self.set_content_fit(Gtk.ContentFit.SCALE_DOWN)  # the note stays small until the cover comes
        self.set_paintable(Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).lookup_icon(
            "folder-music-symbolic", None, max(16, self.size // 3), 1, Gtk.TextDirection.NONE, 0))
        if not track or not track.get("path"):
            return
        if COVERS is None:
            COVERS = Covers()
        COVERS.ask(self, track, self.size)


def recycled(n: int, setup: Callable[[], Gtk.Widget], bind: Callable[[Gtk.Widget, int], None],
             activate: Callable[[int], None] | None, grid: bool = False,
             picked: Callable[[list[int], Callable[[], None]], None] | None = None) -> Gtk.Widget:
    """A long list or grid that makes only the rows on screen and reuses them while scrolling. With `picked`, songs can be
    picked several at once (Ctrl or Shift click, or a rubber band dragged over them); a plain click still plays."""
    strings = Gtk.StringList.new([str(i) for i in range(n)])
    model = Gtk.MultiSelection(model=strings) if picked else Gtk.NoSelection(model=strings)
    factory = Gtk.SignalListItemFactory()
    factory.connect("setup", lambda _f, item: item.set_child(setup()))
    factory.connect("bind", lambda _f, item: bind(item.get_child(), int(item.get_item().get_string())))
    if grid:
        view = Gtk.GridView(model=model, factory=factory, max_columns=12, min_columns=1, single_click_activate=True,
                            css_classes=["album-grid"])
    elif picked:
        view = Gtk.ListView(model=model, factory=factory, enable_rubberband=True, css_classes=["song-list"])

        def changed(*_a) -> None:
            bits = model.get_selection()
            picked([bits.get_nth(k) for k in range(bits.get_size())], model.unselect_all)

        model.connect("selection-changed", changed)
        view.unselect = model.unselect_all
    else:
        view = Gtk.ListView(model=model, factory=factory, single_click_activate=True, css_classes=["song-list"])
    if activate:
        view.connect("activate", lambda _v, pos: activate(pos))
    clamp = Adw.ClampScrollable(maximum_size=1200, tightening_threshold=700, child=view, margin_start=18, margin_end=18,
                                margin_bottom=18)
    return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)


LONG = 120  # rows past which a list is made as it scrolls


class SoundWindow(Adw.ApplicationWindow):
    def __init__(self, app: "SoundApp"):
        super().__init__(application=app, title="Music", default_width=1180, default_height=780,
                         width_request=360, height_request=480)
        self.app = app
        self.lib: Library = app.lib
        self.player: Player = app.player
        self.place = "home"
        self.query = ""
        self.pages: dict[str, tuple[int, str, Adw.NavigationPage]] = {}
        self.filters: dict[str, str] = {}  # the web's Filters: genre, decade, country, language, liked (sound_filters.py)
        self.sorts = dict(filters.DEFAULT_ORDER)
        self.only = ""  # what search results show: "" for all, songs, albums, artists, playlists
        self.listed: list[dict[str, Any]] = []
        self.connect("close-request", self.on_close)

        self.toasts = Adw.ToastOverlay()
        root = Adw.ToolbarView(content=self.toasts)
        # one header bar over the whole window: Back, search in the middle, the menu
        head = Adw.HeaderBar()
        self.back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Back", visible=False)
        self.back.connect("clicked", lambda _b: self.nav.pop())
        head.pack_start(self.back)
        self.entry = Gtk.SearchEntry(placeholder_text="Search songs, albums, artists", width_request=420)
        self.entry.connect("search-changed", lambda e: self.search(e.get_text()))
        self.entry.connect("stop-search", lambda e: e.set_text(""))
        self.entry.set_key_capture_widget(self)  # typing anywhere searches
        self.filter_button = FilterButton(self)
        title = Gtk.Box(spacing=6)
        title.append(self.entry)
        self.filter_holder = Gtk.Box()  # the small breakpoint hides the holder; the button's own visibility follows the page
        self.filter_holder.append(self.filter_button)
        title.append(self.filter_holder)
        head.set_title_widget(title)
        head.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=self.app_menu(), tooltip_text="Menu", primary=True))
        head.pack_end(BellButton(board_of(app)))  # reading the folder lives here, not as a spinner (István 2026-12-26)
        toast_failures(board_of(app), self.toasts)
        root.add_top_bar(head)
        root.add_bottom_bar(Gtk.WindowHandle(child=self.player_bar()))  # held and dragged anywhere empty, the window moves
        self.over = Gtk.Overlay(child=root)  # the full-window lyrics go over everything
        self.set_content(self.over)
        self.full = None
        self.pick_bar = self.picked_bar()
        self.over.add_overlay(self.pick_bar)

        self.queue_panel = Adw.OverlaySplitView(sidebar_position=Gtk.PackType.END, show_sidebar=False,
                                                max_sidebar_width=360, min_sidebar_width=280)
        self.toasts.set_child(self.queue_panel)
        self.split = Adw.OverlaySplitView(max_sidebar_width=230, min_sidebar_width=190, sidebar_width_fraction=0.2)
        self.queue_panel.set_content(self.split)
        self.queue_panel.set_sidebar(self.queue_view())

        self.places = Gtk.ListBox(css_classes=["navigation-sidebar"], margin_top=6)
        self.places.connect("row-activated", lambda _l, r: self.go(r.key))
        self.places.connect("row-activated", lambda *_a: self.split.get_collapsed() and self.split.set_show_sidebar(False))
        self.split.set_sidebar(Gtk.WindowHandle(child=Gtk.ScrolledWindow(child=self.places, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)))

        # content: a navigation view, so an album or artist opens over its list and Back returns
        self.nav = Adw.NavigationView()
        self.nav.connect("notify::visible-page", lambda *_a: self.back.set_visible(self.nav.get_navigation_stack().get_n_items() > 1))
        self.split.set_content(Gtk.WindowHandle(child=self.nav))
        self.fill_places()
        cfg = config.load()
        start = cfg.sound_last_page if cfg.sound_start == "last" else "home"
        self.go(start if start in ("home", "songs", "albums", "artists", "genres", "liked") or start.startswith("playlist:") else "home")
        self.narrow_layout(head)

        keys = Gtk.ShortcutController(scope=Gtk.ShortcutScope.MANAGED)
        keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("<Control>f"),
                                       action=Gtk.CallbackAction.new(lambda *_a: (self.entry.grab_focus(), True)[1])))
        keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("Escape"),
                                       action=Gtk.CallbackAction.new(lambda *_a: self.escape())))
        self.add_controller(keys)

        self.app.player_listeners.append(self.on_player)
        GLib.timeout_add(500, self.tick)

    # sidebar -------------------------------------------------------------------------------------------------------

    def fill_places(self) -> None:
        keep = self.place
        while (r := self.places.get_row_at_index(0)) is not None:
            self.places.remove(r)
        for key, label, icon in PLACES:
            self.places.append(self.place_row(key, label, icon))
        head = Gtk.ListBoxRow(activatable=False, selectable=False)
        hb = Gtk.Box(spacing=6, margin_top=14, margin_start=6, margin_end=2)
        hb.append(Gtk.Label(label="Playlists", xalign=0, hexpand=True, css_classes=["heading", "dim-label"]))
        hb.append(flat_button("list-add-symbolic", "New Playlist", self.new_playlist))
        head.set_child(hb)
        self.places.append(head)
        for p in sync.playlists():
            r = self.place_row("playlist:" + p["uid"], p.get("name") or "Playlist", "view-list-symbolic")
            self.context(r, lambda uid=p["uid"]: self.many_menu(lambda: self.playlist_songs(uid), playlist=uid))
            self.places.append(r)
        self.select_place(keep)

    def place_row(self, key: str, label: str, icon: str) -> Gtk.ListBoxRow:
        r = Gtk.ListBoxRow()
        r.key = key
        b = Gtk.Box(spacing=12, margin_top=2, margin_bottom=2)
        b.append(Gtk.Image(icon_name=icon))
        b.append(Gtk.Label(label=label, xalign=0, ellipsize=3))
        r.set_child(b)
        return r

    def select_place(self, key: str) -> None:
        i = 0
        while (r := self.places.get_row_at_index(i)) is not None:
            if getattr(r, "key", None) == key:
                self.places.select_row(r)
                return
            i += 1

    # pages ---------------------------------------------------------------------------------------------------------

    def page(self, title: str, body: Gtk.Widget, search: bool = True, menu: Gio.Menu | None = None) -> Adw.NavigationPage:
        """A page under the window's one header bar (search and menu live there)."""
        return Adw.NavigationPage(title=title, child=body)

    def app_menu(self) -> Gio.Menu:
        m = Gio.Menu()
        m.append("Open on the Web", "app.web")
        m.append("Refresh Library", "app.refresh")
        m.append("Settings", "app.preferences")
        m.append("Keyboard Shortcuts", "app.shortcuts")
        m.append("Quit", "app.quit")
        return m

    def go(self, key: str) -> None:
        if key != getattr(self, "place", None) and config.load().sound_start == "last":
            cfg = config.load()
            cfg.sound_last_page = key
            config.save(cfg)
        self.place = key
        self.select_place(key)
        if self.entry.get_text():
            self.entry.set_text("")  # its handler shows the place
            return
        self.nav.replace([self.kept_page(key)])

    def kept_page(self, key: str) -> Adw.NavigationPage:
        """Pages are kept while the library stays the same, scroll place and all: going back to one is instant."""
        self.filter_button.set_visible(filterable(key))
        sig = repr((sorted(self.filters.items()), sorted(self.sorts.items())))
        hit = self.pages.get(key)
        if hit is not None and hit[0] == self.lib.gen and hit[1] == sig and hit[2].get_parent() is None:
            return hit[2]
        page = self.build(key)
        self.pages[key] = (self.lib.gen, sig, page)
        return page

    # filters (the header's Filters button) ---------------------------------------------------------------------------

    def kept(self, tracks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The songs the Filters keep."""
        return filters.pick(tracks, self.filters)

    def filters_changed(self) -> None:
        self.filter_button.paint()
        if self.query.strip():
            self.search(self.query)
        else:
            self.nav.replace([self.kept_page(self.place)])
        if self.filter_button.pop.get_visible():
            GLib.idle_add(lambda: (self.filter_button.fill(), False)[1])

    def set_filter(self, key: str, value: str) -> None:
        if value:
            self.filters[key] = value
        else:
            self.filters.pop(key, None)
        self.filters_changed()

    def set_order(self, kind: str, value: str) -> None:
        self.sorts[kind] = value
        self.filters_changed()

    def set_only(self, value: str) -> None:
        self.only = value
        self.filters_changed()

    def clear_filters(self) -> None:
        self.filters.clear()
        self.filters_changed()

    def drop_pages(self, *keys: str) -> None:
        for k in keys or list(self.pages):
            self.pages.pop(k, None)

    def titled(self, title: str, body: Gtk.Widget, sub: str = "", inset: int = 0) -> Gtk.Widget:
        """Every page starts with its title, so the search above always has room before the content."""
        page = vbox(0)
        head = vbox(2, margin_top=22, margin_bottom=4, margin_start=18 + inset, margin_end=18)
        head.append(Gtk.Label(label=title, xalign=0, css_classes=["page-title"]))
        if sub:
            head.append(Gtk.Label(label=sub, xalign=0, css_classes=["dim-label"]))
        page.append(Adw.Clamp(maximum_size=1200, tightening_threshold=700, child=head))  # lined up with the page under it
        body.set_vexpand(True)
        page.append(body)
        return page

    def build(self, key: str) -> Adw.NavigationPage:
        if key == "home":
            return self.page("Home", self.titled(greeting(), self.home()))
        if key == "songs":
            songs = filters.order_songs(self.kept(self.lib.tracks()), self.sorts["songs"])
            return self.page("Songs", self.titled("Songs", self.song_list(songs), f"{len(songs)} songs", inset=8))
        if key == "albums":
            albums = filters.albums(self.kept(self.lib.tracks()), self.sorts["albums"])
            return self.page("Albums", self.titled("Albums", self.album_grid(albums), f"{len(albums)} albums"))
        if key == "artists":
            artists = filters.artists(self.kept(self.lib.tracks()), self.sorts["artists"])
            return self.page("Artists", self.titled("Artists", self.artist_grid(artists), f"{len(artists)} artists"))
        if key == "genres":
            genres = filters.genres(self.kept(self.lib.tracks()), self.sorts["genres"])
            return self.page("Genres", self.titled("Genres", self.genre_grid(genres), f"{len(genres)} genres"))
        if key == "liked":
            liked = self.lib.where("favourite = 1")
            if self.sorts["songs"] != "album" or self.filters:
                liked = filters.order_songs(self.kept(liked), self.sorts["songs"])
            if not liked:
                return self.page("Liked Songs", Adw.StatusPage(
                    icon_name="emote-love-symbolic", title="No Liked Songs", vexpand=True),
                    search=False)
            return self.page("Liked Songs", self.song_list(liked, heading="Liked Songs", kind="Playlist", icon="emote-love-symbolic",
                                                           made=True))
        if key.startswith("playlist:"):
            uid = key.split(":", 1)[1]
            p = next((x for x in sync.playlists() if x["uid"] == uid), {"name": "Playlist", "tracks": []})
            songs = self.kept(self.lib.by_rel(p.get("tracks") or [], missing=config.load().sound_show_missing))
            return self.page(p.get("name") or "Playlist", self.song_list(songs, heading=p.get("name"), playlist=uid, kind="Playlist",
                                                                         description=p.get("description") or "",
                                                                         icon="view-list-bullet-symbolic", picture=p.get("picture") or ""))
        return self.page("Home", self.home())

    def search(self, text: str) -> None:
        """One search for everything, as you type: songs, albums, artists and playlists, grouped. The web's search words
        work (artist:, album:, year:>2000, genre:, is:liked, -word). Empty again: back to where you were."""
        self.query = text
        if not text.strip():
            self.nav.replace([self.kept_page(self.place)])
            return
        self.filter_button.set_visible(True)
        self.nav.replace([self.page("Search", self.titled(f"Results for “{text.strip()}”", self.results(text, self.only)))])

    def results(self, text: str, only: str = "") -> Gtk.Widget:
        songs = [t for t in self.kept(self.lib.tracks()) if matches(t, text)]
        if self.sorts["songs"] != "album":
            songs = filters.order_songs(songs, self.sorts["songs"])
        words = " ".join(w for w in text.split() if ":" not in w and not w.startswith("-")).casefold()
        albums, seen = [], set()
        for t in songs:
            k = (who(t), t.get("album") or "")
            if k[1] and k not in seen:
                seen.add(k)
                albums.append({"artist": k[0], "album": k[1], "path": t.get("path")})
        artists = sorted({who(t) for t in songs if who(t) and (not words or words in who(t).casefold())}, key=str.casefold)
        lists = [p for p in sync.playlists() if words and words in (p.get("name") or "").casefold()]
        col = vbox(10, margin_top=14, margin_bottom=24, margin_start=18, margin_end=18)
        if not (songs or albums or artists or lists):
            col.append(Adw.StatusPage(icon_name="system-search-symbolic", title="No Results", vexpand=True))
            return scroller(col, 1200)
        if only == "songs":
            page = vbox(0)
            page.append(Adw.Clamp(maximum_size=1200, child=col))
            page.append(self.song_list(songs))
            return page
        if only in ("", "songs") and songs:
            col.append(Gtk.Label(label=f"Songs · {len(songs)}", xalign=0, css_classes=["group-title"]))
            lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["calm-list"])
            for i, t in enumerate(songs[:8]):
                lb.append(self.song_row(t, songs, i))
            col.append(lb)
        if only in ("", "albums") and albums:
            col.append(Gtk.Label(label=f"Albums · {len(albums)}", xalign=0, css_classes=["group-title"]))
            col.append(self.album_flow(albums if only else albums[:12]))
        if only in ("", "artists") and artists:
            col.append(Gtk.Label(label=f"Artists · {len(artists)}", xalign=0, css_classes=["group-title"]))
            lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["calm-list"])
            for name in artists if only else artists[:8]:
                r = Gtk.ListBoxRow()
                b = Gtk.Box(spacing=12, margin_top=2, margin_bottom=2)
                b.append(Gtk.Image(icon_name="avatar-default-symbolic", pixel_size=32))
                b.append(Gtk.Label(label=name, xalign=0, hexpand=True, ellipsize=3))
                r.set_child(b)
                r.name = name
                lb.append(r)
            lb.connect("row-activated", lambda _l, r: self.open_artist(r.name))
            col.append(lb)
        if only in ("", "playlists") and lists:
            col.append(Gtk.Label(label=f"Playlists · {len(lists)}", xalign=0, css_classes=["group-title"]))
            lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["calm-list"])
            for p in lists:
                r = Gtk.ListBoxRow()
                b = Gtk.Box(spacing=12, margin_top=2, margin_bottom=2)
                b.append(Gtk.Image(icon_name="view-list-symbolic", pixel_size=24))
                b.append(Gtk.Label(label=p.get("name") or "Playlist", xalign=0, hexpand=True))
                r.set_child(b)
                r.key = "playlist:" + p["uid"]
                lb.append(r)
            lb.connect("row-activated", lambda _l, r: self.go(r.key))
            col.append(lb)
        return scroller(col, 1200)

    # Home: recently added albums, liked songs, playlists -----------------------------------------------------------

    def choose_folder(self) -> None:
        """The music folder for this computer, from an empty library (the same choice as Settings, Music Folder)."""
        from .. import config
        from ..music import sync

        def done(d, res) -> None:
            try:
                f = d.select_folder_finish(res)
            except GLib.Error:
                return
            cfg = config.load()
            cfg.sound_folder = "" if Path(f.get_path()) == sync.synced_music() else f.get_path()
            config.save(cfg)
            self.app.refresh()

        Gtk.FileDialog(title="Music Folder").select_folder(self, None, done)

    def home(self) -> Gtk.Widget:
        col = vbox(28, margin_top=18, margin_bottom=32, margin_start=18, margin_end=18)
        counts = self.lib.counts()
        if not counts["tracks"]:
            empty_ = Adw.StatusPage(icon_name="folder-music-symbolic", title="No Music Yet", vexpand=True)
            choose = Gtk.Button(label="Choose Folder…", halign=Gtk.Align.CENTER, css_classes=["pill", "suggested-action"])
            choose.connect("clicked", lambda _b: self.choose_folder())
            empty_.set_child(choose)
            col.append(empty_)
            return scroller(col, 1200)
        albums = self.lib.where("album != '' AND path != ''", order="mtime DESC")
        seen, recent = set(), []
        for t in albums:
            k = (who(t), t["album"])
            if k not in seen:
                seen.add(k)
                recent.append({"artist": who(t), "album": t["album"]})
            if len(recent) == 12:
                break
        if recent:
            section(col, "Recently Added", self.album_flow(recent))
        mixes = [m for m in sync.mixes() if m.get("tracks") and m.get("key") != "favourites"]
        if mixes:
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, min_children_per_line=1,
                               row_spacing=8, column_spacing=8, valign=Gtk.Align.START)
            for m in mixes[:12]:
                songs = self.lib.by_rel(m["tracks"])
                if not songs:
                    continue
                card = vbox(6, css_classes=["album-card"], width_request=188, halign=Gtk.Align.START)
                card.append(Cover(songs[0], 176))
                card.append(Gtk.Label(label=m["name"], xalign=0, ellipsize=3, css_classes=["heading"]))
                card.append(Gtk.Label(label=f"{len(songs)} song" + ("" if len(songs) == 1 else "s"), xalign=0, css_classes=["dim-label", "caption"]))
                click = Gtk.GestureClick()
                click.connect("released", lambda *_a, m=m: self.open_mix(m))
                card.add_controller(click)
                flow.append(card)
                flow.get_last_child().set_halign(Gtk.Align.START)
            if flow.get_first_child() is not None:
                section(col, "Made From Your Listening", flow)
        liked = self.lib.where("favourite = 1")[:6]
        if liked:
            show_all = Gtk.Button(label="Show All", css_classes=["flat"])
            show_all.connect("clicked", lambda _b: self.go("liked"))
            lb = section(col, "Liked Songs", Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["calm-list"]), suffix=show_all)
            for i, t in enumerate(liked):
                lb.append(self.song_row(t, liked, i))
            lb.connect("row-activated", lambda _l, r: r.play())
        return scroller(col, 1200)

    # lists -----------------------------------------------------------------------------------------------------------

    def song_list(self, tracks: list[dict[str, Any]], heading: str | None = None, album: dict | None = None,
                  playlist: str | None = None, kind: str = "", icon: str = "", made: bool = False, description: str = "",
                  picture: str = "") -> Gtk.Widget:
        self.listed = tracks
        col = vbox(18, margin_top=18, margin_bottom=32, margin_start=18, margin_end=18)
        if album or heading:
            if album:
                pic = Cover(tracks[0] if tracks else None, 200)
                sub = [album.get("artist") or ""]
                years = sorted({t.get("year") for t in tracks if t.get("year")})
                if years:
                    sub.append(years[0])
                kind = "Single" if len(tracks) <= 3 else "Album"
                title = album.get("album") or ""
            else:
                pic = collection_art(tracks, 200, heading or "", icon, made)
                if playlist and picture:  # the playlist's own picture, set on the web: over the made art once it's here
                    pic = own_picture(pic, playlist, picture, 200)
                sub = []
                title = heading or ""
            here = [t for t in tracks if not t.get("missing")]
            sub.append(f"{len(here)} song" + ("s" if len(here) != 1 else ""))
            total = sum(t.get("duration") or 0 for t in here)
            if total:
                sub.append(clock(total))
            col.append(self.head(pic, kind, title, " · ".join(x for x in sub if x), here, description, playlist,
                                 artist_link=(album or {}).get("artist")))
        if not tracks:
            col.append(Adw.StatusPage(icon_name="folder-music-symbolic", title="No Songs", vexpand=True))
            return scroller(col, 1200)
        if len(tracks) > LONG:
            page = vbox(0)
            if col.get_first_child() is not None:
                page.append(Adw.Clamp(maximum_size=1200, child=col))
                col.set_margin_bottom(6)
            page.append(recycled(len(tracks), lambda: self.song_cell(), lambda w, i: self.bind_song(w, tracks, i, playlist),
                                 lambda i: time.monotonic() - getattr(self, "played_at", 0) > 0.5 and self.play(tracks, i),  # Enter
                                 picked=lambda idx, clear: self.picked(tracks, idx, playlist, clear)))
            return page
        movable = bool(playlist) and self.editable(playlist)
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.MULTIPLE, css_classes=["calm-list"])
        for i, t in enumerate(tracks):
            r = self.song_row(t, tracks, i, number=bool(album), playlist=playlist)
            if movable:
                self.draggable(r, lb, playlist, i)
            lb.append(r)
        mods = Gtk.GestureClick(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        mods.connect("pressed", lambda g, *_a: setattr(lb, "mods", g.get_current_event_state()))
        lb.add_controller(mods)

        def activated(_l, r) -> None:
            if getattr(lb, "mods", 0) & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
                return  # Ctrl or Shift: picking, not playing
            lb.unselect_all()
            r.play()

        lb.connect("row-activated", activated)
        lb.connect("selected-rows-changed", lambda l: self.picked(tracks, [r.get_index() for r in l.get_selected_rows()], playlist,
                                                                  l.unselect_all))
        col.append(lb)
        return scroller(col, 1200)

    # picking several songs ------------------------------------------------------------------------------------------------

    def editable(self, uid: str) -> bool:
        """Curo's own playlists shown beside another folder are only looked at; the rest can be changed."""
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        return bool(p) and not p.get("curodav") and not p.get("rules")

    def picked(self, tracks: list[dict[str, Any]], idx: list[int], playlist: str | None, clear: Callable[[], None]) -> None:
        """Two or more songs picked: a bar to like them, queue them, add them to a playlist, move or remove them."""
        self.pick = (tracks, sorted(i for i in idx if 0 <= i < len(tracks)), playlist, clear)
        n = len(self.pick[1])
        self.pick_bar.set_reveal_child(n >= 2)
        if n < 2:
            return
        self.pick_count.set_label(f"{n} songs")
        editable = bool(playlist) and self.editable(playlist)
        for w in self.pick_playlist_only:
            w.set_visible(editable)

    def pick_songs(self) -> list[dict[str, Any]]:
        tracks, idx, _p, _c = getattr(self, "pick", ([], [], None, None))
        return [tracks[i] for i in idx if not tracks[i].get("missing")]

    def unpick(self) -> bool:
        pick = getattr(self, "pick", None)
        if pick and len(pick[1]) >= 1 and self.pick_bar.get_reveal_child():
            pick[3]()
            self.pick_bar.set_reveal_child(False)
            return True
        return False

    def picked_bar(self) -> Gtk.Widget:
        """The bar over the player while songs are picked."""
        bar = Gtk.Box(spacing=4, css_classes=["pick-bar", "toolbar"], halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=104)
        close = Gtk.Button(icon_name="window-close-symbolic", tooltip_text="Done (Esc)", css_classes=["flat", "circular"])
        close.connect("clicked", lambda _b: self.unpick())
        bar.append(close)
        self.pick_count = Gtk.Label(css_classes=["heading"], margin_end=8)
        bar.append(self.pick_count)

        def button(icon: str, tip: str, fn: Callable[[], None]) -> Gtk.Button:
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, css_classes=["flat"])
            b.connect("clicked", lambda _b: fn())
            bar.append(b)
            return b

        button("emote-love-symbolic", "Like", lambda: self.like_many(self.pick_songs(), True))
        button("media-playlist-consecutive-symbolic", "Play Next", lambda: (self.player.play_next(self.pick_songs()),
                                                                           self.toast(f"{len(self.pick_songs())} songs play next")))
        button("view-list-bullet-symbolic", "Add to Queue", lambda: (self.player.enqueue(self.pick_songs()),
                                                                    self.toast(f"{len(self.pick_songs())} songs added to the queue")))
        add = Gtk.MenuButton(icon_name="list-add-symbolic", tooltip_text="Add to Playlist", css_classes=["flat"])
        add.set_create_popup_func(lambda b: self.fill_add_menu(b))
        bar.append(add)
        self.pick_playlist_only = [
            button("go-up-symbolic", "Move Up", lambda: self.move_picked(-1)),
            button("go-down-symbolic", "Move Down", lambda: self.move_picked(1)),
            button("list-remove-symbolic", "Remove From This Playlist", lambda: self.remove_picked()),
        ]
        rev = Gtk.Revealer(child=bar, transition_type=Gtk.RevealerTransitionType.SLIDE_UP, reveal_child=False,
                           halign=Gtk.Align.CENTER, valign=Gtk.Align.END)
        return rev

    def fill_add_menu(self, b: Gtk.MenuButton) -> None:
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()
        playlist = getattr(self, "pick", (None, None, None))[2]
        for p in sync.playlists():
            if p["uid"] == playlist or p.get("curodav") or p.get("rules"):
                continue
            a = Gio.SimpleAction(name="add-" + p["uid"])
            a.connect("activate", lambda *_x, p=p: self.add_to_playlist(p, self.pick_songs()))
            group.add_action(a)
            menu.append(p.get("name") or "Playlist", "pick.add-" + p["uid"])
        a = Gio.SimpleAction(name="new")
        a.connect("activate", lambda *_x: self.new_playlist(self.pick_songs()))
        group.add_action(a)
        menu.append("New Playlist…", "pick.new")
        b.set_menu_model(menu)
        b.insert_action_group("pick", group)

    def like_many(self, tracks: list[dict[str, Any]], on: bool) -> None:
        for t in tracks:
            t["favourite"] = int(on)
            self.lib.set_favourite(t["key"], on)
            sync.like(t, on)
        self.app.kick_sync()
        for w in self.app.get_windows():
            if isinstance(w, SoundWindow):
                w.drop_pages(*[k for k in ("liked", "home") if k != self.place])
        self.toast(f"Liked {len(tracks)} songs")
        self.unpick()

    def move_picked(self, step: int) -> None:
        _t, idx, uid, _c = self.pick
        if not idx or not uid:
            return
        self.move_in_playlist(uid, idx, idx[0] - 1 if step < 0 else idx[-1] + 2, keep_picked=True)

    def remove_picked(self) -> None:
        _t, idx, uid, _c = self.pick
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        if not p:
            return
        rels = list(p.get("tracks") or [])
        sync.change_playlist(uid, tracks=[r for j, r in enumerate(rels) if j not in set(idx)])
        self.app.kick_sync()
        self.pick_bar.set_reveal_child(False)
        self.playlist_changed(uid)
        self.toast(f"Removed {len(idx)} songs from {p.get('name') or 'the playlist'}")

    def move_in_playlist(self, uid: str, idx: list[int], target: int, keep_picked: bool = False) -> None:
        """Moves the songs at `idx` (in the playlist's order) to stand before `target`; saved through the service."""
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        if not p:
            return
        rels = list(p.get("tracks") or [])
        chosen = set(i for i in idx if 0 <= i < len(rels))
        target = max(0, min(len(rels), target))
        moving = [rels[i] for i in sorted(chosen)]
        rest = [r for j, r in enumerate(rels) if j not in chosen]
        at = sum(1 for j in range(target) if j not in chosen)
        new = rest[:at] + moving + rest[at:]
        if new == rels:
            return
        sync.change_playlist(uid, tracks=new)
        self.app.kick_sync()
        self.playlist_changed(uid, picked=list(range(at, at + len(moving))) if keep_picked else None)

    def playlist_changed(self, uid: str, picked: list[int] | None = None) -> None:
        for w in self.app.get_windows():
            if isinstance(w, SoundWindow):
                w.drop_pages("playlist:" + uid, "home")
        if self.place == "playlist:" + uid:
            adj = self.scroll_of()
            at = adj.get_value() if adj else 0
            self.nav.replace([self.kept_page(self.place)])
            if adj is not None:
                GLib.idle_add(lambda: (self.scroll_of() and self.scroll_of().set_value(at), False)[1])  # stays where it was
            if picked:
                GLib.idle_add(lambda: (self.repick(picked), False)[1])

    def scroll_of(self) -> Gtk.Adjustment | None:
        page = self.nav.get_visible_page()
        w = page.get_child() if page else None
        while w is not None and not isinstance(w, Gtk.ScrolledWindow):
            w = w.get_first_child()
        return w.get_vadjustment() if w else None

    def repick(self, idx: list[int]) -> None:
        page = self.nav.get_visible_page()
        stack = [page.get_child()] if page else []
        while stack:
            w = stack.pop()
            if isinstance(w, Gtk.ListBox):
                for i in idx:
                    r = w.get_row_at_index(i)
                    if r is not None:
                        w.select_row(r)
                return
            c = w.get_first_child()
            while c is not None:
                stack.append(c)
                c = c.get_next_sibling()

    def draggable(self, r: Gtk.ListBoxRow, lb: Gtk.ListBox, uid: str, i: int) -> None:
        """Held and dragged, a playlist's song moves (with the others picked, when it is one of them)."""
        handle = Gtk.Image(icon_name="list-drag-handle-symbolic", css_classes=["hover-only", "grey"])
        r.get_child().prepend(handle)
        src = Gtk.DragSource(actions=Gdk.DragAction.MOVE)

        def prepare(_s, _x, _y):
            idx = [x.get_index() for x in lb.get_selected_rows()] if r.is_selected() else []
            return Gdk.ContentProvider.new_for_value(",".join(map(str, idx or [i])))

        src.connect("prepare", prepare)
        src.connect("drag-begin", lambda s, _d: s.set_icon(Gtk.WidgetPaintable(widget=r), 20, 20))
        r.add_controller(src)
        drop = Gtk.DropTarget.new(str, Gdk.DragAction.MOVE)

        def dropped(_t, value: str, _x, y) -> bool:
            idx = [int(x) for x in value.split(",") if x.isdigit()]
            below = y > r.get_height() / 2
            self.move_in_playlist(uid, idx, i + 1 if below else i)
            return True

        drop.connect("drop", dropped)
        drop.connect("enter", lambda *_a: (r.add_css_class("drop-here"), Gdk.DragAction.MOVE)[1])
        drop.connect("leave", lambda *_a: r.remove_css_class("drop-here"))
        r.add_controller(drop)

    def song_cell(self) -> Gtk.Widget:
        """A reusable song row for long lists: cover, title and artist, length, heart, ⋯ (made when opened)."""
        row = Gtk.Box(spacing=12)
        row.cover = Cover(None, 32)
        row.append(row.cover)
        text = vbox(2, hexpand=True, valign=Gtk.Align.CENTER)
        row.title = Gtk.Label(xalign=0, ellipsize=3)
        row.sub = Gtk.Label(xalign=0, ellipsize=3, css_classes=["dim-label", "caption"])
        text.append(row.title)
        text.append(row.sub)
        row.append(text)
        row.time = Gtk.Label(css_classes=["grey"])
        row.append(row.time)
        row.heart = Gtk.Button(icon_name="emote-love-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat", "circular"])
        row.heart.connect("clicked", lambda b: self.like(row.track, not bool(row.track.get("favourite")), b))
        row.append(row.heart)
        row.more = Gtk.MenuButton(icon_name="view-more-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat", "circular", "hover-only"],
                                  tooltip_text="More")
        row.more.set_create_popup_func(lambda b: self.fill_menu(b, row.track, row.playlist, row.index))
        row.append(row.more)
        click = Gtk.GestureClick(button=1)

        def released(g, n, _x, _y) -> None:
            if n != 1 or g.get_current_event_state() & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
                return  # Ctrl or Shift: picking
            self.play(row.tracks, row.index)
            GLib.idle_add(lambda: (self.unpick(), getattr(self, "pick", None) and self.pick[3](), False)[2])

        click.connect("released", released)
        row.add_controller(click)
        self.context(row, lambda: None if row.track.get("missing") else self.song_context(row.track, row.playlist, row.index))
        return row

    def bind_song(self, row: Gtk.Widget, tracks: list[dict[str, Any]], i: int, playlist: str | None) -> None:
        t = tracks[i]
        row.track, row.index, row.playlist, row.tracks = t, i, playlist, tracks
        row.cover.set_track(t)
        row.title.set_label(t.get("title") or "")
        sub = " · ".join(x for x in (t.get("artist"), t.get("album")) if x)
        row.sub.set_label(sub)
        row.sub.set_visible(bool(sub))  # one line sits in the middle of the row, beside the cover
        row.time.set_label("" if t.get("missing") else clock(t.get("duration") or 0))
        row.set_opacity(0.45 if t.get("missing") else 1.0)  # in the playlist, not in this folder
        row.set_tooltip_text("Not in this music folder" if t.get("missing") else None)
        on = bool(t.get("favourite"))
        row.heart.set_css_classes(["flat", "circular", "hover-only"] + (["liked"] if on else []))
        row.heart.set_tooltip_text("Unlike" if on else "Like")

    def song_row(self, t: dict[str, Any], tracks: list[dict[str, Any]], i: int, number: bool = False,
                 playlist: str | None = None) -> Gtk.ListBoxRow:
        """A calm song row: the cover small at the left (the track number on an album), title and artist, the time in
        grey; ♥ and ⋯ show on hover (a liked song keeps its ♥)."""
        r = Gtk.ListBoxRow()
        r.play = lambda: self.play(tracks, i)
        b = Gtk.Box(spacing=12)
        if number:
            b.append(Gtk.Label(label=str(t.get("track") or ""), width_chars=3, xalign=1, css_classes=["grey"]))
        else:
            b.append(Cover(t, 32))
        words = vbox(1, hexpand=True, valign=Gtk.Align.CENTER)
        words.append(Gtk.Label(label=t.get("title") or "", xalign=0, ellipsize=3))
        sub = t.get("artist") or ""
        if not number and t.get("album"):
            sub += " · " + t["album"]
        if sub:
            words.append(Gtk.Label(label=sub, xalign=0, ellipsize=3, css_classes=["dim-label", "caption"]))
        b.append(words)
        b.append(Gtk.Label(label="" if t.get("missing") else clock(t.get("duration") or 0), css_classes=["grey"]))
        b.append(self.heart(t))
        more = self.row_menu(t, playlist, i)
        more.add_css_class("hover-only")
        b.append(more)
        if t.get("missing"):
            r.set_opacity(0.45)
            r.set_tooltip_text("Not in this music folder")
        else:
            self.context(r, lambda: self.song_context(t, playlist, i))
        r.set_child(b)
        return r

    def can_edit(self, t: dict[str, Any]) -> bool:
        """Only a song of the synced Music folder that Curo has: the edit is written by the server (SD-8)."""
        return not sync.local_mode() and bool(sync.rel(t)) and sync.server_id(sync.rel(t)) is not None

    def edit_details(self, t: dict[str, Any]) -> None:
        from .sound_details import SongDetails

        def saved(sent: bool) -> None:
            self.app.kick_sync()
            self.toast(("Saved: " + (t.get("title") or "")) if sent else "This song can't be changed here")

        SongDetails(t, saved).present(self)

    def heart(self, t: dict[str, Any]) -> Gtk.Button:
        on = bool(t.get("favourite"))
        b = Gtk.Button(icon_name="emote-love-symbolic", valign=Gtk.Align.CENTER,
                       tooltip_text="Unlike" if on else "Like", css_classes=["flat", "circular", "hover-only"] + (["liked"] if on else []))
        b.connect("clicked", lambda _b: self.like(t, not bool(t.get("favourite")), b))
        return b

    def like(self, t: dict[str, Any], on: bool, button: Gtk.Button | None = None) -> None:
        t["favourite"] = int(on)
        self.lib.set_favourite(t["key"], on)
        sync.like(t, on)
        self.app.kick_sync()
        visible = self.place
        for w in self.app.get_windows():
            if isinstance(w, SoundWindow):
                w.drop_pages(*[k for k in ("liked", "home") if k != visible])
        if button is not None:
            button.set_css_classes(["flat", "circular", "hover-only"] + (["liked"] if on else []))
            button.set_tooltip_text("Unlike" if on else "Like")
        cur = self.player.current
        if cur and cur.get("key") == t.get("key"):
            cur["favourite"] = int(on)
            self.show_now()
        self.toast(("Liked: " if on else "Unliked: ") + (t.get("title") or ""))

    def row_menu(self, t: dict[str, Any], playlist: str | None, index: int) -> Gtk.MenuButton:
        """⋯ on a song, its menu made when it opens."""
        b = Gtk.MenuButton(icon_name="view-more-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat", "circular"],
                           tooltip_text="More")
        b.set_create_popup_func(lambda b: self.fill_menu(b, t, playlist, index))
        return b

    def fill_menu(self, b: Gtk.MenuButton, t: dict[str, Any], playlist: str | None, index: int) -> None:
        """⋯ on a song: queue, playlists, its album and artist."""
        menu, group = self.song_menu(t, playlist, index)
        b.set_menu_model(menu)
        b.insert_action_group("song", group)

    def song_menu(self, t: dict[str, Any], playlist: str | None, index: int) -> tuple[Gio.Menu, Gio.SimpleActionGroup]:
        group = Gio.SimpleActionGroup()
        menu = Gio.Menu()

        def act(name: str, fn: Callable[[], None]) -> None:
            a = Gio.SimpleAction(name=name)
            a.connect("activate", lambda *_: fn())
            group.add_action(a)

        act("next", lambda: (self.player.play_next([t]), self.toast("Plays next: " + (t.get("title") or ""))))
        act("queue", lambda: (self.player.enqueue([t]), self.toast("Added to the queue: " + (t.get("title") or ""))))
        act("album", lambda: self.open_album({"artist": who(t), "album": t.get("album") or ""}))
        act("artist", lambda: self.open_artist(who(t)))
        act("newlist", lambda: self.new_playlist([t]))
        act("like", lambda: self.like(t, not bool(t.get("favourite"))))
        act("details", lambda: self.edit_details(t))
        top = Gio.Menu()
        top.append("Unlike" if t.get("favourite") else "Like", "song.like")
        if self.can_edit(t):
            top.append("Edit Details…", "song.details")
        menu.append_section(None, top)
        q = Gio.Menu()
        q.append("Play Next", "song.next")
        q.append("Add to Queue", "song.queue")
        menu.append_section(None, q)
        lists = Gio.Menu()
        for p in sync.playlists():
            if p["uid"] == playlist:
                continue
            name = "add-" + p["uid"]
            act(name, lambda p=p: self.add_to_playlist(p, [t]))
            lists.append(p.get("name") or "Playlist", "song." + name)
        lists.append("New Playlist…", "song.newlist")
        menu.append_submenu("Add to Playlist", lists)
        go = Gio.Menu()
        if t.get("album"):
            go.append("Go to Album", "song.album")
        if who(t):
            go.append("Go to Artist", "song.artist")
        menu.append_section(None, go)
        if playlist and self.editable(playlist):
            act("up", lambda: self.move_in_playlist(playlist, [index], index - 1))
            act("down", lambda: self.move_in_playlist(playlist, [index], index + 2))
            act("drop", lambda: self.drop_from_playlist(playlist, index))
            d = Gio.Menu()
            d.append("Move Up", "song.up")
            d.append("Move Down", "song.down")
            d.append("Remove From This Playlist", "song.drop")
            menu.append_section(None, d)
        return menu, group

    def context(self, widget: Gtk.Widget, make: Callable[[], tuple | None]) -> None:
        """A right click opens the same menu as ⋯, where the pointer is."""
        g = Gtk.GestureClick(button=3)

        def pressed(gest, _n, x, y) -> None:
            built = make()
            if not built:
                return
            menu, group, prefix = built
            gest.set_state(Gtk.EventSequenceState.CLAIMED)
            widget.insert_action_group(prefix, group)
            pop = Gtk.PopoverMenu.new_from_model(menu)
            pop.set_parent(widget)
            pop.set_has_arrow(False)
            r = Gdk.Rectangle()
            r.x, r.y, r.width, r.height = int(x), int(y), 1, 1
            pop.set_pointing_to(r)
            pop.connect("closed", lambda p: GLib.idle_add(lambda: (p.unparent(), False)[1]))
            pop.popup()

        g.connect("pressed", pressed)
        widget.add_controller(g)

    def song_context(self, t: dict[str, Any], playlist: str | None, index: int) -> tuple:
        return (*self.song_menu(t, playlist, index), "song")

    def many_menu(self, songs: Callable[[], list[dict[str, Any]]], artist: str | None = None,
                  playlist: str | None = None) -> tuple:
        """Right click on an album, artist, genre or playlist: play it, queue it, add it to a playlist."""
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()

        def act(name: str, fn: Callable[[], None]) -> None:
            a = Gio.SimpleAction(name=name)
            a.connect("activate", lambda *_x: fn())
            group.add_action(a)

        def here() -> list[dict[str, Any]]:
            return [t for t in songs() if not t.get("missing")]

        act("play", lambda: self.play(here(), 0))
        act("shuffle", lambda: (lambda x: self.play(__import__("random").sample(x, len(x)), 0) if x else None)(here()))
        act("next", lambda: (lambda x: (self.player.play_next(x), self.toast(f"{len(x)} songs play next")))(here()))
        act("queue", lambda: (lambda x: (self.player.enqueue(x), self.toast(f"{len(x)} songs added to the queue")))(here()))
        act("newlist", lambda: self.new_playlist(here()))
        first = Gio.Menu()
        first.append("Play", "many.play")
        first.append("Shuffle", "many.shuffle")
        menu.append_section(None, first)
        q = Gio.Menu()
        q.append("Play Next", "many.next")
        q.append("Add to Queue", "many.queue")
        menu.append_section(None, q)
        lists = Gio.Menu()
        for p in sync.playlists():
            if p["uid"] == playlist or p.get("curodav") or p.get("rules"):
                continue
            act("add-" + p["uid"], lambda p=p: self.add_to_playlist(p, here()))
            lists.append(p.get("name") or "Playlist", "many.add-" + p["uid"])
        lists.append("New Playlist…", "many.newlist")
        menu.append_submenu("Add to Playlist", lists)
        last = Gio.Menu()
        if artist:
            act("artist", lambda: self.open_artist(artist))
            last.append("Go to Artist", "many.artist")
        if playlist and self.editable(playlist):
            act("rename", lambda: self.rename_playlist(playlist))
            last.append("Rename…", "many.rename")
        if last.get_n_items():
            menu.append_section(None, last)
        return menu, group, "many"

    def album_songs(self, a: dict[str, Any]) -> list[dict[str, Any]]:
        return self.lib.where("COALESCE(NULLIF(albumartist, ''), artist) = ? AND album = ?", (a["artist"], a["album"]))

    def artist_songs(self, name: str) -> list[dict[str, Any]]:
        return self.lib.where("COALESCE(NULLIF(albumartist, ''), artist) = ? OR artist = ?", (name, name))

    def genre_songs(self, name: str) -> list[dict[str, Any]]:
        return [t for t in self.lib.where("genre != ''")
                if name.casefold() in {x.strip().casefold() for x in t["genre"].replace(",", ";").split(";")}]

    def playlist_songs(self, uid: str) -> list[dict[str, Any]]:
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        return self.lib.by_rel(p.get("tracks") or []) if p else []

    def album_flow(self, albums: list[dict[str, Any]]) -> Gtk.FlowBox:
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False, max_children_per_line=12, min_children_per_line=1,
                           row_spacing=8, column_spacing=8, valign=Gtk.Align.START, halign=Gtk.Align.START)
        for a in albums:
            first = [a] if a.get("path") else self.lib.where("COALESCE(NULLIF(albumartist, ''), artist) = ? AND album = ?",
                                                              (a["artist"], a["album"]))[:1]
            card = vbox(6, css_classes=["album-card"], width_request=188, halign=Gtk.Align.START)
            card.append(Cover(first[0] if first else None, 176))
            card.append(Gtk.Label(label=a["album"], xalign=0, ellipsize=3, max_width_chars=18, css_classes=["heading"]))
            card.append(Gtk.Label(label=a["artist"], xalign=0, ellipsize=3, max_width_chars=18, css_classes=["dim-label", "caption"]))
            click = Gtk.GestureClick()
            click.connect("released", lambda *_a, a=a: self.open_album(a))
            card.add_controller(click)
            self.context(card, lambda a=a: self.many_menu(lambda: self.album_songs(a), artist=a["artist"]))
            card.set_cursor(Gdk.Cursor.new_from_name("pointer"))
            flow.append(card)
            flow.get_last_child().set_halign(Gtk.Align.START)
        return flow

    def tiles(self, items: list[Any], card_of: Callable[[Any], dict[str, Any]], name_of: Callable[[Any], str],
              sub_of: Callable[[Any], str], opener: Callable[[Any], None], round_: bool = False, empty: tuple = (),
              menu_of: Callable[[Any], tuple] | None = None) -> Gtk.Widget:
        """A grid of covers with a name and a line under each, as the web Sound's Albums, Artists and Genres. Made as it
        scrolls, covers from the cache."""
        if not items:
            col = vbox(0, margin_top=18)
            col.append(Adw.StatusPage(icon_name=empty[0], title=empty[1], vexpand=True))
            return col

        def setup() -> Gtk.Widget:
            card = vbox(6, width_request=176, halign=Gtk.Align.CENTER)
            card.cover = Cover(None, 176)
            if round_:
                card.cover.add_css_class("round")
                card.cover.remove_css_class("card")  # its square background would show round the circle
            card.name = Gtk.Label(xalign=0.5 if round_ else 0, ellipsize=3, max_width_chars=16, css_classes=["heading"])
            card.sub = Gtk.Label(xalign=0.5 if round_ else 0, ellipsize=3, max_width_chars=16, css_classes=["dim-label", "caption"])
            for w in (card.cover, card.name, card.sub):
                card.append(w)
            if menu_of:
                self.context(card, lambda: menu_of(card.item))
            return card

        def bind(card: Gtk.Widget, i: int) -> None:
            it = items[i]
            card.item = it
            card.cover.set_track(card_of(it))
            card.name.set_label(name_of(it))
            sub = sub_of(it)
            card.sub.set_label(sub)
            card.sub.set_visible(bool(sub))

        page = vbox(0, margin_top=10)
        page.append(recycled(len(items), setup, bind, lambda i: opener(items[i]), grid=True))
        return page

    def album_grid(self, albums: list[dict[str, Any]]) -> Gtk.Widget:
        return self.tiles(albums, lambda a: {"artist": a["artist"], "album": a["album"], "path": a.get("path")},
                          lambda a: a["album"], lambda a: a["artist"], self.open_album, empty=("media-optical-symbolic", "No Albums"),
                          menu_of=lambda a: self.many_menu(lambda: self.album_songs(a), artist=a["artist"]))

    def artist_grid(self, artists: list[dict[str, Any]]) -> Gtk.Widget:
        many = lambda n, w: f"{n} {w}" + ("" if n == 1 else "s")  # noqa: E731
        return self.tiles(artists, lambda a: art.artist_card(a["artist"], a.get("path"), album_firsts(a), a.get("server_id")), lambda a: a["artist"],
                          lambda a: many(a["albums"], "album") if a.get("albums") else many(a["tracks"], "song"),
                          lambda a: self.open_artist(a["artist"]), round_=True, empty=("system-users-symbolic", "No Artists"),
                          menu_of=lambda a: self.many_menu(lambda: self.artist_songs(a["artist"])))

    def genre_grid(self, genres: list[dict[str, Any]]) -> Gtk.Widget:
        return self.tiles(genres, lambda g: g.get("first") or {}, lambda g: g["genre"],
                          lambda g: f"{g['tracks']} song" + ("" if g["tracks"] == 1 else "s"),
                          lambda g: self.open_genre(g["genre"]), empty=("view-grid-symbolic", "No Genres"),
                          menu_of=lambda g: self.many_menu(lambda: self.genre_songs(g["genre"])))

    def name_list(self, rows: list[dict[str, Any]], key: str, opener: Callable[[str], None]) -> Gtk.Widget:
        def bits(item: dict[str, Any]) -> str:
            out = [f"{item['tracks']} song" + ("s" if item["tracks"] != 1 else "")]
            if item.get("albums"):
                out.insert(0, f"{item['albums']} album" + ("s" if item["albums"] != 1 else ""))
            return " · ".join(out)

        if len(rows) > LONG:
            def setup() -> Gtk.Widget:
                row = Gtk.Box(spacing=12, margin_top=4, margin_bottom=4)
                text = vbox(2, hexpand=True)
                row.name = Gtk.Label(xalign=0, ellipsize=3)
                row.sub = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
                text.append(row.name)
                text.append(row.sub)
                row.append(text)
                row.append(Gtk.Image(icon_name="go-next-symbolic", css_classes=["dim-label"]))
                return row

            def bind(row: Gtk.Widget, i: int) -> None:
                row.name.set_label(rows[i][key])
                row.sub.set_label(bits(rows[i]))

            page = vbox(0, margin_top=12)
            page.append(recycled(len(rows), setup, bind, lambda i: opener(rows[i][key])))
            return page
        col = vbox(18, margin_top=18, margin_bottom=32, margin_start=18, margin_end=18)
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["calm-list"])
        for item in rows:
            r = Adw.ActionRow(title=esc(item[key]), subtitle=bits(item), activatable=True)
            r.add_suffix(Gtk.Image(icon_name="go-next-symbolic", css_classes=["dim-label"]))
            r.connect("activated", lambda _r, n=item[key]: opener(n))
            lb.append(r)
        col.append(lb)
        return scroller(col, 1000)

    def open_album(self, a: dict[str, Any]) -> None:
        tracks = self.lib.where("COALESCE(NULLIF(albumartist, ''), artist) = ? AND album = ?", (a["artist"], a["album"]))
        self.nav.push(self.page(a["album"], self.song_list(tracks, album=a), search=False))

    def head(self, pic: Gtk.Widget, kind: str, title: str, line: str, tracks: list[dict[str, Any]], description: str = "",
             playlist: str | None = None, artist_link: str | None = None) -> Gtk.Widget:
        """The top of an album, playlist, mix, genre or artist, as the web's: the picture, what it is, the name big, a line
        of facts, then Play, Shuffle and ⋯."""
        top = Gtk.Box(spacing=24, margin_bottom=6)
        top.append(pic)
        info = vbox(4, valign=Gtk.Align.END, hexpand=True)
        if kind:
            info.append(Gtk.Label(label=kind, xalign=0, css_classes=["dim-label", "caption-heading"]))
        info.append(Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["big-title"]))
        if description:
            info.append(Gtk.Label(label=description, xalign=0, wrap=True, css_classes=["dim-label"]))
        facts = Gtk.Box(spacing=6)
        if artist_link:
            link = Gtk.Button(label=artist_link, css_classes=["flat", "link-like"])
            link.connect("clicked", lambda _b: self.open_artist(artist_link))
            facts.append(link)
            line = line.split(" · ", 1)[1] if " · " in line else ""
        facts.append(Gtk.Label(label=line, xalign=0, css_classes=["dim-label"]))
        info.append(facts)
        buttons = Gtk.Box(spacing=12, margin_top=12)
        play = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text="Play", css_classes=["big-play", "suggested-action", "circular"],
                          sensitive=bool(tracks))
        play.connect("clicked", lambda _b: self.play(tracks, 0))
        buttons.append(play)
        shuffle = Gtk.Button(icon_name="media-playlist-shuffle-symbolic", tooltip_text="Shuffle", css_classes=["flat", "circular"],
                             sensitive=bool(tracks))
        shuffle.connect("clicked", lambda _b: self.play(__import__("random").sample(tracks, len(tracks)), 0))
        buttons.append(shuffle)
        more = Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text="More", css_classes=["flat", "circular"])
        more.set_create_popup_func(lambda b: self.fill_head_menu(b, tracks, playlist))
        buttons.append(more)
        info.append(buttons)
        top.append(info)
        return top

    def fill_head_menu(self, b: Gtk.MenuButton, tracks: list[dict[str, Any]], playlist: str | None) -> None:
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()

        def act(name: str, label: str, fn: Callable[[], None]) -> None:
            a = Gio.SimpleAction(name=name)
            a.connect("activate", lambda *_x: fn())
            group.add_action(a)
            menu.append(label, "head." + name)

        act("next", "Play Next", lambda: (self.player.play_next(tracks), self.toast(f"{len(tracks)} songs play next")))
        act("queue", "Add to Queue", lambda: (self.player.enqueue(tracks), self.toast(f"{len(tracks)} songs added to the queue")))
        act("copy", "Save as a New Playlist…", lambda: self.new_playlist(tracks))
        if playlist and self.editable(playlist):
            act("rename", "Rename…", lambda: self.rename_playlist(playlist))
        b.set_menu_model(menu)
        b.insert_action_group("head", group)

    def rename_playlist(self, uid: str) -> None:
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        if not p:
            return
        d = Adw.AlertDialog(heading="Rename Playlist", close_response="cancel", default_response="save")
        entry = Adw.EntryRow(title="Name", text=p.get("name") or "")
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        lb.append(entry)
        d.set_extra_child(lb)
        d.add_response("cancel", "Cancel")
        d.add_response("save", "Rename")
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)

        def answered(_d, r: str) -> None:
            name = entry.get_text().strip()
            if r == "save" and name:
                sync.change_playlist(uid, name=name)
                self.app.kick_sync()
                self.fill_places()
                self.playlist_changed(uid)

        d.connect("response", answered)
        d.present(self)

    def open_artist(self, name: str) -> None:
        """An artist, as the web's: the round picture and name, Play and Shuffle, Popular (most played, from Curo), then
        their albums, singles and EPs, and the albums of others they appear on."""
        col = vbox(28, margin_top=18, margin_bottom=32, margin_start=18, margin_end=18)
        tracks = self.lib.where("COALESCE(NULLIF(albumartist, ''), artist) = ? OR artist = ?", (name, name))
        mine = [t for t in tracks if who(t) == name]
        found = self.lib.artists()
        row = next((a for a in found if a["artist"] == name), {"artist": name, "path": (mine or tracks or [{}])[0].get("path")})
        pic = Cover(None, 200)
        pic.add_css_class("round")
        pic.remove_css_class("card")
        pic.set_track(art.artist_card(name, row.get("path"), album_firsts(row), row.get("server_id")))
        groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for t in tracks:
            if t.get("album"):
                groups.setdefault((who(t), t["album"]), []).append(t)
        own = [(k, v) for k, v in groups.items() if k[0] == name]
        albums = [{"artist": k[0], "album": k[1], "path": v[0].get("path")} for k, v in own if len(v) > 3]
        singles = [{"artist": k[0], "album": k[1], "path": v[0].get("path")} for k, v in own if len(v) <= 3]
        others = [{"artist": k[0], "album": k[1], "path": v[0].get("path")} for k, v in groups.items() if k[0] != name]
        bits = []
        if albums or singles:
            n = len(albums) + len(singles)
            bits.append(f"{n} release" + ("s" if n != 1 else ""))
        bits.append(f"{len(tracks)} song" + ("s" if len(tracks) != 1 else ""))
        plays = sum(int(t.get("plays") or 0) for t in tracks)
        if plays:
            bits.append(f"{plays} plays")
        col.append(self.head(pic, "Artist", name, " · ".join(bits), tracks))
        popular = sorted((t for t in tracks if t.get("plays")), key=lambda t: -int(t.get("plays") or 0))[:5] or tracks[:5]
        if popular:
            lb = section(col, "Popular" if popular[0].get("plays") else "Songs",
                         Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["calm-list"]))
            lb.connect("row-activated", lambda _l, r: r.play())
            for i, t in enumerate(popular):
                lb.append(self.song_row(t, popular, i))
            if len(tracks) > len(popular):
                every = Gtk.Button(label=f"All {len(tracks)} Songs", css_classes=["flat"], halign=Gtk.Align.START)
                every.connect("clicked", lambda _b: self.nav.push(self.page(name, self.song_list(tracks, heading=name, kind="Artist",
                                                                                                    icon="avatar-default-symbolic"), search=False)))
                col.append(every)
        for title, items in (("Albums", albums), ("Singles and EPs", singles), ("Appears On", others)):
            if items:
                section(col, title, self.album_flow(items))
        self.nav.push(self.page(name, scroller(col, 1200), search=False))

    def open_mix(self, m: dict[str, Any]) -> None:
        songs = self.lib.by_rel(m["tracks"])
        top = m.get("key", "").startswith("top")
        self.nav.push(self.page(m["name"], self.song_list(songs, heading=m["name"], kind="Mix", made=top,
                                                         icon="trophy-symbolic" if top else MIX_ICONS.get(m.get("key", ""), "starred-symbolic")),
                                search=False))

    def open_genre(self, name: str) -> None:
        tracks = [t for t in self.lib.where("genre != ''")
                  if name.casefold() in {x.strip().casefold() for x in t["genre"].replace(",", ";").split(";")}]
        self.nav.push(self.page(name, self.song_list(tracks, heading=name, kind="Genre", icon="view-grid-symbolic"), search=False))

    # playlists -------------------------------------------------------------------------------------------------------

    def new_playlist(self, tracks: list[dict[str, Any]] | None = None) -> None:
        d = Adw.AlertDialog(heading="New Playlist", close_response="cancel", default_response="make")
        entry = Adw.EntryRow(title="Name")
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        lb.append(entry)
        d.set_extra_child(lb)
        d.add_response("cancel", "Cancel")
        d.add_response("make", "Create")
        d.set_response_appearance("make", Adw.ResponseAppearance.SUGGESTED)
        d.set_response_enabled("make", False)
        entry.connect("changed", lambda e: d.set_response_enabled("make", bool(e.get_text().strip())))
        entry.connect("entry-activated", lambda e: e.get_text().strip() and (d.response("make"), d.close()))

        def answered(_d, response: str) -> None:
            if response != "make":
                return
            name = entry.get_text().strip()
            uid = sync.new_playlist(name, [p for p in (sync.rel(t) for t in tracks or []) if p])
            self.app.kick_sync()
            self.fill_places()
            self.toast("Playlist made: " + name)
            if not tracks:
                self.go("playlist:" + uid)

        d.connect("response", answered)
        d.present(self)

    def add_to_playlist(self, p: dict[str, Any], tracks: list[dict[str, Any]]) -> None:
        rels = [r for r in (sync.rel(t) for t in tracks) if r]
        sync.change_playlist(p["uid"], tracks=(p.get("tracks") or []) + rels)
        self.app.kick_sync()
        self.playlist_changed(p["uid"])
        self.toast(f"Added to {p.get('name') or 'the playlist'}")

    def drop_from_playlist(self, uid: str, index: int) -> None:
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        if not p:
            return
        tracks = list(p.get("tracks") or [])
        if not 0 <= index < len(tracks):
            return
        del tracks[index]  # by place: the same song twice in a playlist loses only this one
        sync.change_playlist(uid, tracks=tracks)
        self.app.kick_sync()
        self.playlist_changed(uid)

    # playing -----------------------------------------------------------------------------------------------------------

    def play(self, tracks: list[dict[str, Any]], i: int) -> None:
        self.played_at = time.monotonic()
        if any(t.get("missing") for t in tracks):  # songs of a playlist not in this folder are skipped
            if tracks[i].get("missing"):
                return
            i = sum(1 for t in tracks[:i] if not t.get("missing"))
            tracks = [t for t in tracks if not t.get("missing")]
        try:
            self.player.play(tracks, i)
        except PlayerError as exc:
            self.toast(str(exc))

    def narrow_layout(self, head: Adw.HeaderBar) -> None:
        """Music narrows like the other apps: under 900 px the sidebar folds behind a button and the player bar loses its fixed
        widths; under 600 px the volume slider, lyrics and the song's words step aside, leaving the cover and the controls."""
        side = Gtk.Button(icon_name="sidebar-show-symbolic", tooltip_text="Show Sidebar", visible=False)
        side.connect("clicked", lambda _b: self.split.set_show_sidebar(not self.split.get_show_sidebar()))
        head.pack_start(side)
        mid = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 900sp"))
        mid.add_setter(self.split, "collapsed", True)
        mid.add_setter(side, "visible", True)
        mid.add_setter(self.entry, "width-request", 220)
        mid.add_setter(self.bar_left, "width-request", 0)
        mid.add_setter(self.bar_mid, "width-request", 300)
        mid.add_setter(self.bar_right, "width-request", 0)
        mid.add_setter(self.vol, "width-request", 80)
        mid.connect("apply", lambda *_a: self.split.set_show_sidebar(False))
        mid.connect("unapply", lambda *_a: GLib.idle_add(lambda: self.split.set_show_sidebar(self.get_current_breakpoint() is None)))
        self.add_breakpoint(mid)
        small = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 600sp"))
        for target, prop, value in ((self.split, "collapsed", True), (side, "visible", True), (self.entry, "width-request", 60),
                                    (self.entry, "placeholder-text", "Search"),
                                    (self.bar_left, "width-request", 0), (self.bar_mid, "width-request", 140),
                                    (self.bar_right, "width-request", 0), (self.vol, "visible", False),
                                    (self.lyrics_button, "visible", False), (self.now_title.get_parent(), "visible", False),
                                    (self.now_heart, "visible", False), (self.vol_button, "visible", False),
                                    (self.shuffle_button, "visible", False), (self.repeat_button, "visible", False),
                                    (self.filter_holder, "visible", False)):
            small.add_setter(target, prop, value)
        small.connect("apply", lambda *_a: self.split.set_show_sidebar(False))
        small.connect("unapply", lambda *_a: GLib.idle_add(lambda: self.split.set_show_sidebar(self.get_current_breakpoint() is None)))
        self.add_breakpoint(small)

    def player_bar(self) -> Gtk.Widget:
        bar = Gtk.CenterBox(css_classes=["player-bar"])
        left = self.bar_left = Gtk.Box(spacing=12, width_request=260)
        self.now_cover = Cover(None, 48)
        left.append(self.now_cover)
        words = vbox(2, valign=Gtk.Align.CENTER)
        self.now_title = Gtk.Label(xalign=0, ellipsize=3, max_width_chars=26, css_classes=["heading"])
        self.now_artist = Gtk.Label(xalign=0, ellipsize=3, max_width_chars=26, css_classes=["dim-label", "caption"])
        words.append(self.now_title)
        words.append(self.now_artist)
        left.append(words)
        bar.set_start_widget(left)

        mid = self.bar_mid = vbox(2, width_request=420)
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
        self.shuffle_button = Gtk.ToggleButton(icon_name="media-playlist-shuffle-symbolic", tooltip_text="Shuffle", css_classes=["flat", "circular"])
        self.shuffle_button.connect("toggled", lambda b: self.player.set_shuffle(b.get_active()))
        self.repeat_button = Gtk.Button(icon_name="media-playlist-repeat-symbolic", tooltip_text="Repeat: Off", css_classes=["flat", "circular", "dim-label"])
        self.repeat_button.connect("clicked", lambda _b: self.player.set_repeat({"off": "all", "all": "one", "one": "off"}[self.player.repeat]))
        prev = flat_button("media-skip-backward-symbolic", "Previous", self.player.previous)
        self.play_button = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text="Play", css_classes=["circular", "suggested-action"])
        self.play_button.connect("clicked", lambda _b: self.toggle())
        nxt = flat_button("media-skip-forward-symbolic", "Next", self.player.next)
        for w in (self.shuffle_button, prev, self.play_button, nxt, self.repeat_button):
            buttons.append(w)
        mid.append(buttons)
        line = Gtk.Box(spacing=8)
        self.pos_label = Gtk.Label(label="0:00", css_classes=["time"], width_chars=5)
        self.dur_label = Gtk.Label(label="0:00", css_classes=["time"], width_chars=5)
        self.scale = Gtk.Scale(hexpand=True, draw_value=False, adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=1))
        self.scale.connect("change-value", self.seek_to)
        line.append(self.pos_label)
        line.append(self.scale)
        line.append(self.dur_label)
        mid.append(line)
        bar.set_center_widget(mid)

        right = self.bar_right = Gtk.Box(spacing=2, halign=Gtk.Align.END, valign=Gtk.Align.CENTER, width_request=300)
        self.now_heart = Gtk.Button(icon_name="emote-love-symbolic", valign=Gtk.Align.CENTER, css_classes=["flat", "circular", "dim-label"],
                                    tooltip_text="Like")
        self.now_heart.connect("clicked", lambda _b: self.player.current and self.like(self.player.current, not self.player.current.get("favourite")))
        right.append(self.now_heart)
        self.lyrics_button = Gtk.ToggleButton(icon_name="format-justify-left-symbolic", tooltip_text="Lyrics", css_classes=["flat"])
        self.lyrics_button.connect("toggled", lambda b: self.show_lyrics(b.get_active()))
        right.append(self.lyrics_button)
        self.queue_button = Gtk.ToggleButton(icon_name="view-list-bullet-symbolic", tooltip_text="Queue", css_classes=["flat"])
        self.queue_button.connect("toggled", lambda b: (self.queue_panel.set_show_sidebar(b.get_active()),
                                                        b.get_active() and getattr(self, "queue_stale", True) and self.fill_queue()))
        right.append(self.queue_button)
        self.vol_button = Gtk.Button(icon_name=volume_icon(self.player.volume), tooltip_text="Mute", css_classes=["flat", "circular"])
        self.vol_button.connect("clicked", lambda _b: self.app.mute())
        right.append(self.vol_button)
        self.vol = Gtk.Scale(width_request=110, draw_value=False, valign=Gtk.Align.CENTER, css_classes=["volume"],
                             adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=0.05, value=self.player.volume))
        self.vol.connect("value-changed", lambda s: self.app.set_volume(s.get_value()))
        right.append(self.vol)
        right.append(Gtk.MenuButton(icon_name="view-more-symbolic", tooltip_text="More", menu_model=self.bar_menu(), css_classes=["flat"]))
        bar.set_end_widget(right)
        return bar

    def bar_menu(self) -> Gio.Menu:
        m = Gio.Menu()
        sleep = Gio.Menu()
        for label, target in (("In 15 Minutes", "15"), ("In 30 Minutes", "30"), ("In an Hour", "60"), ("At the End of This Song", "song"), ("Off", "off")):
            sleep.append(label, f"app.sleep::{target}")
        m.append_submenu("Sleep Timer", sleep)
        m.append("Open on the Web", "app.web")
        return m

    def toggle(self) -> None:
        if self.player.current is None and self.player.queue:
            self.player.toggle()  # the queue played to its end: from the start again
        elif self.player.current is None and self.listed:
            self.play(self.listed, 0)
        elif self.player.current is not None:
            self.player.toggle()

    def seek_to(self, _scale, _scroll, value: float) -> bool:
        if self.player.current is not None:
            if self.player.seek(max(0.0, value)):
                self.app.mpris.seeked(value)
            else:
                self.toast("This song can't be moved through")
        return False

    def on_player(self) -> None:
        self.show_now()
        self.fill_queue()
        if self.full is not None and getattr(self, "full_track", None) is not self.player.current:
            self.load_lyrics()
        self.full_track = self.player.current
        nxt = self.player.queue[self.player.index + 1] if 0 <= self.player.index + 1 < len(self.player.queue) else None
        if nxt is not None:  # the next song's lyrics and cover read ahead, so they show the moment it starts
            background(lambda: (art.lyrics(nxt), art.cover(nxt, 512), art.cover(nxt, 128)))

    def show_now(self) -> None:
        t = self.player.current
        self.now_title.set_label(t.get("title") or "" if t else "")
        self.now_artist.set_label(t.get("artist") or "" if t else "")
        self.now_artist.set_visible(bool(t and t.get("artist")))
        self.now_cover.set_track(t)
        playing = t is not None and not self.player.paused
        self.play_button.set_icon_name("media-playback-pause-symbolic" if playing else "media-playback-start-symbolic")
        self.play_button.set_tooltip_text("Pause" if playing else "Play")
        on = bool(t and t.get("favourite"))
        for c in ("liked", "dim-label"):
            self.now_heart.remove_css_class(c)
        self.now_heart.add_css_class("liked" if on else "dim-label")
        self.now_heart.set_sensitive(t is not None)
        mode = self.player.repeat
        self.repeat_button.set_icon_name("media-playlist-repeat-song-symbolic" if mode == "one" else "media-playlist-repeat-symbolic")
        self.repeat_button.set_tooltip_text({"off": "Repeat: Off", "all": "Repeat: All", "one": "Repeat: This Song"}[mode])
        (self.repeat_button.remove_css_class if mode != "off" else self.repeat_button.add_css_class)("dim-label")
        if self.shuffle_button.get_active() != self.player.shuffled:
            self.shuffle_button.set_active(self.player.shuffled)
        if self.full is not None:
            self.full_play.set_icon_name(self.play_button.get_icon_name())

    def tick(self) -> bool:
        pos, dur = self.player.position()
        if self.player.current is not None:
            dur = dur or self.player.current.get("duration") or 0
            adj = self.scale.get_adjustment()
            adj.set_upper(max(dur, 1))
            if not self.scale.has_css_class("dragging"):
                adj.set_value(pos)
            self.pos_label.set_label(clock(pos))
            self.dur_label.set_label(clock(dur))
            if self.full is not None:
                self.full_scale.get_adjustment().set_upper(max(dur, 1))
                self.full_scale.get_adjustment().set_value(pos)
                self.follow_lyrics(pos)
        else:
            self.scale.get_adjustment().set_value(0)
            self.pos_label.set_label("0:00")
            self.dur_label.set_label("0:00")
        return True

    # queue ---------------------------------------------------------------------------------------------------------

    def queue_view(self) -> Gtk.Widget:
        tv = Adw.ToolbarView()
        head = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False, title_widget=Adw.WindowTitle(title="Queue"))
        head.pack_end(flat_button("window-close-symbolic", "Close", lambda: self.queue_button.set_active(False)))
        tv.add_top_bar(head)
        self.queue_list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.queue_list.connect("row-activated", lambda _l, r: self.player.jump(r.index))
        tv.set_content(Gtk.ScrolledWindow(child=self.queue_list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        return tv

    def fill_queue(self) -> None:
        if not self.queue_panel.get_show_sidebar():
            self.queue_stale = True  # made when the queue is opened: playing a song never waits for it
            return
        self.queue_stale = False
        while (r := self.queue_list.get_row_at_index(0)) is not None:
            self.queue_list.remove(r)
        for i, t in enumerate(self.player.queue):
            if i < self.player.index:
                continue
            if i > self.player.index + 150:  # a whole library in the queue: the next 150 are enough to see
                break
            r = Gtk.ListBoxRow()
            r.index = i
            b = Gtk.Box(spacing=10, margin_top=4, margin_bottom=4)
            b.append(Cover(t, 36))
            w = vbox(1, hexpand=True, valign=Gtk.Align.CENTER)
            w.append(Gtk.Label(label=t.get("title") or "", xalign=0, ellipsize=3, css_classes=["queue-now"] if i == self.player.index else []))
            if t.get("artist"):
                w.append(Gtk.Label(label=t["artist"], xalign=0, ellipsize=3, css_classes=["dim-label", "caption"]))
            b.append(w)
            if i != self.player.index:
                b.append(flat_button("list-remove-symbolic", "Remove From the Queue", lambda i=i: self.player.remove(i)))
            r.set_child(b)
            self.context(r, lambda i=i, t=t: self.queue_menu(i, t))
            self.queue_list.append(r)

    def queue_menu(self, i: int, t: dict[str, Any]) -> tuple:
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()
        for name, label, fn in (("now", "Play Now", lambda: self.player.jump(i)),
                                ("drop", "Remove From the Queue", lambda: self.player.remove(i)),
                                ("album", "Go to Album", lambda: self.open_album({"artist": who(t), "album": t.get("album") or ""})),
                                ("artist", "Go to Artist", lambda: self.open_artist(who(t)))):
            if (name == "drop" and i == self.player.index) or (name == "album" and not t.get("album")) or (name == "artist" and not who(t)):
                continue
            a = Gio.SimpleAction(name=name)
            a.connect("activate", lambda *_x, fn=fn: fn())
            group.add_action(a)
            menu.append(label, "queue." + name)
        return menu, group, "queue"

    # lyrics --------------------------------------------------------------------------------------------------------

    def show_lyrics(self, on: bool) -> None:
        """The lyrics fill the window, as the web Sound's full screen: the blurred cover behind, the cover and the controls
        at the left, the lyrics at the right. Esc or ⌄ leaves."""
        if on and self.full is None:
            self.full = self.full_view()
            self.full_handle = Gtk.WindowHandle(child=self.full)  # held and dragged anywhere empty, the window moves here too
            self.over.add_overlay(self.full_handle)
            self.load_lyrics()
        elif not on and self.full is not None:
            self.over.remove_overlay(self.full_handle)
            self.full = None
        if self.lyrics_button.get_active() != on:
            self.lyrics_button.set_active(on)

    def escape(self) -> bool:
        if self.unpick():
            return True
        if self.full is not None:
            self.show_lyrics(False)
            return True
        if self.entry.get_text():
            self.entry.set_text("")
            return True
        return False

    def full_view(self) -> Gtk.Widget:
        over = Gtk.Overlay(css_classes=["full-lyrics", "lyrics-" + config.load().sound_lyrics_size])
        self.full_back = Blurred()
        over.set_child(self.full_back)
        page = vbox(0)
        top = Gtk.Box(spacing=6, margin_top=6, margin_start=6, margin_end=6)  # the window's own buttons (close…) stay
        top.append(Gtk.WindowControls(side=Gtk.PackType.START))
        top.append(flat_button("go-down-symbolic", "Back to the Library (Esc)", lambda: self.show_lyrics(False)))
        top.append(Gtk.Box(hexpand=True))
        top.append(Gtk.WindowControls(side=Gtk.PackType.END))
        page.append(top)
        body = Gtk.Box(spacing=60, margin_start=60, margin_end=60, margin_bottom=30, vexpand=True)
        left = vbox(12, valign=Gtk.Align.CENTER, width_request=300)
        self.full_cover = Cover(None, 300)
        left.append(self.full_cover)
        self.full_title = Gtk.Label(xalign=0, ellipsize=3, max_width_chars=22, css_classes=["full-name"])
        self.full_artist = Gtk.Label(xalign=0, ellipsize=3, css_classes=["dim-label"])
        left.append(self.full_title)
        left.append(self.full_artist)
        self.full_scale = Gtk.Scale(draw_value=False, adjustment=Gtk.Adjustment(lower=0, upper=1, step_increment=1))
        self.full_scale.connect("change-value", self.seek_to)
        left.append(self.full_scale)
        buttons = Gtk.Box(spacing=14, halign=Gtk.Align.CENTER)
        self.full_play = Gtk.Button(icon_name=self.play_button.get_icon_name(), css_classes=["circular", "suggested-action"], tooltip_text="Play or Pause")
        self.full_play.connect("clicked", lambda _b: self.toggle())
        for w in (flat_button("media-skip-backward-symbolic", "Previous", self.player.previous), self.full_play,
                  flat_button("media-skip-forward-symbolic", "Next", self.player.next)):
            buttons.append(w)
        left.append(buttons)
        body.append(left)
        self.lyric_box = vbox(0, hexpand=True)
        self.lyric_scroll = Gtk.ScrolledWindow(child=self.lyric_box, hexpand=True, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                               vscrollbar_policy=Gtk.PolicyType.EXTERNAL)
        body.append(self.lyric_scroll)
        page.append(body)
        over.add_overlay(page)
        return over

    def load_lyrics(self) -> None:
        if self.full is None:
            return
        t = self.player.current
        self.full_cover.set_track(t)
        self.full_title.set_label((t or {}).get("title") or "Nothing Playing")
        self.full_artist.set_label((t or {}).get("artist") or "")
        self.full_artist.set_visible(bool((t or {}).get("artist")))
        self.lyric_labels, self.lyric_times, self.lyric_now = [], [], -1
        while (c := self.lyric_box.get_first_child()) is not None:
            self.lyric_box.remove(c)
        self.full_back.set_texture(None)
        if t is None:
            return

        def back(path, _err) -> None:
            if path and self.full is not None:
                self.full_back.set_texture(Gdk.Texture.new_from_filename(str(path)))

        background(lambda: art.cover(t, 512), back)

        def show(found, _err) -> None:
            if self.full is None or self.player.current is not t:
                return
            lines, synced = found or ([], False)
            if not lines:
                self.lyric_box.append(Adw.StatusPage(icon_name="format-justify-left-symbolic", title="No Lyrics", vexpand=True))
                return
            # room above and below, so the first and last lines can sit in the middle
            self.lyric_box.append(Gtk.Box(height_request=240))
            for at, words in lines:
                lab = Gtk.Label(label=words or "♪", xalign=0, wrap=True, css_classes=["lyric"] + ([] if synced else ["plain"]))
                if synced:
                    click = Gtk.GestureClick()
                    click.connect("released", lambda *_a, at=at: (self.player.seek(at), self.app.mpris.seeked(at)))
                    lab.add_controller(click)
                    lab.set_cursor(Gdk.Cursor.new_from_name("pointer"))
                    self.lyric_labels.append(lab)
                    self.lyric_times.append(at)
                self.lyric_box.append(lab)
            self.lyric_box.append(Gtk.Box(height_request=240))

        background(lambda: art.lyrics(t), show)

    def follow_lyrics(self, pos: float) -> None:
        """The line being sung big and bright in the middle, the lines sung dimmer; the view glides to it."""
        times = getattr(self, "lyric_times", [])
        if not times:
            return
        now = max((i for i, at in enumerate(times) if at <= pos + 0.2), default=-1)
        if now == self.lyric_now:
            return
        self.lyric_now = now
        for i, lab in enumerate(self.lyric_labels):
            lab.set_css_classes(["lyric"] + (["past"] if i < now else []) + (["now"] if i == now else []))
        if now < 0:
            return

        def glide() -> bool:
            if self.full is None or now >= len(self.lyric_labels):
                return False
            ok, rect = self.lyric_labels[now].compute_bounds(self.lyric_box)
            if ok:
                adj = self.lyric_scroll.get_vadjustment()
                goal = max(0, rect.get_y() + rect.get_height() / 2 - adj.get_page_size() / 2)
                anim = Adw.TimedAnimation(widget=self.lyric_scroll, value_from=adj.get_value(), value_to=goal, duration=450,
                                          target=Adw.PropertyAnimationTarget.new(adj, "value"), easing=Adw.Easing.EASE_OUT_CUBIC)
                anim.play()
                self.lyric_anim = anim
            return False

        GLib.idle_add(glide)  # after the new classes are applied

    # window --------------------------------------------------------------------------------------------------------

    def toast(self, text: str) -> None:
        self.toasts.add_toast(Adw.Toast(title=esc(text), timeout=3))

    def on_close(self, _w) -> bool:
        """Closing while music plays keeps it playing (GNOME's media controls go on); the window comes back with Raise."""
        if self.player.current is not None and not self.player.paused and config.load().sound_keep_playing:
            self.set_visible(False)
            self.app.keep_playing()
            return True
        return False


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
            return made + art.warm([art.artist_card(a["artist"], a.get("path"), album_firsts(a), a.get("server_id")) for a in artists], stop=lambda: self.lib.gen != gen)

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
            if COVERS is not None:
                COVERS.forget()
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


def main() -> int:
    return SoundApp().run(sys.argv[:1])
