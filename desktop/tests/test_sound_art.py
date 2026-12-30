"""Music's pictures (gui/sound_art.py, music/art.py) and playlist editing (music/sync.py), 2026-12-30."""

import json
import os
import time

import pytest


def test_a_made_mix_picture_matches_the_web_and_the_phone():
    pytest.importorskip("gi")
    from curo_desktop.gui.sound_art import mix_look

    # the values sound.js mixArt gives (pinned on the phone too: MixLookTest.kt)
    assert mix_look("Daily mix", "daily") == (["green", "magenta", "indigo"], 3)
    assert mix_look("Top songs 2026", "top-2026") == (["indigo", "coral", "magenta"], 2)
    assert mix_look("On repeat", "on-repeat") == (["rose", "indigo", "magenta"], 2)
    assert mix_look("Ștefan’s mix 🎵", "x") == (["violet", "coral", "teal"], 1)


def test_covers_keep_one_shape_and_never_blink(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.gui import sound_art
    from curo_desktop.music import art

    song = {"title": "S", "artist": "A", "album": "B", "path": str(tmp_path / "s.flac")}
    made = art._cache() / f"{art.album_key(song)}-128.jpg"
    from PIL import Image

    Image.new("RGB", (128, 128), "red").save(made, "JPEG")
    c = sound_art.Cover(song, 32)
    assert c.texture is not None  # one already made shows at once, no note first
    first = c.texture
    c.set_track(dict(song))
    assert c.texture is first  # the same album again: nothing changes
    assert sound_art.corner(32) == 4 and sound_art.corner(200) == 8
    artist = sound_art.Cover(None, 176, round_=True)
    assert artist.round and artist.texture is None


def test_a_cover_found_nowhere_is_asked_for_again_later(tmp_path, monkeypatch):
    """A server restarting answered "no cover" for a while (István's PC kept 113 such notes for good)."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop import config
    from curo_desktop.api.transport import ApiError
    from curo_desktop.music import art

    asked = []

    class T:
        def request(self, method, path, query=None):
            asked.append((path, dict(query or {})))
            raise ApiError(404, "not_found", "none")

    monkeypatch.setattr("curo_desktop.api.connect", lambda timeout=20: type("A", (), {"t": T()})())
    monkeypatch.setattr(config.Config, "paired", property(lambda self: True))
    song = {"title": "S", "artist": "A", "album": "B", "server_id": 9, "path": ""}
    assert art.cover(song, 128) is None and art.cover(song, 128) is None
    assert len(asked) == 1 and asked[0][1]["size"] == 300  # the size the server makes ahead
    none = art._cache() / f"{art.album_key(song)}.none"
    old = time.time() - art.MISSING_FOR - 10
    os.utime(none, (old, old))
    assert art.cover(song, 512) is None
    assert len(asked) == 2 and asked[1][1]["size"] == 600


def test_covers_are_small_jpegs_made_from_the_song_file(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.music import art

    from PIL import Image
    import io

    big = io.BytesIO()
    Image.new("RGB", (1400, 1400), "blue").save(big, "PNG")
    monkeypatch.setattr(art, "_embedded", lambda path: big.getvalue())
    song = {"title": "S", "artist": "A", "album": "B", "path": "/music/s.flac"}
    out = art.cover(song, 128)
    assert out.suffix == ".jpg" and Image.open(out).size == (128, 128)
    assert Image.open(art._cache() / f"{art.album_key(song)}-512.jpg").size == (512, 512)


def test_an_artist_with_their_own_picture_shows_it_everywhere(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.music import art

    a = art.artist_card("Enescu", None, [{"path": "", "server_id": 3}], version=1700)
    b = art.artist_card("Enescu", None, [{"path": "", "server_id": 3}], version=1800)
    assert art.album_key(a) != art.album_key(b)  # a new picture is a new picture, not the old one kept

    asked = []

    class T:
        def request(self, method, path, query=None):
            asked.append(path)
            return b"\xff\xd8not-really-a-jpeg"

    from curo_desktop import config

    monkeypatch.setattr("curo_desktop.api.connect", lambda timeout=20: type("A", (), {"t": T()})())
    monkeypatch.setattr(config.Config, "paired", property(lambda self: True))
    assert art.cover(b, 256) is not None
    assert asked == ["/api/v1/media/music/artists/picture"]  # their own picture first, not a song's cover


def test_the_face_is_the_most_played_song_as_on_the_web(tmp_path, monkeypatch):
    pytest.importorskip("gi")
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.gui.sound import face_card
    from curo_desktop.music.library import Library

    lib = Library(tmp_path / "m.sqlite")
    with lib.conn:
        for key, plays, added in (("a", 2, "2026-01-01"), ("b", 9, "2025-01-01"), ("c", 9, "2026-02-01")):
            lib.conn.execute("INSERT INTO tracks (key, path, title, artist, album, plays, added, server_id) VALUES (?, ?, ?, 'X', ?, ?, ?, ?)",
                             (key, f"/m/X/{key}/{key}.flac", key, key.upper(), plays, added, ord(key)))
    card = face_card(lib, "X")
    assert [c["path"] for c in card["candidates"]] == ["/m/X/c/c.flac", "/m/X/b/b.flac", "/m/X/a/a.flac"]


def test_playlists_are_deleted_with_undo_and_edited_through_the_outbox(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.music import sync

    monkeypatch.setattr(sync, "local_mode", lambda: False)
    uid = sync.new_playlist("Road", ["a.flac", "b.flac"])
    sync.change_playlist(uid, description="For the car")
    assert sync.playlists()[0]["description"] == "For the car"
    gone = sync.delete_playlist(uid)
    assert sync.playlists() == []
    sync.restore_playlist(gone)  # not sent yet: the delete never goes
    assert [p["uid"] for p in sync.playlists()] == [uid]
    assert [i["op"] for i in sync._load()] == ["new_playlist", "playlist"]
    sync.delete_playlist(uid)

    sent = []

    class Api:
        def new_playlist(self, body):
            sent.append(("new", body))

        def change_playlist(self, u, body):
            sent.append(("change", body))

        def delete_playlist(self, u):
            sent.append(("delete", u))

    assert sync.flush(Api()) == 3
    assert sent[1] == ("change", {"description": "For the car"}) and sent[2] == ("delete", uid)


def test_plays_the_server_turns_down_never_hold_back_the_rest(tmp_path, monkeypatch):
    """Eight plays without a time zone sat in István's outbox for two days, sent every two minutes."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.api.transport import ApiError
    from curo_desktop.music import sync

    monkeypatch.setattr(sync, "local_mode", lambda: False)
    sync._save([{"op": "play", "uid": "1", "path": "a.flac", "at": "bad", "seconds": 40}, {"op": "favourite", "path": "a.flac", "on": True}])
    liked = []

    class Api:
        def plays(self, body):
            raise ApiError(422, "invalid", "at must carry a time zone")

        def favourite(self, body):
            liked.append(body)

    assert sync.flush(Api()) == 2 and sync._load() == [] and liked == [{"path": "a.flac", "on": True}]
    assert json.loads(sync.refused_file().read_text())[0]["why"].startswith("at must")


def test_the_library_is_not_drawn_again_when_curo_sent_nothing_new(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.music import sync
    from curo_desktop.music.library import Library

    monkeypatch.setattr(sync, "local_mode", lambda: False)
    root = tmp_path / "Music"
    (root / "A").mkdir(parents=True)
    (root / "A" / "A - S.mp3").write_bytes(b"x")
    lib = Library(tmp_path / "m.sqlite")
    lib.scan([root])
    sync.server_file().write_text(json.dumps({"songs": [{"id": 1, "path": "A/A - S.mp3", "plays": 3}], "playlists": [], "mixes": []}))
    sync.read_curodav(lib, root)
    gen = lib.gen
    sync._save([{"op": "refresh"}])  # something waits: the answer is read again, but it is the same
    sync.read_curodav(lib, root)
    assert lib.gen == gen
