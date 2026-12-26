"""Sound: a song's details, edited on the desktop (SD-8, István 2026-12-25). The same fields as the web's song panel: title,
artists, album, album artist, track, disc, year, genres, country, language, lyrics and cover. Only the filled details show;
the rest wait behind Add a Detail. Save sends what changed to Curo, which writes it into the song file; the Music folder
here is a read-only copy and receives the changed file. Sound never writes into it. Offline, the edit waits in the outbox.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from ..music import sync  # noqa: E402
from .widgets import background, esc  # noqa: E402

# key, label, list joined by "; "
FIELDS = [("title", "Title", False), ("artists", "Artists", True), ("album", "Album", False), ("albumartist", "Album Artist", False),
          ("tracknumber", "Track", False), ("discnumber", "Disc", False), ("date", "Year or Date", False), ("genre", "Genres", True),
          ("releasecountry", "Country", False), ("language", "Language", False)]
ALWAYS = ("title", "artists")
NUMBERS = ("tracknumber", "discnumber")
MAX_COVER = 10 * 1024 * 1024


def split_names(text: str) -> list[str]:
    return list(dict.fromkeys(n.strip() for n in text.replace(",", ";").split(";") if n.strip()))


def from_local(track: dict[str, Any]) -> dict[str, Any]:
    """What Sound's own index knows, for when the server isn't reached: the edit still waits in the outbox."""
    artists = split_names(str(track.get("artist") or ""))
    return {"tags": {"title": track.get("title") or "", "album": track.get("album") or "", "albumartist": track.get("albumartist") or "",
                     "tracknumber": str(track.get("track") or ""), "discnumber": str(track.get("disc") or ""),
                     "date": str(track.get("year") or ""), "genre": track.get("genre") or "", "releasecountry": "", "language": ""},
            "artists": artists, "lyrics": None, "cover": None, "offline": True}


class SongDetails(Adw.Dialog):
    def __init__(self, track: dict[str, Any], on_saved: Callable[[bool], None] | None = None,
                 api_factory: Callable[[], Any] | None = None):
        super().__init__(title="Song Details", content_width=520, content_height=640)
        self.track, self.on_saved = track, on_saved
        self.api_factory = api_factory or self._api
        self.have: dict[str, Any] = {}
        self.rows: dict[str, Adw.EntryRow] = {}
        self.cover_bytes: bytes | None = None  # None: unchanged; b"": taken off
        head = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _b: self.close())
        self.save_button = Gtk.Button(label="Save", css_classes=["suggested-action"], sensitive=False)
        self.save_button.connect("clicked", lambda _b: self.save())
        head.pack_start(cancel)
        head.pack_end(self.save_button)
        self.stack = Gtk.Stack()
        self.stack.add_named(Adw.Spinner(), "wait")
        self.page = Adw.PreferencesPage()
        self.stack.add_named(self.page, "form")
        tv = Adw.ToolbarView(content=self.stack)
        tv.add_top_bar(head)
        self.toasts = Adw.ToastOverlay(child=tv)
        self.set_child(self.toasts)
        self.stack.set_visible_child_name("wait")
        background(self.load, self.loaded)

    @staticmethod
    def _api():
        from .. import config, tokens
        from ..api import connect

        if not config.load().server or not tokens.load():
            raise ConnectionError("not connected")
        return connect(timeout=10)

    def load(self) -> dict[str, Any]:
        try:
            got = sync.song_details(self.api_factory(), self.track)
        except Exception:  # noqa: BLE001  offline or not connected: Sound's own index fills the form
            got = None
        return got or from_local(self.track)

    def loaded(self, have: dict[str, Any], err) -> None:
        self.have = have or from_local(self.track)
        tags = self.have.get("tags") or {}
        top = Adw.PreferencesGroup()
        cover_box = Gtk.Box(spacing=16, margin_bottom=6)
        self.picture = Gtk.Picture(width_request=112, height_request=112, content_fit=Gtk.ContentFit.COVER, css_classes=["card"],
                                   overflow=Gtk.Overflow.HIDDEN)
        self.show_cover()
        cover_box.append(self.picture)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
        side.append(Gtk.Label(label=tags.get("title") or self.track.get("title") or "Untitled", xalign=0, wrap=True, css_classes=["title-3"]))
        side.append(Gtk.Label(label=", ".join(self.have.get("artists") or []), xalign=0, wrap=True, css_classes=["dim-label"]))
        buttons = Gtk.Box(spacing=6)
        change = Gtk.Button(label="Change Cover…", css_classes=["pill"])
        change.connect("clicked", lambda _b: self.choose_cover())
        buttons.append(change)
        self.remove_cover = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Remove Cover", css_classes=["circular", "flat"],
                                       visible=bool(self.have.get("cover")))
        self.remove_cover.connect("clicked", lambda _b: self.take_cover_off())
        buttons.append(self.remove_cover)
        side.append(buttons)
        cover_box.append(side)
        top.add(cover_box)
        self.page.add(top)

        self.group = Adw.PreferencesGroup()
        self.page.add(self.group)
        self.adders: dict[str, str] = {}
        for key, label, many in FIELDS:
            value = "; ".join(self.have.get("artists") or []) if key == "artists" else str(tags.get(key) or "")
            row = Adw.EntryRow(title=label, text=value, visible=key in ALWAYS or bool(value))
            if key in NUMBERS:
                row.set_input_purpose(Gtk.InputPurpose.DIGITS)
            row.original = value
            row.connect("changed", lambda _r: self.changed())
            self.rows[key] = row
            self.group.add(row)
            if not row.get_visible():
                self.adders[key] = label
        self.lyrics_group = Adw.PreferencesGroup(title="Lyrics")
        self.lyrics = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=10, bottom_margin=10, left_margin=12, right_margin=12,
                                   height_request=180, css_classes=["card"])
        words = self.have.get("lyrics")
        self.lyrics_known = words is not None  # offline the file's words aren't known: they are left alone
        self.lyrics.get_buffer().set_text(words or "")
        self.lyrics_original = words or ""
        self.lyrics.get_buffer().connect("changed", lambda _b: self.changed())
        self.lyrics_group.add(self.lyrics)
        self.lyrics_group.set_visible(bool(words))
        self.lyrics.set_sensitive(self.lyrics_known)
        self.page.add(self.lyrics_group)
        if not words and self.lyrics_known:
            self.adders["lyrics"] = "Lyrics"
        more = Adw.PreferencesGroup()
        self.add_button = Gtk.MenuButton(label="Add a Detail", halign=Gtk.Align.CENTER, css_classes=["pill"], visible=bool(self.adders))
        self.fill_adders()
        more.add(self.add_button)
        self.page.add(more)
        file_group = Adw.PreferencesGroup()
        path = Adw.ActionRow(title="File", subtitle=esc(self.have.get("path") or sync.rel(self.track)), subtitle_selectable=True)
        file_group.add(path)
        self.page.add(file_group)
        self.stack.set_visible_child_name("form")
        if self.have.get("offline"):
            self.toasts.add_toast(Adw.Toast(title="Offline: saved changes wait to be sent", timeout=4))

    def fill_adders(self) -> None:
        menu = Gio.Menu()
        group = Gio.SimpleActionGroup()
        for key, label in self.adders.items():
            a = Gio.SimpleAction.new(key, None)
            a.connect("activate", lambda *_a, k=key: self.reveal(k))
            group.add_action(a)
            menu.append(label, f"add.{key}")
        self.add_button.insert_action_group("add", group)
        self.add_button.set_menu_model(menu)
        self.add_button.set_visible(bool(self.adders))

    def reveal(self, key: str) -> None:
        self.adders.pop(key, None)
        if key == "lyrics":
            self.lyrics_group.set_visible(True)
            self.lyrics.grab_focus()
        else:
            self.rows[key].set_visible(True)
            self.rows[key].grab_focus()
        self.fill_adders()

    # cover

    def show_cover(self) -> None:
        if self.cover_bytes:
            try:
                self.picture.set_paintable(Gdk.Texture.new_from_bytes(GLib.Bytes.new(self.cover_bytes)))
                return
            except GLib.Error:
                pass
        if self.cover_bytes is None and self.track.get("path"):
            try:
                from ..music import art

                found = art.cover(self.track, 256)  # read from the local copy, never written
                if found:
                    self.picture.set_paintable(Gdk.Texture.new_from_filename(str(found)))
                    return
            except Exception:  # noqa: BLE001
                pass
        self.picture.set_paintable(None)

    def choose_cover(self) -> None:
        d = Gtk.FileDialog(title="Cover")
        f = Gtk.FileFilter(name="Pictures")
        f.add_mime_type("image/*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)
        d.set_filters(filters)

        def done(dialog, res) -> None:
            try:
                got = dialog.open_finish(res)
            except GLib.Error:
                return
            try:
                data = Path(got.get_path()).read_bytes()
            except OSError:
                return
            if len(data) > MAX_COVER:
                self.toasts.add_toast(Adw.Toast(title="The picture is over 10 MB", timeout=3))
                return
            self.cover_bytes = data
            self.show_cover()
            self.remove_cover.set_visible(True)
            self.changed()

        d.open(self.get_root(), None, done)

    def take_cover_off(self) -> None:
        self.cover_bytes = b""
        self.show_cover()
        self.remove_cover.set_visible(False)
        self.changed()

    # saving

    def changes(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, _label, many in FIELDS:
            row = self.rows.get(key)
            if row is None:
                continue
            text = row.get_text().strip()
            if text == row.original.strip():
                continue
            out[key] = split_names(text) if key == "artists" else ("; ".join(split_names(text)) if many else text)
        if self.lyrics_known:
            b = self.lyrics.get_buffer()
            words = b.get_text(b.get_start_iter(), b.get_end_iter(), True)
            if words.strip() != self.lyrics_original.strip():
                out["lyrics"] = words.strip()
        if self.cover_bytes is not None:
            out["cover"] = base64.b64encode(self.cover_bytes).decode() if self.cover_bytes else ""
        return out

    def valid(self) -> bool:
        ok = True
        for key in NUMBERS:
            row = self.rows.get(key)
            bad = row is not None and bool(row.get_text().strip()) and not row.get_text().strip().isdigit()
            (row.add_css_class if bad else row.remove_css_class)("error")
            ok = ok and not bad
        if "artists" in self.rows and self.rows["artists"].original and not split_names(self.rows["artists"].get_text()):
            ok = False
        return ok

    def changed(self) -> None:
        self.save_button.set_sensitive(self.valid() and bool(self.changes()))

    def save(self) -> None:
        if not self.valid():
            return
        sent = sync.edit_song(self.track, self.changes())
        if self.on_saved:
            self.on_saved(sent)
        self.close()
