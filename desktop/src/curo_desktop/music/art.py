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


def _cache() -> Path:
    d = paths.cache_dir() / "covers"
    d.mkdir(parents=True, exist_ok=True)
    if not (d / ".v2").exists():  # before Curo's covers were asked for, a song that only streams was noted as having none
        for p in d.glob("*.none"):
            p.unlink(missing_ok=True)
        (d / ".v2").touch()
    return d


def album_key(track: dict[str, Any]) -> str:
    who = track.get("albumartist") or track.get("artist") or ""
    what = track.get("album") or track.get("path") or track.get("title") or ""
    return hashlib.sha1(f"{who}\x00{what}".casefold().encode()).hexdigest()[:20]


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


def cover(track: dict[str, Any], size: int = 512, online: bool = True) -> Path | None:
    """The album's cover, from the song file (covers live inside the files), as a file in Sound's cache made on first ask:
    512 px for the big views, 256 for album cards, 128 for rows (made from the big one, so the file is opened once)."""
    bucket = 128 if size <= 128 else 256 if size <= 256 else 512
    out = _cache() / f"{album_key(track)}-{bucket}.png"
    if out.exists():
        return out
    big = _cache() / f"{album_key(track)}-512.png"
    none = _cache() / f"{album_key(track)}.none"
    if none.exists():
        return None
    try:
        from PIL import Image
    except ImportError:
        Image = None  # noqa: N806
    if not big.exists():
        data = None
        if track.get("picture"):  # an artist's own picture (artist.jpg in the artist's folder)
            try:
                data = Path(track["picture"]).read_bytes()
            except OSError:
                data = None
        if data is None:
            data = _embedded(track["path"]) if track.get("path") else None
        for other in track.get("candidates") or []:  # an artist: the first of their albums that has a cover
            if data is not None:
                break
            data = _embedded(other)
        if not data and online:  # not in a file here: Curo's (a streamed song, an artist picture kept on the server)
            try:
                if track.get("album") == "\x00artist" and track.get("albumartist"):
                    data = _from_server("/api/v1/media/music/artists/picture", {"name": track["albumartist"], "size": 512})
                if not data and track.get("server_id"):
                    data = _from_server(f"/api/v1/media/music/tracks/{track['server_id']}/cover", {"size": 512})
            except _Away:
                return None  # asked again another time
        elif not data and not online:
            return None  # maybe on the server: asked when it shows
        if not data:
            none.touch()  # no cover in the file: not looked for again until the cache is cleared
            return None
        try:
            import io

            img = Image.open(io.BytesIO(data)).convert("RGB")
            img.thumbnail((512, 512))
            img.save(big, "PNG")
        except Exception:  # noqa: BLE001  without Pillow (or an odd picture) the bytes are written as they are
            big.write_bytes(data)
    if bucket == 512:
        return big
    try:
        img = Image.open(big)
        img.thumbnail((bucket, bucket))
        img.save(out, "PNG")
        return out
    except Exception:  # noqa: BLE001
        return big


def artist_card(name: str, first_path: str | None, others: list[str] | None = None, server_id: int | None = None) -> dict[str, Any]:
    """What an artist's round picture is made from: artist.jpg (or .png) in the artist's folder, else a cover of theirs."""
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
    return {"albumartist": name, "album": "\x00artist", "path": first_path, "picture": picture, "candidates": others or [],
            "server_id": server_id}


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
    made = 0
    for t in tracks:
        if stop():
            break
        for size in (256, 128):
            bucket = 128 if size <= 128 else 256
            if not (_cache() / f"{album_key(t)}-{bucket}.png").exists() and not (_cache() / f"{album_key(t)}.none").exists():
                try:
                    if cover(t, size, online=False):  # files here only: the server's are fetched as they show
                        made += 1
                except Exception:  # noqa: BLE001  one odd file doesn't stop the rest
                    pass
    return made
