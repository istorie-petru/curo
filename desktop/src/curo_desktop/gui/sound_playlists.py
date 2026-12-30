"""Editing playlists in Music (István, 2026-12-30: "much better edit playlists on the desktop app"): name and description,
the picture (from the ⋯ menu, sent to Curo so every app shows it), sorting once, removing duplicates, moving songs
(dragging, Move Up/Down, to the top or bottom, several picked at once), and deleting with Undo. Every change shows at
once and waits in the outbox the background service sends (music/sync.py).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from ..music import art, sync  # noqa: E402
from .sound_art import covers  # noqa: E402
from .widgets import background  # noqa: E402


def who(t: dict[str, Any]) -> str:
    return t.get("albumartist") or t.get("artist") or ""


class PlaylistEditing:
    """The playlist half of the Music window (gui/sound.py SoundWindow)."""

    def move_picked(self, step: int) -> None:
        _t, idx, uid, _c = self.pick
        if not idx or not uid:
            return
        target = (idx[0] + step if step < 0 else idx[-1] + 1 + step) if abs(step) < (1 << 29) else (0 if step < 0 else 1 << 30)
        self.move_in_playlist(uid, idx, target, keep_picked=True)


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
            if isinstance(w, type(self)):
                w.drop_pages("playlist:" + uid, "home")
        if self.place == "playlist:" + uid:
            adj = self.scroll_of()
            at = adj.get_value() if adj else 0
            self.nav.replace([self.kept_page(self.place)])
            if adj is not None:
                GLib.idle_add(lambda: (self.scroll_of() and self.scroll_of().set_value(at), False)[1])  # stays where it was
            if picked:
                GLib.idle_add(lambda: (self.repick(picked), False)[1])


    def edit_playlist(self, uid: str) -> None:
        """The playlist's name and description, as the web's playlist window has them."""
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        if not p:
            return
        d = Adw.AlertDialog(heading="Edit Playlist", close_response="cancel", default_response="save")
        name = Adw.EntryRow(title="Name", text=p.get("name") or "")
        about = Adw.EntryRow(title="Description", text=p.get("description") or "")
        lb = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        lb.append(name)
        lb.append(about)
        d.set_extra_child(lb)
        d.add_response("cancel", "Cancel")
        d.add_response("save", "Save")
        d.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        name.connect("changed", lambda e: d.set_response_enabled("save", bool(e.get_text().strip())))
        for e in (name, about):
            e.connect("entry-activated", lambda _e: name.get_text().strip() and (d.response("save"), d.close()))

        def answered(_d, r: str) -> None:
            new, words = name.get_text().strip(), about.get_text().strip()
            if r != "save" or not new or (new == (p.get("name") or "") and words == (p.get("description") or "")):
                return
            sync.change_playlist(uid, name=new if new != p.get("name") else None,
                                 description=words if words != (p.get("description") or "") else None)
            self.app.kick_sync()
            self.fill_places()
            self.playlist_changed(uid)

        d.connect("response", answered)
        d.present(self)


    def rename_playlist(self, uid: str) -> None:
        self.edit_playlist(uid)


    def sort_playlist(self, uid: str, key: str) -> None:
        """Puts the playlist in order once (it stays a hand-made order: dragging still moves songs)."""
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        if not p:
            return
        rels = list(p.get("tracks") or [])
        songs = self.lib.by_rel(rels, missing=True)
        if len(songs) != len(rels):
            return
        fold = lambda v: str(v or "").casefold()  # noqa: E731
        how = {"title": lambda t: (fold(t.get("title")), fold(who(t))),
               "artist": lambda t: (fold(who(t)), fold(t.get("album")), int(t.get("disc") or 0), int(t.get("track") or 0)),
               "album": lambda t: (fold(t.get("album")), int(t.get("disc") or 0), int(t.get("track") or 0)),
               "added": lambda t: t.get("added") or ""}[key]
        order = sorted(range(len(rels)), key=lambda i: how(songs[i]), reverse=key == "added")
        new = [rels[i] for i in order]
        if new != rels:
            sync.change_playlist(uid, tracks=new)
            self.app.kick_sync()
            self.playlist_changed(uid)
        self.toast("Sorted " + (p.get("name") or "the playlist"))


    def drop_doubles(self, uid: str) -> None:
        p = next((x for x in sync.playlists() if x["uid"] == uid), None)
        if not p:
            return
        rels, seen = list(p.get("tracks") or []), set()
        kept = [r for r in rels if not (r in seen or seen.add(r))]
        sync.change_playlist(uid, tracks=kept)
        self.app.kick_sync()
        self.playlist_changed(uid)
        n = len(rels) - len(kept)
        self.toast(f"Removed {n} duplicate" + ("" if n == 1 else "s"))


    def delete_playlist(self, uid: str) -> None:
        """Deleted at once, with Undo (on the server it goes to the bin, where it can be restored too)."""
        gone = sync.delete_playlist(uid)
        if gone is None:
            return
        self.app.kick_sync()
        for w in self.app.get_windows():
            if isinstance(w, type(self)):
                w.drop_pages("playlist:" + uid, "home")
                w.fill_places()
                if w.place == "playlist:" + uid:
                    w.go("home")
        toast = Adw.Toast(title="Deleted " + (gone.get("name") or "the playlist"), button_label="Undo", timeout=8)

        def undo(_t) -> None:
            sync.restore_playlist(gone)
            self.app.kick_sync()
            for w in self.app.get_windows():
                if isinstance(w, type(self)):
                    w.fill_places()

        toast.connect("button-clicked", undo)
        self.toasts.add_toast(toast)


    def choose_picture(self, playlist: str | None = None, artist: str | None = None) -> None:
        """A picture from this computer for a playlist or an artist, sent to Curo so every app shows the same one."""
        images = Gtk.FileFilter(name="Pictures")
        for kind in ("image/jpeg", "image/png", "image/webp"):
            images.add_mime_type(kind)
        kinds = Gio.ListStore.new(Gtk.FileFilter)
        kinds.append(images)

        def done(d, res) -> None:
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            try:
                data = Path(f.get_path()).read_bytes()
            except (OSError, TypeError):
                self.toast("This picture can't be read")
                return
            self.send_picture(data, playlist=playlist, artist=artist)

        Gtk.FileDialog(title="Choose Picture", filters=kinds, default_filter=images).open(self, None, done)


    def send_picture(self, data: bytes | None, playlist: str | None = None, artist: str | None = None) -> None:
        def work():
            if playlist:
                return art.set_playlist_picture(playlist, data)
            return art.set_artist_picture(artist, data)

        def back(answer, err) -> None:
            if err is not None:
                self.toast("Curo can't be reached now. Try again when it is." if isinstance(err, art._Away) else "The picture wasn't saved")
                return
            if playlist:
                if answer is None:
                    self.toast("The picture wasn't saved")
                    return
                sync.note_picture(playlist, answer)
                self.app.kick_sync()
                self.playlist_changed(playlist)
                self.toast("Picture removed" if data is None else "Picture saved")
                return
            if not answer:
                self.toast("The picture wasn't saved")
                return
            old = self.face(artist)
            art.forget(old)
            covers().drop(old)
            import time

            art.LOCAL_FACES[artist] = "" if data is None else f"here-{int(time.time())}"
            if data is not None:
                art.keep_face(self.face(artist), art._fitted(data))
            sync.add("refresh")
            self.app.kick_sync()
            self.lib.bump()  # every page showing this artist draws their face again
            self.app.redraw()
            page = self.nav.get_visible_page()
            if page is not None and page.get_title() == artist:
                self.nav.pop()
                self.open_artist(artist)
            self.toast("Picture removed" if data is None else "Picture saved")

        background(work, back)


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
