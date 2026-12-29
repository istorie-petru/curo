"""Sound's songs come from the Music folder; everything else comes from Curo, through the background service.

István, 2026-12-24 14:45 (replacing 13:58): the songs, their covers and lyrics are the local Music files, which Sound only
reads. Likes, playlists, mixes, the daily mix and tops are Curo's: the service asks the server for them (`pull`, the
same answer the web's Sound shows) and keeps the answer in Curo's own data folder, so Sound shows it at once and offline
too, and it tells Sound when it changed (Changed "sound" on its bus). A like, a play or a playlist change made here goes
into a small outbox that the service sends (`flush`); until the server's next answer has it, what waits in the outbox wins.

A song is named by its path inside the music folder ("Artist/Album/01 Title.flac"), the same here and on the server. With
another folder picked in Settings, the playlists and mixes still show, songs not found there greyed out, and what Sound
changes stays on this computer.
"""

from __future__ import annotations

import json
import secrets
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config, paths

_lock = threading.Lock()


def _file() -> Path:
    return paths.data_dir() / "sound-outbox.json"


def local_mode() -> bool:
    """A folder picked in Sound's Settings that isn't the synced Music folder: what Sound changes then stays on this
    computer (its own queue and playlists) and is never sent, since the server doesn't know those songs."""
    from .. import config
    picked = config.load().sound_folder
    return bool(picked) and Path(picked).expanduser() != synced_music()


def local_file() -> Path:
    return paths.data_dir() / "sound-local.json"  # likes, plays and playlist changes made in local mode: never sent


def playlists_file() -> Path:
    return paths.data_dir() / ("sound-playlists-local.json" if local_mode() else "sound-playlists.json")


def mixes_file() -> Path:
    return paths.data_dir() / "sound-mixes.json"


def server_file() -> Path:
    return paths.data_dir() / "sound-curodav.json"  # the server's last answer, kept by the service


SONG_FIELDS = ("id", "path", "favourite", "plays", "genre", "gain", "added_at",
               # the names too, so a song that isn't on this computer shows and streams (István, 2026-12-27)
               "title", "artist", "albumartist", "album", "track", "disc", "date", "duration")


_asked: list = []


def synced_music() -> Path:
    """Where Curo keeps the synced Music folder: Sound doesn't know it, it asks. The running service answers (its
    Folders()); without it, Curo's own folder settings (folders.json) say."""
    import time

    from ..files import folders

    if _asked and time.monotonic() - _asked[0] < 30:  # asked often (every like, every playlist page): once in a while is enough
        return _asked[1]
    found = folders.local_path("music")
    try:
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        got = bus.call_sync("org.curo.Service", "/org/curo/Service", "org.curo.Service", "Folders", None,
                            GLib.VariantType.new("(s)"), Gio.DBusCallFlags.NO_AUTO_START, 1500, None)
        for f in json.loads(got.unpack()[0]):
            if f.get("kind") == "music" and f.get("path"):
                found = Path(f["path"])
    except Exception:  # noqa: BLE001  no service running (or an older one): Curo's settings file
        pass
    _asked[:] = [time.monotonic(), found]
    return found


def music_root() -> Path:
    """The folder Sound plays: one picked in Sound's Settings, else the synced Music folder Curo keeps."""
    from .. import config

    picked = config.load().sound_folder
    return Path(picked).expanduser() if picked else synced_music()


def rel(track: dict[str, Any]) -> str:
    """The song's path as the server knows it ("Artist/Album/01 Title.flac"), or "" when it can't be told."""
    if track.get("server_path"):
        return track["server_path"]
    if track.get("path"):
        try:
            return Path(track["path"]).relative_to(music_root()).as_posix()
        except ValueError:
            return ""
    return ""


def _load() -> list[dict[str, Any]]:
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return []


def _save(items: list[dict[str, Any]]) -> None:
    tmp = _file().with_suffix(".tmp")
    tmp.write_text(json.dumps(items))
    tmp.replace(_file())


def add(op: str, **body: Any) -> None:
    if local_mode():
        with _lock:
            try:
                kept = json.loads(local_file().read_text())
            except (OSError, ValueError):
                kept = []
            kept.append({"op": op, **body})
            local_file().write_text(json.dumps(kept))
        return
    with _lock:
        items = _load()
        items.append({"op": op, **body})
        _save(items)


def pending() -> int:
    return len(_load())


def like(track: dict[str, Any], on: bool) -> None:
    path = rel(track)
    if path:
        add("favourite", path=path, on=on)


def played(track: dict[str, Any], seconds: float) -> None:
    path = rel(track)
    if path and seconds >= 30:  # as the web counts a play
        add("play", uid=secrets.token_hex(8), path=path, at=_aware(datetime.now()), seconds=int(seconds))


def _aware(when: datetime | str) -> str:
    """A moment with this computer's time zone, as the server asks. Plays kept before that rule carry none: they were made
    here, in this zone, so it is added (otherwise one of them would hold back every play after it)."""
    if isinstance(when, str):
        try:
            when = datetime.fromisoformat(when.replace("Z", "+00:00"))
        except ValueError:
            return when
    if when.tzinfo is None:
        when = when.astimezone()
    return when.isoformat(timespec="seconds")


def _lists(f: Path) -> list[dict[str, Any]]:
    try:
        return list(json.loads(f.read_text()))
    except (OSError, ValueError, TypeError):
        return []


def playlists() -> list[dict[str, Any]]:
    """Curo's playlists; with another folder picked, Curo's (to look at) and then the ones made for that folder."""
    if not local_mode():
        return _lists(playlists_file())
    return [{**p, "curodav": True} for p in _lists(paths.data_dir() / "sound-playlists.json")] + _lists(playlists_file())


def save_playlists(items: list[dict[str, Any]]) -> None:
    items = [p for p in items if not p.get("curodav")]  # Curo's own, shown with another folder: never kept here
    playlists_file().write_text(json.dumps(items))


def change_playlist(uid: str, tracks: list[str] | None = None, name: str | None = None) -> None:
    """Changed here at once (the sidebar and its page show it), sent with the next flush."""
    items = playlists()
    for p in items:
        if p["uid"] == uid:
            if tracks is not None:
                p["tracks"] = tracks
            if name is not None:
                p["name"] = name
            body = {k: v for k, v in (("tracks", p["tracks"] if tracks is not None else None), ("name", name)) if v is not None}
            add("playlist", uid=uid, **body)
            break
    save_playlists(items)


def new_playlist(name: str, tracks: list[str]) -> str:
    uid = secrets.token_hex(8)
    items = playlists()
    items.append({"uid": uid, "name": name, "description": "", "rules": None, "picture": "", "tracks": tracks})
    save_playlists(items)
    add("new_playlist", uid=uid, name=name, tracks=tracks)
    return uid


def flush(api) -> int:
    """Sends what waits, in order; stops at the first thing the server can't take now (offline) and keeps the rest."""
    with _lock:
        items = _load()
    sent = 0
    plays = [i for i in items if i["op"] == "play"]
    rest = [i for i in items if i["op"] != "play"]
    try:
        if plays:
            api.plays(body={"plays": [{k: (_aware(v) if k == "at" and v else v) for k, v in p.items() if k != "op"}
                                      for p in plays[:1000]]})
            sent += len(plays[:1000])
            plays = plays[1000:]
        while rest:
            i = rest[0]
            if i["op"] == "favourite":
                api.favourite(body={"path": i["path"], "on": i["on"]})
            elif i["op"] == "new_playlist":
                api.new_playlist(body={"uid": i["uid"], "name": i["name"], "tracks": i["tracks"]})
            elif i["op"] == "playlist":
                api.change_playlist(i["uid"], body={k: v for k, v in i.items() if k in ("tracks", "name")})
            elif i["op"] == "song":
                _send_song(api, i)
            rest.pop(0)
            sent += 1
    finally:
        with _lock:  # what was added while sending stays too
            now = _load()
            _save(plays + rest + now[len(items):])
    return sent


SONG_EDITS = ("title", "artists", "album", "albumartist", "tracknumber", "discnumber", "date", "genre", "releasecountry", "language",
              "lyrics", "cover")


def server_id(path: str) -> int | None:
    """The server's id of a song (by its path in the music folder), from the service's kept answer."""
    try:
        got = json.loads(server_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return next((t.get("id") for t in got.get("songs") or [] if isinstance(t, dict) and t.get("path") == path), None)


def edit_song(track: dict[str, Any], changes: dict[str, Any]) -> bool:
    """A song's details changed in Sound (SD-8): the edit goes to Curo, which writes them into the song file; the
    read-only Music folder here then receives the file. Sound never writes into the Music folder itself. Waits in the outbox
    until the server answers; answers False when it can't be sent at all (another folder picked, or a song the server
    doesn't have)."""
    path = rel(track)
    body = {k: v for k, v in changes.items() if k in SONG_EDITS}
    if local_mode() or not path or not body:
        return False
    add("song", path=path, id=server_id(path), changes=body)
    return True


def refused_file() -> Path:
    return paths.data_dir() / "sound-refused.json"


def _send_song(api, item: dict[str, Any]) -> None:
    """One waiting song edit. Offline raises (the outbox keeps it); one the server turns down (a wrong number, a song it no
    longer has) is set aside in sound-refused.json so it never blocks what waits after it."""
    from ..api import ApiError, AuthError, Unreachable

    track = item.get("id") or server_id(item.get("path") or "")
    if track is None:
        _refuse(item, "The server doesn't have this song")
        return
    try:
        api.t.request("POST", f"/api/v1/media/music/care/songs/{track}", {}, body=item.get("changes") or {})
    except (Unreachable, AuthError, OSError):
        raise
    except ApiError as exc:
        if exc.status in (401, 403) or exc.status >= 500:
            raise
        _refuse(item, str(exc))


def _refuse(item: dict[str, Any], why: str) -> None:
    try:
        kept = json.loads(refused_file().read_text())
    except (OSError, ValueError):
        kept = []
    kept.append({**{k: v for k, v in item.items() if k != "changes"}, "fields": sorted((item.get("changes") or {}).keys()),
                 "why": why[:200], "at": datetime.now().isoformat(timespec="seconds")})
    refused_file().write_text(json.dumps(kept[-50:]))


def song_details(api, track: dict[str, Any]) -> dict[str, Any] | None:
    """What the song file holds now, as the server reads it (tags, artists, genres, lyrics, whether it has a cover)."""
    path = rel(track)
    sid = server_id(path) if path else None
    if sid is None:
        return None
    have = api.t.request("GET", f"/api/v1/media/music/care/songs/{sid}", {})
    words = api.t.request("GET", f"/api/v1/media/music/care/lyrics/{sid}", {})
    if not isinstance(have, dict):
        return None
    have["lyrics"] = (words or {}).get("synced") or (words or {}).get("plain") or "" if isinstance(words, dict) else ""
    have["id"] = sid
    return have


_pulled = [0.0]


def pull(api, every: float = 300) -> bool:
    """The service asks Curo for what Sound shows besides the songs (likes, plays, playlists, mixes, daily, tops) and
    keeps it. At most every five minutes, or at once after something was sent. Answers whether it changed."""
    import time

    if time.monotonic() - _pulled[0] < every:
        return False
    _pulled[0] = time.monotonic()
    songs, lists = api.tracks(), api.playlists()  # the songs' marks; the playlists with the mixes, daily and tops
    if not isinstance(songs, dict) or not isinstance(lists, dict):
        return False
    slim = {"songs": [_slim(t) for t in songs.get("items") or [] if isinstance(t, dict) and t.get("path")],
            "playlists": lists.get("items") or [], "mixes": lists.get("collections") or []}
    text = json.dumps(slim, ensure_ascii=False, sort_keys=True)
    f = server_file()
    try:
        if f.read_text(encoding="utf-8") == text:
            return False
    except OSError:
        pass
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(f)
    return True


def _slim(t: dict[str, Any]) -> dict[str, Any]:
    """What Sound keeps of a song: its marks, and Curo's reading of its names in Latin letters when there is one (the
    answer has it in place, the file's names under "original"; or under "latin" when the web's setting is off)."""
    out = {k: t.get(k) for k in SONG_FIELDS}
    names = ("title", "artist", "album", "albumartist")
    if isinstance(t.get("original"), dict):
        latin = {k: t.get(k) for k in names if k in t["original"] and t.get(k)}
    else:
        latin = {k: v for k, v in (t.get("latin") or {}).items() if k in names and v}
    if latin:
        out["latin"], out["id"] = latin, t.get("id")
    return out


def latin_dir() -> Path:
    return paths.data_dir() / "sound-latin"


def _latin_file(rel_path: str) -> Path:
    import hashlib

    return latin_dir() / (hashlib.sha1(rel_path.encode()).hexdigest()[:24] + ".json")


def fetch_latin_lyrics(api, limit: int = 40) -> int:
    """The service keeps Curo's lyrics in Latin letters for the songs whose names have a reading, a few each round, so
    Sound shows them offline. Answers how many it kept."""
    try:
        got = json.loads(server_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    done = 0
    for t in got.get("songs") or []:
        if done >= limit:
            break
        if not t.get("latin") or t.get("id") is None or _latin_file(t["path"]).exists():
            continue
        answer = api.lyrics(str(t["id"]))
        kept = {}
        if isinstance(answer, dict) and isinstance(answer.get("original"), dict):  # a reading was made: the words in place
            kept = {"synced": answer.get("synced") or "", "plain": answer.get("plain") or ""}
        latin_dir().mkdir(parents=True, exist_ok=True)
        f = _latin_file(t["path"])
        f.with_suffix(".tmp").write_text(json.dumps(kept, ensure_ascii=False), encoding="utf-8")
        f.with_suffix(".tmp").replace(f)  # an empty one too: asked once
        done += 1
    return done


def latin_lyrics(rel_path: str) -> str:
    """Kept lyrics in Latin letters for a song (synced if there are), or ""."""
    try:
        got = json.loads(_latin_file(rel_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return got.get("synced") or got.get("plain") or ""


def stamp() -> str:
    """Changes when the kept answer does: the service's bus tells Sound by it."""
    try:
        st = server_file().stat()
        return f"{st.st_mtime_ns}:{st.st_size}"
    except OSError:
        return ""


_read_marks: dict[int, tuple] = {}


def _latin_on() -> bool:
    return bool(getattr(config.load(), "sound_latin", False))


def mixes() -> list[dict[str, Any]]:
    try:
        return json.loads(mixes_file().read_text())
    except (OSError, ValueError):
        return []


def read_curodav(lib, root: Path | None) -> bool:
    """Folds Curo's kept answer into the library: details, likes, playlists and mixes. Answers whether there was one.
    What waits in the outbox wins over it, the server not having it yet. With another folder picked, its playlists and
    mixes still show; its likes don't (what's liked there stays on this computer)."""
    if root is None:
        return False
    f = server_file()
    try:
        st = f.stat()
    except OSError:
        return False
    mark = (str(root), st.st_mtime_ns, st.st_size, pending(), local_mode(), getattr(lib, "gen", 0), _latin_on())
    if _read_marks.get(id(lib)) == mark:
        return True  # nothing new from Curo and nothing waiting: the library already has it
    try:
        got = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    root = Path(root)
    lib.name_paths(root)
    waiting = _load()
    songs = [t for t in got.get("songs") or [] if isinstance(t, dict) and t.get("path")]
    if not local_mode():
        if hasattr(lib, "merge_server"):
            lib.merge_server(songs, root)  # the server's other songs, played as streams (the original file, never re-encoded)
        lib.apply_details(root, songs)
        if hasattr(lib, "apply_latin"):
            lib.apply_latin(root, {t["path"]: t["latin"] for t in songs if t.get("latin")}, _latin_on())
        liked = {t["path"] for t in songs if t.get("favourite")}
        for i in waiting:
            if i["op"] == "favourite":
                (liked.add if i["on"] else liked.discard)(i["path"])
        lib.set_likes(root, liked)
        sent = {i.get("uid") for i in waiting if i["op"] in ("new_playlist", "playlist")}
        here = {p["uid"]: p for p in playlists()}
        save_playlists([p for p in got.get("playlists") or [] if p.get("uid") not in sent] + [here[u] for u in here if u in sent])
    else:  # the server's playlists, beside the ones made for this folder
        server_lists = paths.data_dir() / "sound-playlists.json"
        server_lists.write_text(json.dumps(got.get("playlists") or []))
    mixes_file().write_text(json.dumps(got.get("mixes") or []))
    if hasattr(lib, "bump"):
        lib.bump()
    _read_marks[id(lib)] = (str(root), st.st_mtime_ns, st.st_size, pending(), local_mode(), getattr(lib, "gen", 0), _latin_on())
    return True
