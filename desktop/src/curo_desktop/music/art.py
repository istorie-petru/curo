"""Covers and lyrics for the desktop Sound: from the song file when it is here (they are embedded, canon 8), else from Curo
(a song that only streams, an artist's picture kept on the server, a playlist's own picture: István, 2026-12-27, "genres and
playlists don't have the covers").

Covers are cut once into the cache (one per album, 512 px), so the window, the queue and GNOME's media controls (MPRIS
artUrl) all point at the same small file. Lyrics come back as lines with their time in seconds, or None for a plain text.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

from .. import paths

LRC = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\]")


MISSING_FOR = 6 * 3600  # a cover found nowhere is looked for again after six hours (a server restarting answered "none" for a while)


def _cache() -> Path:
    d = paths.cache_dir() / "covers"
    d.mkdir(parents=True, exist_ok=True)
    if not (d / ".v3").exists():
        # v3 (2026-12-30): covers kept as JPEG at their size, not PNG (642 MB for 4,866 covers on István's PC), and a "none"
        # noted during a server restart is no longer kept for good: the old cache goes, made again as covers show
        for p in d.iterdir():
            if p.suffix in (".png", ".none", ".jpg") and not p.name.startswith("playlist-"):
                p.unlink(missing_ok=True)
        (d / ".v3").touch()
    return d


def album_key(track: dict[str, Any]) -> str:
    who = track.get("albumartist") or track.get("artist") or ""
    what = track.get("album") or track.get("path") or track.get("title") or ""
    version = f"\x00{track['version']}" if track.get("version") else ""  # an artist's own picture: a new one is a new key
    return hashlib.sha1(f"{who}\x00{what}{version}".casefold().encode()).hexdigest()[:20]


def bucket_of(size: int) -> int:
    return 128 if size <= 128 else 256 if size <= 256 else 512


def cached(track: dict[str, Any], size: int) -> Path | None:
    """The cover already made at this size, without reading anything else (the window asks before it queues a cover)."""
    out = _cache() / f"{album_key(track)}-{bucket_of(size)}.jpg"
    return out if out.exists() else None


def _missing(key: str) -> bool:
    none = _cache() / f"{key}.none"
    try:
        import time

        if time.time() - none.stat().st_mtime < MISSING_FOR:
            return True
        none.unlink(missing_ok=True)
    except OSError:
        pass
    return False


def forget(track: dict[str, Any]) -> None:
    """Drops what was made for this cover (an artist's picture was changed here)."""
    key = album_key(track)
    for p in _cache().glob(key + "*"):
        p.unlink(missing_ok=True)


def _embedded(path: str) -> bytes | None:
    try:
        import mutagen

        f = mutagen.File(path)
    except Exception:  # noqa: BLE001
        return None
    if f is None:
        return None
    pics = getattr(f, "pictures", None)
    if pics:
        return pics[0].data
    tags = f.tags or {}
    for key in list(getattr(tags, "keys", lambda: [])()):
        if str(key).startswith("APIC"):
            return tags[key].data
    covr = tags.get("covr") if hasattr(tags, "get") else None
    if covr:
        return bytes(covr[0])
    return None


class _Away(Exception):
    """The server couldn't be asked now: nothing is noted as missing, so it is asked again later."""


def _from_server(path: str, query: dict[str, Any]) -> bytes | None:
    """A picture from Curo, or None when it has none (404). Raises _Away when not paired or not reachable."""
    from .. import config
    from ..api import connect
    from ..api.transport import ApiError, Unreachable

    if not config.load().paired:
        raise _Away
    try:
        got = connect(timeout=15).t.request("GET", path, query)
    except Unreachable:
        raise _Away from None
    except ApiError as e:
        if e.status == 404:
            return None
        raise _Away from None
    return got if isinstance(got, bytes) and got else None


def playlist_picture(uid: str, stamp: str) -> Path | None:
    """A playlist's own picture as set on the web, kept per version (`stamp` is when it was set)."""
    if not uid or not stamp:
        return None
    out = _cache() / f"playlist-{hashlib.sha1(f'{uid}{stamp}'.encode()).hexdigest()[:20]}.jpg"
    if out.exists():
        return out
    try:
        data = _from_server(f"/api/v1/media/music/playlists/{uid}/picture", {})
    except _Away:
        return None
    if not data:
        return None
    out.write_bytes(data)
    return out


def _save(data: bytes, out: Path, side: int) -> Path:
    """The picture fitted into `side` pixels as a JPEG (a tenth of a PNG's size, and quick to read back)."""
    import io

    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data))
        img.draft("RGB", (side, side))  # a big JPEG is decoded small: several times quicker
        img = img.convert("RGB")
        img.thumbnail((side, side))
        part = out.with_suffix(".part")
        img.save(part, "JPEG", quality=88)
        part.replace(out)
    except Exception:  # noqa: BLE001  without Pillow (or an odd picture) the bytes are written as they are
        out.write_bytes(data)
    return out


def _local(track: dict[str, Any]) -> bytes | None:
    """The picture from this computer: the artist's own picture (artist.jpg), else the song file's, else the first of the
    candidates (an artist's songs, in the order their face is picked) whose file holds one."""
    if track.get("picture"):
        try:
            return Path(track["picture"]).read_bytes()
        except OSError:
            pass
    data = _embedded(track["path"]) if track.get("path") else None
    for other in track.get("candidates") or []:
        if data:
            break
        p = other.get("path") if isinstance(other, dict) else other
        data = _embedded(p) if p else None
    return data or None


def _remote(track: dict[str, Any], side: int) -> bytes | None:
    """The picture from Curo: an artist's own picture, else the song's cover, else the first candidate that streams. The
    sizes asked are the ones the server makes ahead (300 and 600), so they come ready instead of being scaled first."""
    ask = 300 if side <= 256 else 600
    if track.get("album") == "\x00artist" and track.get("albumartist") and track.get("version"):
        data = _from_server("/api/v1/media/music/artists/picture", {"name": track["albumartist"], "size": ask, "v": track["version"]})
        if data:
            return data
    ids = [track.get("server_id")] + [o.get("server_id") for o in track.get("candidates") or [] if isinstance(o, dict)]
    for sid in [i for i in ids if i][:3]:
        data = _from_server(f"/api/v1/media/music/tracks/{sid}/cover", {"size": ask})
        if data:
            return data
    return None


def cover(track: dict[str, Any], size: int = 512, online: bool = True) -> Path | None:
    """The album's cover as a file in Sound's cache, made on first ask: 512 px for the big views, 256 for cards, 128 for rows.
    From this computer first (covers live inside the song files); a song that only streams, or an artist's picture kept on
    the server, comes from Curo. A cover found nowhere is noted for six hours; a server that can't be asked notes nothing."""
    bucket = bucket_of(size)
    key = album_key(track)
    out = _cache() / f"{key}-{bucket}.jpg"
    if out.exists():
        return out
    for bigger in (512, 256):  # made from a bigger one already here: no file is opened again
        have = _cache() / f"{key}-{bigger}.jpg"
        if bigger > bucket and have.exists():
            try:
                return _save(have.read_bytes(), out, bucket)
            except OSError:
                break
    if _missing(key):
        return None
    data = _local(track)
    if data:
        big = _save(data, _cache() / f"{key}-512.jpg", 512)
        return big if bucket == 512 else _save(big.read_bytes(), out, bucket)
    if not online:
        return None  # maybe on the server: asked when it shows
    try:
        data = _remote(track, bucket)
    except _Away:
        return None  # asked again another time
    if not data:
        (_cache() / f"{key}.none").touch()
        return None
    return _save(data, out, bucket)


def artist_card(name: str, first_path: str | None, others: list | None = None, server_id: int | None = None,
                version: int | str | None = None) -> dict[str, Any]:
    """What an artist's round picture is made from, the same rule as the web and the phone: their own picture (artist.jpg,
    set on the web or here; `version` is its time on the server), else the cover of their most played song (`others`, in
    that order), then the newest added."""
    picture = None
    if first_path:
        p = Path(first_path)
        for folder in (p.parent.parent, p.parent):
            for n in ("artist.jpg", "artist.png", "artist.jpeg"):
                if (folder / n).is_file():
                    picture = str(folder / n)
                    break
            if picture:
                break
    return {"albumartist": name, "album": "\x00artist", "path": None, "picture": picture, "candidates": others or [],
            "server_id": server_id, "version": version or (int(Path(picture).stat().st_mtime) if picture else None)}


def _put_picture(path: str, fields: dict[str, str], data: bytes | None) -> Any:
    """A picture sent to Curo as the web sends it (a form with the file); no data removes it. Raises _Away when the server
    can't be reached, ApiError when it refuses."""
    import uuid

    from .. import config
    from ..api import connect
    from ..api.transport import Unreachable

    if not config.load().paired:
        raise _Away
    edge = uuid.uuid4().hex
    parts = [f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
    if data:
        parts.append(f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="picture.jpg"\r\n'
                     'Content-Type: image/jpeg\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{edge}--\r\n".encode())
    try:
        return connect(timeout=60).t.request("PUT", path, raw=b"".join(parts),
                                             headers={"Content-Type": f"multipart/form-data; boundary={edge}"})
    except Unreachable:
        raise _Away from None


def _fitted(data: bytes | None, side: int = 1200) -> bytes | None:
    """A picture picked on this computer, made a JPEG of at most `side` pixels before it is sent (a phone photo is 10 MB)."""
    if not data:
        return None
    import io

    try:
        from PIL import Image, ImageOps

        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        img.thumbnail((side, side))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=90)
        return out.getvalue()
    except Exception:  # noqa: BLE001  the server reads it as it is
        return data


LOCAL_FACES: dict[str, str] = {}  # artists whose picture was chosen ("here-<time>") or removed ("") in this run


def keep_face(card: dict[str, Any], data: bytes | None) -> None:
    """The picture just chosen for an artist, kept as their face at once."""
    if data:
        _save(data, _cache() / f"{album_key(card)}-512.jpg", 512)


def set_artist_picture(name: str, data: bytes | None) -> bool:
    """Sends an artist's own picture to Curo, kept there as artist.jpg in their folder (which comes down with the music), so
    the web, the phone and this computer show the same face. None removes it. Answers whether it was taken; raises _Away
    when the server can't be reached."""
    from ..api.transport import ApiError

    try:
        got = _put_picture("/api/v1/media/music/artists/picture", {"name": name}, _fitted(data))
    except ApiError:
        return False
    return bool(isinstance(got, dict) and got.get("kept")) if data else True


def set_playlist_picture(uid: str, data: bytes | None) -> str | None:
    """Sends a playlist's own picture to Curo (None removes it). Answers the stamp it is kept under here ("" when removed),
    None when the server refused it; raises _Away when it can't be reached."""
    import time

    from ..api.transport import ApiError

    fitted = _fitted(data)
    try:
        _put_picture(f"/api/v1/media/music/playlists/{uid}/picture", {}, fitted)
    except ApiError:
        return None
    if not fitted:
        return ""
    stamp = "here-" + str(int(time.time()))
    out = _cache() / f"playlist-{hashlib.sha1(f'{uid}{stamp}'.encode()).hexdigest()[:20]}.jpg"
    out.write_bytes(fitted)
    return stamp


def _embedded_lyrics(path: str) -> str:
    try:
        import mutagen

        f = mutagen.File(path)
    except Exception:  # noqa: BLE001
        return ""
    if f is None or f.tags is None:
        return ""
    tags = f.tags
    for key in ("lyrics", "unsyncedlyrics", "LYRICS", "UNSYNCEDLYRICS", "\xa9lyr"):
        try:
            v = tags.get(key)
        except Exception:  # noqa: BLE001
            v = None
        if v:
            return str(v[0] if isinstance(v, list) else v)
    for key in list(getattr(tags, "keys", lambda: [])()):
        if str(key).startswith("USLT"):
            return tags[key].text
    return ""


def parse(text: str) -> tuple[list[tuple[float | None, str]], bool]:
    """Lines with their time (synced, LRC) or without (plain). Answers (lines, synced)."""
    lines: list[tuple[float | None, str]] = []
    synced = False
    for raw in text.splitlines():
        stamps = LRC.findall(raw)
        words = LRC.sub("", raw).strip()
        if stamps:
            synced = True
            for m, s in stamps:
                lines.append((int(m) * 60 + float(s), words))
        elif not re.match(r"^\[[a-z]+:.*\]$", raw.strip()):  # [ar:...] and other LRC headers are left out
            lines.append((None, raw.strip()))
    if synced:
        lines = sorted((t, w) for t, w in lines if t is not None)
    return lines, synced


_lyrics: "dict[tuple, tuple]" = {}


def lyrics(track: dict[str, Any]) -> tuple[list[tuple[float | None, str]], bool]:
    """From the song file only: the server embeds the lyrics it finds (no sidecar files), and Sound never goes online.
    Kept in memory and in Sound's cache by the file's path, size and time, so a song's lyrics are read from it once."""
    path = track.get("path") or ""
    if not path:
        return [], False
    from .. import config
    from . import sync

    if config.load().sound_latin and not sync.local_mode():  # Curo's reading in Latin letters, kept by the service
        latin = sync.latin_lyrics(sync.rel(track))
        if latin:
            return parse(latin)
    try:
        st = Path(path).stat()
    except OSError:
        return [], False
    key = (path, st.st_size, st.st_mtime_ns)
    if key in _lyrics:
        return _lyrics[key]
    d = paths.cache_dir() / "lyrics"
    kept = d / (hashlib.sha1(repr(key).encode()).hexdigest()[:24] + ".txt")
    try:
        text = kept.read_text(encoding="utf-8")
    except OSError:
        text = _embedded_lyrics(path)
        try:
            d.mkdir(parents=True, exist_ok=True)
            kept.write_text(text, encoding="utf-8")  # empty too: a song without lyrics isn't opened again for them
        except OSError:
            pass
    found = parse(text) if text else ([], False)
    if len(_lyrics) > 300:
        _lyrics.clear()
    _lyrics[key] = found
    return found


def warm(tracks: list[dict[str, Any]], stop=lambda: False) -> int:
    """Makes the covers (album cards and rows) ahead, gently, so pages show them at once. Answers how many it made."""
    made, seen = 0, set()
    for t in tracks:
        if stop():
            break
        key = album_key(t)
        if key in seen:
            continue
        seen.add(key)
        for size in (256, 128):
            if not (_cache() / f"{key}-{size}.jpg").exists():
                try:
                    if cover(t, size, online=False):  # files here only: the server's are fetched as they show
                        made += 1
                except Exception:  # noqa: BLE001  one odd file doesn't stop the rest
                    pass
    return made
