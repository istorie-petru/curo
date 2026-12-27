"""Desktop Sound: the search language, lyrics, and likes, plays and playlists kept here first and sent in order."""

import os

import pytest

os.environ.setdefault("CURO_AUDIO_SINK", "fakesink")


def test_search_language():
    pytest.importorskip("gi")  # the search lives with the window
    from curo_desktop.gui.sound import matches

    t = {"title": "Sinnerman", "artist": "Nina Simone", "albumartist": "Nina Simone", "album": "Pastel Blues",
         "year": "1965", "genre": "Jazz", "favourite": 1}
    for q in ("sinner", "artist:nina", "year:>1960", "year:1965", "is:liked", "-live", 'album:"pastel blues"', "genre:jazz"):
        assert matches(t, q), q
    for q in ("year:<1960", "-sinner", "artist:enescu", "live"):
        assert not matches(t, q), q
    assert not matches({**t, "favourite": 0}, "is:liked")


def test_lyrics_synced_and_plain():
    from curo_desktop.music.art import parse

    lines, synced = parse("[ar:Someone]\n[00:02.50]Second\n[00:00.50]First\n[01:00.00][01:30.00]Chorus")
    assert synced and lines == [(0.5, "First"), (2.5, "Second"), (60.0, "Chorus"), (90.0, "Chorus")]
    lines, synced = parse("one line\nanother")
    assert not synced and [w for _t, w in lines] == ["one line", "another"]


def test_outbox_sends_in_order_and_keeps_what_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.music import sync

    t = {"server_path": "A/B/01 Song.flac", "title": "Song"}
    sync.like(t, True)
    sync.played(t, 10)  # under 30 s: not a play
    sync.played(t, 95)
    uid = sync.new_playlist("Mine", ["A/B/01 Song.flac"])
    sync.change_playlist(uid, tracks=[])
    calls = []

    class Api:
        def plays(self, body): calls.append(("plays", len(body["plays"])))
        def favourite(self, body): calls.append(("favourite", body["path"], body["on"]))
        def new_playlist(self, body): calls.append(("new", body["name"]))
        def change_playlist(self, uid_, body): raise ConnectionError("offline")

    try:
        sync.flush(Api())
    except ConnectionError:
        pass
    assert calls == [("plays", 1), ("favourite", "A/B/01 Song.flac", True), ("new", "Mine")]
    assert sync.pending() == 1  # the change waits for next time
    assert sync.playlists()[0]["tracks"] == []  # shown as changed here already


def test_sound_reads_the_folder_and_what_waits_here_wins(tmp_path, monkeypatch):
    """Sound never goes online: the server's data comes in Music/.curodav/sound/; an unsent like or playlist wins over it."""

    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop.music import sync
    from curo_desktop.music.library import Library

    music = tmp_path / "Music"
    (music / "A" / "B").mkdir(parents=True)
    for n in ("01 One", "02 Two"):
        (music / "A" / "B" / f"{n}.flac").write_bytes(b"")
    lib = Library(tmp_path / "sound.sqlite")
    lib.scan([music])
    assert sync.read_curodav(lib, music) is False  # Curo hasn't answered yet: what's here stays

    class Api:
        def tracks(self):
            return {"items": [{"path": "A/B/01 One.flac", "genre": "Folk", "plays": 4, "gain": -3.5, "favourite": True, "title": "x"},
                              {"path": "A/B/02 Two.flac", "favourite": False}]}

        def playlists(self):
            return {"items": [{"uid": "s1", "name": "Road", "tracks": ["A/B/02 Two.flac"], "rules": None}],
                    "collections": [{"key": "on-repeat", "name": "On repeat", "tracks": ["A/B/01 One.flac"]}]}

    assert sync.pull(Api(), every=0) and not sync.pull(Api(), every=0)  # kept; asked again, nothing changed
    two = {"path": str(music / "A" / "B" / "02 Two.flac"), "server_path": "A/B/02 Two.flac"}
    sync.like(two, True)  # made here, not sent yet
    mine = sync.new_playlist("Mine", ["A/B/01 One.flac"])
    assert sync.read_curodav(lib, music)
    one = lib.by_rel(["A/B/01 One.flac"])[0]
    assert (one["genre"], one["plays"], one["gain"], one["favourite"]) == ("Folk", 4, -3.5, 1)
    assert lib.by_rel(["A/B/02 Two.flac"])[0]["favourite"] == 1  # the outbox wins until Curo's answer has it
    assert [p["name"] for p in sync.playlists()] == ["Road", "Mine"] and sync.playlists()[1]["uid"] == mine
    assert sync.mixes()[0]["name"] == "On repeat"


def test_a_picked_folder_is_only_read_and_nothing_made_there_is_sent(tmp_path, monkeypatch):
    """István's own library, picked in Sound's Settings: nothing is written into it, and likes stay on this computer."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop import config
    from curo_desktop.music import sync
    from curo_desktop.music.library import Library

    own = tmp_path / "Own"
    (own / "X").mkdir(parents=True)
    (own / "X" / "a.flac").write_bytes(b"")
    before = sorted(p.relative_to(own) for p in own.rglob("*"))
    cfg = config.load()
    cfg.sound_folder = str(own)
    config.save(cfg)
    assert sync.local_mode() and sync.music_root() == own
    lib = Library(tmp_path / "home" / "sound.sqlite")
    lib.scan([own])
    assert sync.read_curodav(lib, own) is False and sync.mixes() == []
    t = lib.tracks()[0]
    sync.like(t, True)
    sync.played(t, 60)
    sync.new_playlist("Mine", [sync.rel(t)])
    assert sync.pending() == 0  # the service has nothing to send
    assert [p["name"] for p in sync.playlists()] == ["Mine"]
    assert sorted(p.relative_to(own) for p in own.rglob("*")) == before  # nothing made in the picked folder
    cfg.sound_folder = ""
    config.save(cfg)
    assert not sync.local_mode() and sync.playlists() == []  # the synced folder's playlists are apart


def test_shuffle_keeps_the_song_playing_and_repeat_goes_round(monkeypatch):
    from curo_desktop.music import player as P

    class Quiet:
        def __init__(self, *_a): pass
        def load(self, *_a): pass
        def stop(self): pass
        def pause(self, _p): pass
        def seek(self, _s): pass
        def position(self): return (0.0, 0.0)
        def set_volume(self, _v): pass
        def close(self): pass

    monkeypatch.setattr(P, "_Gst", Quiet)
    monkeypatch.setattr(P, "_uri", lambda t, s: ("file://" + t["path"], False))
    p = P.Player()
    songs = [{"path": f"/m/{i}.flac", "title": str(i)} for i in range(20)]
    p.play(songs, 3)
    p.set_shuffle(True)
    assert p.current is songs[3] and p.queue[:4] == songs[:4] and sorted(p.queue, key=lambda t: int(t["title"])) == songs
    p.next()
    p.set_shuffle(False)
    assert p.queue == songs and p.current is not None  # the order comes back, from the same song
    p.jump(19)
    p.set_repeat("all")
    p.next()
    assert p.index == 0
    p.set_repeat("one")
    p._ended()
    assert p.index == 0


def test_untagged_files_read_from_their_names_and_folders():
    from pathlib import Path

    from curo_desktop.music.library import from_name

    blank = lambda: {"title": "", "artist": "", "album": "", "track": 0}  # noqa: E731
    got = from_name(Path("/m/Band/Singles/00 - Band - Placeholder Song.flac"), blank())
    assert (got["title"], got["artist"], got["album"]) == ("Placeholder Song", "Band", "Singles")
    got = from_name(Path("/m/Other/Live (2001)/A Song - Mono Version.flac"), blank())
    assert (got["title"], got["artist"], got["album"]) == ("A Song - Mono Version", "Other", "Live")
    tagged = {"title": "Kept", "artist": "Tagged", "album": "", "track": 0}
    assert from_name(Path("/m/x/y/01 - a - b.flac"), tagged)["title"] == "Kept"  # tags win


def test_another_folder_shows_curodavs_playlists_greyed_where_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop import config
    from curo_desktop.music import sync
    from curo_desktop.music.library import Library

    own = tmp_path / "Own"
    (own / "A" / "B").mkdir(parents=True)
    (own / "A" / "B" / "01 One.flac").write_bytes(b"")
    cfg = config.load()
    cfg.sound_folder = str(own)
    config.save(cfg)

    class Api:
        def tracks(self):
            return {"items": [{"path": "A/B/01 One.flac", "favourite": True}]}

        def playlists(self):
            return {"items": [{"uid": "s1", "name": "Road", "tracks": ["A/B/01 One.flac", "C/D/02 Gone.flac"]}],
                    "collections": [{"key": "daily-1", "name": "Daily Mix 1", "tracks": ["A/B/01 One.flac"]}]}

    sync.pull(Api(), every=0)
    lib = Library(tmp_path / "home" / "sound.sqlite")
    lib.scan([own])
    assert sync.read_curodav(lib, own)
    road = sync.playlists()[0]
    assert road["name"] == "Road" and road["curodav"] and sync.mixes()[0]["name"] == "Daily Mix 1"
    got = lib.by_rel(road["tracks"], missing=True)
    assert [bool(t.get("missing")) for t in got] == [False, True] and got[1]["title"] == "02 Gone"
    assert lib.tracks()[0]["favourite"] == 0  # Curo's likes are for the synced Music, not this folder
    sync.new_playlist("Mine", ["A/B/01 One.flac"])
    assert [p["name"] for p in sync.playlists()] == ["Road", "Mine"]
    assert [p["name"] for p in sync._lists(sync.playlists_file())] == ["Mine"]  # Curo's never kept as this folder's
    assert sync.pending() == 0


def test_latin_readings_kept_by_the_service_and_swapped_in_by_sound(tmp_path, monkeypatch):
    """Curo's readings in Latin letters: names kept with the songs, lyrics a few each round; Sound shows them only while
    its setting is on, and the file's own names come back when it is off (and are still found by search)."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop import config
    from curo_desktop.music import art, sync
    from curo_desktop.music.library import Library

    music = tmp_path / "Music"
    (music / "A" / "B").mkdir(parents=True)
    (music / "A" / "B" / "01 - Мир.flac").write_bytes(b"")
    lib = Library(tmp_path / "sound.sqlite")
    lib.scan([music])
    asked = []

    class Api:
        def tracks(self):
            return {"items": [{"id": 7, "path": "A/B/01 - Мир.flac", "title": "Mir", "original": {"title": "Мир"}}]}

        def playlists(self):
            return {"items": [], "collections": []}

        def lyrics(self, track_id):
            asked.append(track_id)
            return {"synced": "[00:01.00]First line\n[00:03.00]Second line", "plain": "", "original": {"synced": "x", "plain": ""}}

    monkeypatch.setattr(sync, "music_root", lambda: music)
    assert sync.pull(Api(), every=0)
    assert sync.fetch_latin_lyrics(Api()) == 1 and sync.fetch_latin_lyrics(Api()) == 0 and asked == ["7"]  # asked once
    sync.read_curodav(lib, music)
    assert lib.tracks()[0]["title"] == "Мир"  # off by default: the file's own name

    cfg = config.load()
    cfg.sound_latin = True
    config.save(cfg)
    sync.read_curodav(lib, music)
    song = lib.tracks()[0]
    assert song["title"] == "Mir" and lib.tracks("Мир")  # the reading shows; the original is still found
    assert art.lyrics(song) == ([(1.0, "First line"), (3.0, "Second line")], True)

    cfg.sound_latin = False
    config.save(cfg)
    sync.read_curodav(lib, music)
    assert lib.tracks()[0]["title"] == "Мир"


def test_crossfade_only_between_songs_that_dont_run_into_each_other():
    pytest.importorskip("gi")  # the player is GStreamer's
    from curo_desktop.music.player import Player

    p = Player()
    a1 = {"album": "One", "artist": "A", "track": 1}
    a2 = {"album": "One", "artist": "A", "track": 2}
    b1 = {"album": "Two", "artist": "B", "track": 1}
    p.queue, p.index = [a1, a2, b1, a1], 0
    assert not p._fades_into(1)  # off by default
    p.crossfade = 4
    assert not p._fades_into(1)  # the next track of the same album runs into it
    p.index = 1
    assert p._fades_into(2)
    p.repeat = "one"
    assert not p._fades_into(1)
    p.close()


def test_a_song_gone_from_the_disk_is_skipped_and_a_queue_of_none_stops(monkeypatch, tmp_path):
    """The 2026-12-25 audit: a deleted song reached by itself raised in the engine's thread, so playback stopped for good."""
    from curo_desktop.music import player as P

    loaded = []

    class Quiet:
        def __init__(self, *_a): pass
        def load(self, uri, _t): loaded.append(uri)
        def stop(self): loaded.append("stop")
        def pause(self, _p): pass
        def seek(self, _s): pass
        def position(self): return (0.0, 0.0)
        def set_volume(self, _v): pass
        def close(self): pass

    monkeypatch.setattr(P, "_Gst", Quiet)
    here = tmp_path / "here.ogg"
    here.write_bytes(b"x")
    song = lambda name, real: {"path": str(here if real else tmp_path / name), "title": name}  # noqa: E731
    p = P.Player()
    try:
        p.play([song("gone", False), song("here", True)], 0)
        raise AssertionError("a clicked song that is gone says so")
    except P.PlayerError:
        pass
    p.play([song("a", True), song("gone", False), song("b", True)], 0)
    p._ended()
    assert p.current["title"] == "b", "the gone one is skipped"
    p.set_repeat("all")
    p.queue = [song("x", False), song("y", False)]
    p.index = 0
    loaded.clear()
    p.next()
    assert p.current is None and loaded == ["stop"], "nothing playable: it stops instead of going round"


def test_moving_picked_songs_in_a_playlist(monkeypatch):
    """Audit 6.7/6.8: several picked songs, apart from each other, moved up, down, to the top and the end; the same song
    twice stays twice."""
    pytest.importorskip("gi")
    try:
        from curo_desktop.gui import sound as SND
    except (ImportError, ValueError):
        pytest.skip("no GTK 4")
    from curo_desktop.music import sync

    saved = {}
    monkeypatch.setattr(sync, "playlists", lambda: [{"uid": "p", "tracks": saved.get("t", list("abcdeb"))}])
    monkeypatch.setattr(sync, "change_playlist", lambda uid, tracks: saved.update(t=tracks))

    class Me:
        app = type("A", (), {"kick_sync": lambda self: None})()
        picked_after = None

        def playlist_changed(self, uid, picked=None):
            self.picked_after = picked

    me = Me()
    move = lambda idx, target: SND.SoundWindow.move_in_playlist(me, "p", idx, target, keep_picked=True)  # noqa: E731
    move([1, 3], 5)
    assert saved["t"] == list("acebdb") and me.picked_after == [3, 4]
    move([3, 4], 0)
    assert saved["t"] == list("bdaceb") and me.picked_after == [0, 1]
    move([0], 6)
    assert saved["t"] == list("daceb" + "b") and saved["t"].count("b") == 2
    before = list(saved["t"])
    move([9], 0)
    assert saved["t"] == before, "an index past the end changes nothing"


def test_a_song_edit_goes_to_the_server_never_into_the_music_folder(tmp_path, monkeypatch):
    """SD-8: Sound sends the edit; Curo writes the file; the Music folder here only receives it."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    import json

    from curo_desktop.api import ApiError, Unreachable
    from curo_desktop.music import sync

    music = tmp_path / "Music"
    (music / "A" / "B").mkdir(parents=True)
    song = music / "A" / "B" / "01 Song.flac"
    song.write_bytes(b"fLaC lorem")
    before = song.stat().st_mtime_ns
    monkeypatch.setattr(sync, "music_root", lambda: music)
    sync.server_file().parent.mkdir(parents=True, exist_ok=True)
    sync.server_file().write_text(json.dumps({"songs": [{"id": 7, "path": "A/B/01 Song.flac"}]}))
    t = {"path": str(song), "title": "Song"}
    assert sync.server_id("A/B/01 Song.flac") == 7
    assert sync.edit_song(t, {"title": "Lorem", "artists": ["Ipsum", "Dolor"], "nonsense": 1})
    assert sync.pending() == 1

    class Down:
        class t:
            @staticmethod
            def request(*a, **k):
                raise Unreachable("down")

    with pytest.raises(Unreachable):
        sync.flush(Down())
    assert sync.pending() == 1, "offline: the edit waits"
    sent = []

    class Up:
        class t:
            @staticmethod
            def request(method, path, query, body=None):
                sent.append((method, path, body))

    sync.flush(Up())
    assert sent == [("POST", "/api/v1/media/music/care/songs/7", {"title": "Lorem", "artists": ["Ipsum", "Dolor"]})]
    assert sync.pending() == 0 and song.stat().st_mtime_ns == before and song.read_bytes() == b"fLaC lorem"

    sync.edit_song(t, {"tracknumber": "x"})
    sync.like({"server_path": "A/B/01 Song.flac"}, True)

    class Refuses:
        class t:
            @staticmethod
            def request(method, path, query, body=None):
                raise ApiError(422, "invalid", "A track or disc number is a whole number")

        def favourite(self, body):
            sent.append(("like", body["path"]))

    sync.flush(Refuses())
    assert sync.pending() == 0 and sent[-1] == ("like", "A/B/01 Song.flac"), "a refused edit never blocks what follows"
    assert json.loads(sync.refused_file().read_text())[0]["fields"] == ["tracknumber"]


def test_song_edits_stay_off_for_another_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop.music import sync

    monkeypatch.setattr(sync, "local_mode", lambda: True)
    assert not sync.edit_song({"server_path": "A/B/01 Song.flac"}, {"title": "Lorem"}) and sync.pending() == 0


def test_the_details_window_sends_only_what_changed(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    gi = pytest.importorskip("gi")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib

    from curo_desktop.gui import sound_details as D
    from curo_desktop.music import sync

    Adw.init()
    have = {"path": "A/B/01 Song.flac", "tags": {"title": "Song", "album": "Lorem", "tracknumber": "1"}, "artists": ["Ipsum"],
            "lyrics": "", "cover": False, "id": 7}
    monkeypatch.setattr(sync, "song_details", lambda api, track: have)
    got = []
    monkeypatch.setattr(sync, "edit_song", lambda track, changes: got.append(changes) or True)
    d = D.SongDetails({"server_path": "A/B/01 Song.flac", "title": "Song"}, api_factory=lambda: None)
    ctx = GLib.MainContext.default()
    for _ in range(200):
        ctx.iteration(False)
        if d.stack.get_visible_child_name() == "form":
            break
        import time
        time.sleep(0.01)
    assert d.rows["album"].get_visible() and not d.rows["language"].get_visible(), "only filled details show"
    assert not d.save_button.get_sensitive()
    d.rows["title"].set_text("Lorem title")
    d.rows["tracknumber"].set_text("x")
    assert not d.save_button.get_sensitive(), "a track number is a whole number"
    d.rows["tracknumber"].set_text("2")
    d.reveal("genre")
    d.rows["genre"].set_text("Jazz, Blues")
    d.save()
    assert got == [{"title": "Lorem title", "tracknumber": "2", "genre": "Jazz; Blues"}]


def test_a_song_only_on_the_server_shows_and_streams_the_original(tmp_path, monkeypatch):
    """István, 2026-12-27: the Music app should stream from the server, with the local volume as the fallback."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop.music import sync
    from curo_desktop.music.library import Library
    from curo_desktop.music.player import _uri

    music = tmp_path / "Music"
    (music / "A").mkdir(parents=True)
    (music / "A" / "01 Here.flac").write_bytes(b"")
    lib = Library(tmp_path / "sound.sqlite")
    lib.scan([music])

    class Api:
        def tracks(self):
            return {"items": [{"id": 7, "path": "A/01 Here.flac", "title": "Here"},
                              {"id": 8, "path": "B/02 Away.flac", "title": "Away", "artist": "Someone", "album": "Far", "duration": 200}]}

        def playlists(self):
            return {"items": [], "collections": []}

    assert sync.pull(Api(), every=0) and sync.read_curodav(lib, music)
    rows = {r["title"]: r for r in lib.tracks()}
    assert rows["Away"]["path"] == "" and rows["Away"]["artist"] == "Someone" and rows["Away"]["duration"] == 200
    assert _uri(rows["Away"], "https://curo.example") == ("https://curo.example/api/v1/media/music/tracks/8/stream", True)
    here = next(r for r in lib.tracks() if r["path"])
    assert _uri(here, "https://curo.example")[1] is False  # on this computer: played from here, not streamed


def test_a_song_that_only_streams_takes_its_cover_from_curo(tmp_path, monkeypatch):
    """István, 2026-12-27: genres and playlists showed made art only; their songs aren't on this computer."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path))
    from curo_desktop import config
    from curo_desktop.api.transport import ApiError, Unreachable
    from curo_desktop.music import art

    asked = []

    class T:
        def request(self, method, path, query=None):
            asked.append(path)
            if self.down:
                raise Unreachable("down")
            if path.endswith("/7/cover"):
                return b"\x89PNG-not-really"
            raise ApiError(404, "not_found", "none")

    t = T()
    t.down = True
    monkeypatch.setattr("curo_desktop.api.connect", lambda timeout=20: type("A", (), {"t": t})())
    monkeypatch.setattr(config.Config, "paired", property(lambda self: True))
    song = {"title": "S", "artist": "A", "album": "B", "server_id": 7, "path": ""}
    assert art.cover(song, 128) is None  # away: not noted as missing
    t.down = False
    assert art.cover(song, 512).read_bytes().startswith(b"\x89PNG")
    assert art.cover({**song, "album": "C", "server_id": 8}, 512) is None
    assert art.cover({**song, "album": "C", "server_id": 8}, 512) is None
    assert asked.count("/api/v1/media/music/tracks/8/cover") == 1  # a song with none isn't asked again
    assert art.cover({**song, "album": "D"}, 512, online=False) is None and "/api/v1/media/music/tracks/7/cover" in asked
