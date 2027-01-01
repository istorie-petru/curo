"""Music's pictures, drawn the same way on every page whatever the theme (István, 2026-12-30): an artist is a circle,
everything else a square with the web's rounded corners. Covers come from the cache (music/art.py) through a few workers,
and a row given the same album again keeps its picture, so nothing blinks. A mix without four album covers gets the web's
made picture: the same hash, colours and layouts as sound.js mixArt and the phone's MixArt.kt.
"""

from __future__ import annotations

from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GLib, Graphene, Gtk  # noqa: E402

from ..music import art  # noqa: E402


# The web's tag colours (tokens.css, light), which its mix pictures are drawn in; the phone uses the same (MixArt.kt).
TAG_COLOURS = {"violet": "#7564bd", "teal": "#1a94a8", "coral": "#b55334", "indigo": "#4b49c8", "amber": "#9a6a00",
               "magenta": "#c01f8f", "sky": "#1b7ba7", "green": "#2a8a52", "rose": "#c24a68"}
MIX_COLOURS = ["violet", "teal", "coral", "indigo", "amber", "magenta", "sky", "green", "rose"]
# One circle: its diameter and centre as parts of the side, and how much shows through (sound.css .snd-mix-shape-N).
MIX_LAYOUTS = [((0.56, 0.5, 0.5, 0.3), (1.04, 0.5, 0.5, 0.18)), ((0.72, 0.32, 0.32, 0.3), (0.72, 0.68, 0.68, 0.25)),
               ((1.1, 0.5, 1.0, 0.3), (0.56, 0.5, 0.5, 0.25)), ((1.2, 1.0, 0.0, 0.3), (1.2, 0.0, 1.0, 0.25))]
MIX_ICONS = {"weekly-random": "media-playlist-shuffle-symbolic", "on-repeat": "media-playlist-repeat-symbolic", "recently-played": "document-open-recent-symbolic",
             "most-played": "go-up-symbolic", "favourites": "emote-love-symbolic"}


def corner(size: int) -> float:
    """The one rounding of every square picture (covers, mixes, playlists), as the web's (8 px; 4 px on the small rows)."""
    return 4 if size < 64 else 8


def mix_look(name: str, key: str = "") -> tuple[list[str], int]:
    """The web's sum over the mix's key and name (sound.js mixArt), in 32-bit numbers: its three colours and layout. The
    same name gives the same picture on the web, the phone and here."""
    n = 7
    for ch in key + (name or ""):
        n = (n * 31 + ord(ch)) & 0xFFFFFFFF
    n = ((n ^ (n >> 16)) * 0x45D9F3B) & 0xFFFFFFFF
    n = (n ^ (n >> 16)) & 0xFFFFFFFF
    k = len(MIX_COLOURS)
    one = n % k
    two = (one + 1 + (n >> 5) % (k - 1)) % k
    three = (two + 1 + (n >> 9) % (k - 1)) % k
    while three in (one, two):
        three = (three + 1) % k
    return [MIX_COLOURS[one], MIX_COLOURS[two], MIX_COLOURS[three]], (n >> 11) % 4


def _mixed(a: str, b: str, part_a: float) -> Gdk.RGBA:
    """color-mix(in srgb, a part_a, b)."""
    x, y = Gdk.RGBA(), Gdk.RGBA()
    x.parse(a), y.parse(b)
    out = Gdk.RGBA()
    out.red, out.green, out.blue = (x.red * part_a + y.red * (1 - part_a), x.green * part_a + y.green * (1 - part_a),
                                    x.blue * part_a + y.blue * (1 - part_a))
    out.alpha = 1
    return out


class MadeArt(Gtk.Widget):
    """A mix's picture when it has no four album covers, drawn as the web draws it: a gradient of one palette colour, two
    see-through circles of two others in one of four layouts (the mix's icon goes over it)."""

    def __init__(self, name: str, size: int, key: str = "", colours: list[str] | None = None, shape: int | None = None):
        super().__init__(width_request=size, height_request=size, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        self.colours, self.shape = mix_look(name, key)
        if colours:
            self.colours = colours
        if shape is not None:
            self.shape = shape

    def do_snapshot(self, snapshot) -> None:
        from gi.repository import Gsk

        w, h = self.get_width(), self.get_height()
        rect = Graphene.Rect().init(0, 0, w, h)
        clip = Gsk.RoundedRect()
        clip.init_from_rect(rect, corner(min(w, h)))
        snapshot.push_rounded_clip(clip)
        a, b, c = (TAG_COLOURS[x] for x in self.colours)
        # linear-gradient(160deg, a and white 85/15, a and black 60/40)
        import math

        ang = math.radians(160)
        dx, dy = math.sin(ang), -math.cos(ang)
        half = abs(w * dx) / 2 + abs(h * dy) / 2
        start = Graphene.Point().init(w / 2 - dx * half, h / 2 - dy * half)
        end = Graphene.Point().init(w / 2 + dx * half, h / 2 + dy * half)
        stops = []
        for at, col in ((0.0, _mixed(a, "#ffffff", 0.85)), (1.0, _mixed(a, "#000000", 0.6))):
            st = Gsk.ColorStop()
            st.offset, st.color = at, col
            stops.append(st)
        snapshot.append_linear_gradient(rect, start, end, stops)
        for (width, x, y, alpha), col in zip(MIX_LAYOUTS[self.shape], (b, c)):
            colour = _mixed(col, "#ffffff", 0.7)
            colour.alpha = alpha
            r = width * w / 2
            circle = Gsk.RoundedRect()
            circle.init_from_rect(Graphene.Rect().init(x * w - r, y * h - r, 2 * r, 2 * r), r)
            snapshot.push_rounded_clip(circle)
            snapshot.append_color(colour, Graphene.Rect().init(x * w - r, y * h - r, 2 * r, 2 * r))
            snapshot.pop()
        snapshot.pop()


def made_art(name: str, size: int, icon: str = "", key: str = "", liked: bool = False) -> Gtk.Widget:
    art_ = MadeArt(name, size, key, ["rose", "coral", "magenta"], 0) if liked else MadeArt(name, size, key)
    over = Gtk.Overlay(child=art_, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    over.add_overlay(Gtk.Image(icon_name=icon or "starred-symbolic", pixel_size=max(12, int(size * 0.26)), css_classes=["on-art"],
                               halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER))
    return over


def mix_art(tracks: list[dict[str, Any]], size: int, name: str, key: str = "", icon: str = "") -> Gtk.Widget:
    """A mix's cover as the web's (István, 2026-12-12): four of its albums' covers in a grid; the Top mixes always, and a mix
    with fewer than four albums, get the picture made from its name."""
    firsts, seen = [], set()
    for t in [] if key.startswith("top") else tracks:
        k = art.album_key(t)
        if (t.get("path") or t.get("server_id")) and k not in seen:  # a song that streams has its cover on the server
            seen.add(k)
            firsts.append(t)
        if len(firsts) == 4:
            break
    if len(firsts) < 4:
        icon = icon or ("starred-symbolic" if key.startswith("top") else MIX_ICONS.get(key, "starred-symbolic"))
        return made_art(name, size, icon, key)
    grid = Gtk.Grid(overflow=Gtk.Overflow.HIDDEN, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    for i, t in enumerate(firsts):
        grid.attach(Cover(t, size // 2, square=True), i % 2, i // 2, 1, 1)
    return Rounded(grid, size)


class Rounded(Gtk.Widget):
    """Clips what it holds to the one rounded square (a grid of four covers, a playlist's own picture)."""

    def __init__(self, child: Gtk.Widget, size: int, round_: bool = False):
        super().__init__(halign=Gtk.Align.START, valign=Gtk.Align.CENTER, width_request=size, height_request=size)
        self.size, self.round = size, round_
        self.set_layout_manager(Gtk.BinLayout())
        child.set_parent(self)

    def do_snapshot(self, snapshot) -> None:
        from gi.repository import Gsk

        w, h = self.get_width(), self.get_height()
        clip = Gsk.RoundedRect()
        clip.init_from_rect(Graphene.Rect().init(0, 0, w, h), min(w, h) / 2 if self.round else corner(min(w, h)))
        snapshot.push_rounded_clip(clip)
        child = self.get_first_child()
        while child is not None:
            self.snapshot_child(child, snapshot)
            child = child.get_next_sibling()
        snapshot.pop()

    def do_dispose(self) -> None:
        child = self.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            child.unparent()
            child = nxt


def own_picture(under: Gtk.Widget, uid: str, stamp: str, size: int) -> Gtk.Widget:
    over = Gtk.Overlay(child=under, halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
    shown = Gtk.Picture(width_request=size, height_request=size, can_shrink=True, content_fit=Gtk.ContentFit.COVER, visible=False)
    over.add_overlay(Rounded(shown, size))

    def got(path) -> bool:
        if path:
            shown.set_filename(str(path))
            shown.set_visible(True)
        return False

    import threading

    threading.Thread(target=lambda: GLib.idle_add(got, art.playlist_picture(uid, stamp)), name="sound-playlist-picture", daemon=True).start()
    return over


class Covers:
    """A few workers for every cover on screen, newest asks first (what was just scrolled to), pictures kept in memory by
    album. A thread per cover made thousands of threads on a big library (István, 2026-12-24: "it is very slow"); one
    worker let a slow answer from the server hold every cover behind it, so three share the asks."""

    WORKERS = 3

    def __init__(self) -> None:
        import collections
        import threading

        self.asks: collections.deque = collections.deque()
        self.waiting: dict = {}  # key -> the widgets that want it (one album's songs share a cover: made once)
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.textures: collections.OrderedDict = collections.OrderedDict()
        for n in range(self.WORKERS):
            threading.Thread(target=self.work, name=f"sound-covers-{n}", daemon=True).start()

    def forget(self) -> None:
        self.textures.clear()

    def drop(self, track: dict[str, Any]) -> None:
        k = art.album_key(track)
        for key in [x for x in self.textures if x[0] == k]:
            del self.textures[key]

    @staticmethod
    def key_of(track: dict[str, Any], size: int) -> tuple:
        return art.album_key(track), art.bucket_of(size)

    def known(self, key: tuple) -> Gdk.Texture | None:
        tex = self.textures.get(key)
        if tex is not None:
            self.textures.move_to_end(key)
        return tex

    def keep(self, key: tuple, tex: Gdk.Texture) -> None:
        self.textures[key] = tex
        while len(self.textures) > 800:
            self.textures.popitem(last=False)

    def ask(self, widget: "Cover", track: dict[str, Any], size: int) -> None:
        key = widget.want
        with self.lock:
            fresh = key not in self.waiting
            self.waiting.setdefault(key, []).append(widget)
            if fresh:
                self.asks.append((key, dict(track), size))
                if len(self.asks) > 400:  # long scrolled past: never drawn
                    old = self.asks.popleft()
                    self.waiting.pop(old[0], None)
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
            with self.lock:
                try:
                    key, track, size = self.asks.pop()
                except IndexError:
                    self.ready.clear()
                    continue
                if not any(w.want == key for w in self.waiting.get(key, [])):
                    self.waiting.pop(key, None)
                    continue  # every row that asked shows another song now
            try:
                path = art.cover(track, size)
            except Exception:  # noqa: BLE001
                path = None
            GLib.idle_add(self.show, key, str(path) if path else None)

    def show(self, key, path: str | None) -> bool:
        with self.lock:
            widgets = self.waiting.pop(key, [])
        tex = self.textures.get(key)
        if tex is None and path:
            try:
                tex = Gdk.Texture.new_from_filename(path)
            except GLib.Error:
                tex = None
            if tex is not None:
                self.keep(key, tex)
        for w in widgets:
            if w.want == key:
                w.shown(tex)
        return False


COVERS: Covers | None = None


def covers() -> Covers:
    global COVERS
    if COVERS is None:
        COVERS = Covers()
    return COVERS


class Cover(Gtk.Widget):
    """A song's, album's or artist's picture at a size, drawn in the one shape whatever the theme: a circle for an artist,
    a square with rounded corners for everything else. A soft square with a note until it is there; a row given the same
    album again keeps its picture (no blink), and one already made shows at once."""

    def __init__(self, track: dict[str, Any] | None, size: int, round_: bool = False, square: bool = False):
        super().__init__(width_request=size, height_request=size, hexpand=False, vexpand=False,
                         halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        self.size, self.round, self.square = size, round_, square
        self.want = None
        self.texture: Gdk.Texture | None = None
        self.set_track(track)

    def do_measure(self, orientation, for_size):  # always its own size, whatever the picture's
        return self.size, self.size, -1, -1

    def set_round(self, on: bool) -> None:
        self.round = on
        self.queue_draw()

    def do_snapshot(self, snapshot) -> None:
        from gi.repository import Gsk

        w, h = self.get_width(), self.get_height()
        rect = Graphene.Rect().init(0, 0, w, h)
        if not self.square:
            clip = Gsk.RoundedRect()
            clip.init_from_rect(rect, min(w, h) / 2 if self.round else corner(min(w, h)))
            snapshot.push_rounded_clip(clip)
        if self.texture is not None:
            tw, th = self.texture.get_width(), self.texture.get_height()
            scale = max(w / tw, h / th)  # covers the square, cut in the middle
            dw, dh = tw * scale, th * scale
            snapshot.append_scaled_texture(self.texture, Gsk.ScalingFilter.TRILINEAR,
                                           Graphene.Rect().init((w - dw) / 2, (h - dh) / 2, dw, dh))
        else:
            tint = self.get_color()
            tint.alpha = 0.08
            snapshot.append_color(tint, rect)
            icon = Gtk.IconTheme.get_for_display(self.get_display()).lookup_icon(
                "folder-music-symbolic", None, max(12, self.size // 3), self.get_scale_factor(), Gtk.TextDirection.NONE, 0)
            side = max(12, self.size // 3)
            snapshot.save()
            snapshot.translate(Graphene.Point().init((w - side) / 2, (h - side) / 2))
            colour = self.get_color()
            colour.alpha = 0.35
            icon.snapshot_symbolic(snapshot, side, side, [colour])
            snapshot.restore()
        if not self.square:
            snapshot.pop()

    def shown(self, tex: Gdk.Texture | None) -> None:
        if tex is not None:
            self.texture = tex
            self.queue_draw()

    def set_track(self, track: dict[str, Any] | None) -> None:
        if not track or not (track.get("path") or track.get("server_id") or track.get("picture") or track.get("candidates")
                             or track.get("version")):
            self.want, self.texture = None, None
            self.queue_draw()
            return
        c = covers()
        key = c.key_of(track, self.size)
        if key == self.want and self.texture is not None:
            return  # the same picture: nothing changes, nothing blinks
        self.want = key
        tex = c.known(key)
        if tex is None:
            made = art.cached(track, self.size)  # made earlier (this run or another): read now, it is small
            if made is not None:
                try:
                    tex = Gdk.Texture.new_from_filename(str(made))
                    c.keep(key, tex)
                except GLib.Error:
                    tex = None
        if tex is not None:
            self.texture = tex
            self.queue_draw()
            return
        self.texture = None  # another album's picture never stays on this row while its own comes
        self.queue_draw()
        c.ask(self, track, self.size)
