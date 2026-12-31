"""The one place that opens, orients, shrinks and re-encodes pictures, so every feature treats EXIF the same way."""

from __future__ import annotations

import contextlib
import io
import os
import threading
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from .log import get_logger

log = get_logger(__name__)

FORMATS = {"webp": ("WEBP", "image/webp"), "jpeg": ("JPEG", "image/jpeg"), "png": ("PNG", "image/png")}


def _has_alpha(img: Any) -> bool:
    return img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)


@contextlib.contextmanager
def open_oriented(source: bytes | Path, draft: int | None = None) -> Iterator[Any]:
    """The picture turned upright by its EXIF orientation; `draft` lets JPEGs decode at reduced size."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as img:
        if draft:
            img.draft("RGB", (draft, draft))
        yield ImageOps.exif_transpose(img)


def fit(img: Any, width: int, height: int | None = None) -> Any:
    """Shrinks in place to fit the box (never enlarges) and returns the picture."""
    img.thumbnail((width, height or width))
    return img


def encode(img: Any, fmt: str = "webp", quality: int = 84, alpha: bool | None = None) -> bytes:
    """Encoded without any metadata. `alpha` keeps transparency (default: when the picture has some)."""
    name = FORMATS[fmt][0]
    keep = _has_alpha(img) if alpha is None else alpha
    if name == "JPEG":
        keep = False
    out = io.BytesIO()
    img.convert("RGBA" if keep else "RGB").save(out, format=name, **({} if name == "PNG" else {"quality": quality}))
    return out.getvalue()


def render(source: bytes | Path, size: int, fmt: str = "webp", quality: int = 84, draft: bool = False) -> bytes:
    """Upright, no larger than `size` on its longer side, stripped of metadata."""
    with open_oriented(source, size * 2 if draft else None) as img:
        return encode(fit(img, size), fmt, quality)


# ---- covers and thumbnails that come fast, in every app (István 2026-12-30: "the image loading fix is for everyone")
# Every app asked its own sizes (80, 120, 160, 200, 240, 360, 400 and twice those), so each size was a copy of its own, made
# when a page first asked for it, and a page of covers started forty decodes at once. Now a size snaps to one of a few, at
# most two copies are made at a time (a ready one never waits), and each app makes its usual sizes ahead, in the background.
SIZES = (96, 300, 600, 1200)
_MAKING = threading.BoundedSemaphore(2)


def snap(size: int, sizes: tuple[int, ...] = SIZES) -> int:
    """The size a copy is made at: the smallest of `sizes` at least as big as asked; 0 (the picture as kept) stays 0."""
    if not size or size <= 0:
        return 0
    return next((s for s in sizes if s >= size), sizes[-1])


_makers: dict[Path, threading.Lock] = {}
_makers_lock = threading.Lock()


@contextlib.contextmanager
def _one_maker(target: Path):
    """One maker at a time for one copy; the lock is dropped once nobody waits for it."""
    with _makers_lock:
        lock = _makers.setdefault(target, threading.Lock())
    try:
        with lock:
            yield
    finally:
        with _makers_lock:
            if not lock.locked():
                _makers.pop(target, None)


def scaled_copy(source: Path, size: int, target: Path, fmt: str = "jpeg", quality: int = 84, tall: int = 1) -> Path | None:
    """`target`, made from `source` when it is not there yet: upright, no larger than `size` (`size` x `tall` for walls of
    tall pictures), without metadata, written whole or not at all. At most two are made at once; one that another request
    made meanwhile is not made again. None when the picture cannot be read or the copy cannot be written."""
    if target.is_file():
        return target
    with _one_maker(target), _MAKING:  # the semaphore lets two run: without its own lock one copy could be written twice, its ETag changing
        if target.is_file():
            return target
        try:
            with open_oriented(source, size * 2) as img:
                img.thumbnail((size, size * tall))
                data = encode(img, fmt, quality)
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(f"{target.name}.{os.getpid()}.{threading.get_ident()}.part")
            part.write_bytes(data)
            part.replace(target)
            return target
        except Exception:
            return None


_warmed: set[str] = set()
_warm_lock = threading.Lock()


def warmed(name: str) -> bool:
    """Whether `name`'s warm-up already ran (or runs) in this start of the app."""
    return name in _warmed


def warm(name: str, work: Callable[[], Iterable[Callable[[], Any]]]) -> threading.Thread | None:
    """Makes an app's usual copies ahead of time, once for each start of the app, on one thread at the lowest CPU priority, so
    a first look reads ready pictures. `work` lists the steps (each makes what is missing); it runs on that thread too."""
    with _warm_lock:
        if name in _warmed:
            return None
        _warmed.add(name)

    def run() -> None:
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 19)  # this thread only: pages go first
        except (OSError, AttributeError):
            pass
        try:
            for step in work():
                step()
        except Exception:
            log.exception("Pictures for %s could not be made ahead of time", name)

    thread = threading.Thread(target=run, name=f"warm-{name}", daemon=True)
    thread.start()
    return thread
