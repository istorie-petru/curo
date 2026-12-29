"""Photos in Pineart (2026-12-26, István: Captures folds into Pineart, which keeps only the best photos beside the art).

What a photo says about itself is read once, when it is added: when it was taken, with what camera, and where (named from the
town list in places.py, on the server). Phone formats a browser cannot show (HEIC, and RAW files from cameras) are kept exactly as
they came; Pineart shows a JPEG made from them once, and Download gives the original back. Taken from Curodav Captures (meta.py,
raw.py, heic.py), without its timeline, folders, video, AI or editing: those stay out so Pineart stays small.
"""

from __future__ import annotations

import io
import re
from typing import Any

EXIF_IFD, GPS_IFD = 0x8769, 0x8825
DATE_ORIGINAL, DATE_DIGITIZED, DATE_TIME, MAKE, MODEL = 0x9003, 0x9004, 0x0132, 0x010F, 0x0110
RAW = {"dng": "image/x-adobe-dng", "cr2": "image/x-canon-cr2", "cr3": "image/x-canon-cr3", "nef": "image/x-nikon-nef", "arw": "image/x-sony-arw",
       "orf": "image/x-olympus-orf", "rw2": "image/x-panasonic-rw2", "raf": "image/x-fuji-raf"}
HEIC = {"HEIF": ("heic", "image/heic")}
_SOI = b"\xff\xd8\xff"
MAX_TRIES = 40  # JPEG starts looked at in a RAW file; the big preview is among the first few in every format we know


def _heic() -> bool:
    """True when HEIC can be read: the `pillow-heif` wheels bundle libheif, so no system package is needed."""
    try:
        import pillow_heif  # type: ignore[import-not-found]
    except ImportError:
        return False
    pillow_heif.register_heif_opener()
    return True


HEIC_READABLE = _heic()


def raw_kind(name: str) -> str:
    """The RAW extension of a file name ("cr2"), or empty when it is not a RAW file."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return ext if ext in RAW else ""


def raw_preview(data: bytes) -> bytes | None:
    """The largest JPEG a camera embedded in its RAW file, or None. rawpy is used when it is installed; it is not required."""
    from PIL import Image

    try:
        import rawpy  # type: ignore[import-not-found]

        with rawpy.imread(io.BytesIO(data)) as raw:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                return bytes(thumb.data)
    except Exception:  # noqa: BLE001  no rawpy, or an odd file: the scan below
        pass
    best, best_area, at, tries = None, 0, data.find(_SOI), 0
    while at >= 0 and tries < MAX_TRIES:
        tries += 1
        try:
            with Image.open(io.BytesIO(data[at:])) as img:
                area = img.size[0] * img.size[1]
                if area > best_area:
                    end = data.find(b"\xff\xd9", at + 2)
                    while end >= 0:  # the image's own end: the first FFD9 after which the picture still decodes
                        candidate = data[at:end + 2]
                        try:
                            with Image.open(io.BytesIO(candidate)) as whole:
                                whole.load()
                            best, best_area = candidate, area
                            break
                        except (OSError, SyntaxError):
                            end = data.find(b"\xff\xd9", end + 2)
        except (OSError, SyntaxError, ValueError):
            pass
        at = data.find(_SOI, at + 3)
    return best


def parse_date(text: object) -> str:
    """`YYYY:MM:DD HH:MM:SS` (EXIF) as `YYYY-MM-DDTHH:MM:SS`, or empty when it is not a real date."""
    match = re.match(r"^\s*(\d{4})[:\-](\d{2})[:\-](\d{2})[ T](\d{2}):(\d{2}):(\d{2})", str(text or ""))
    if not match or match.group(1) == "0000" or not 1 <= int(match.group(2)) <= 12 or not 1 <= int(match.group(3)) <= 31:
        return ""
    year, month, day, hour, minute, second = match.groups()
    return f"{year}-{month}-{day}T{hour}:{minute}:{second}"


def _degrees(value: Any, ref: Any) -> float | None:
    try:
        degrees, minutes, seconds = (float(x) for x in value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    result = degrees + minutes / 60 + seconds / 3600
    return -result if str(ref).upper() in ("S", "W") else result


def _valid(lat: float | None, lon: float | None) -> bool:
    return lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0)


def details(img: Any) -> dict[str, Any]:
    """{taken_at, camera, lat, lon} from an open Pillow picture; empty values where the file says nothing (a screenshot, a
    picture saved from the web)."""
    out: dict[str, Any] = {"taken_at": "", "camera": "", "lat": None, "lon": None}
    try:
        exif = img.getexif()
    except Exception:  # noqa: BLE001  a broken EXIF block is not a reason to refuse the picture
        return out
    if not exif:
        return out
    inner = exif.get_ifd(EXIF_IFD)
    out["taken_at"] = parse_date(inner.get(DATE_ORIGINAL)) or parse_date(inner.get(DATE_DIGITIZED)) or parse_date(exif.get(DATE_TIME))
    maker, model = str(exif.get(MAKE, "")).strip("\x00 "), str(exif.get(MODEL, "")).strip("\x00 ")
    out["camera"] = (model if maker and model.lower().startswith(maker.lower()) else f"{maker} {model}".strip())[:100]
    gps = exif.get_ifd(GPS_IFD)
    lat, lon = _degrees(gps.get(2), gps.get(1)), _degrees(gps.get(4), gps.get(3))
    if _valid(lat, lon):
        out["lat"], out["lon"] = round(lat, 5), round(lon, 5)
    return out


def look(img: Any) -> str:
    """A 64-bit difference hash (9x8 grey copy, one bit per pixel: brighter than its right neighbour), as 16 hex digits; empty for
    a flat picture, which has no pattern to compare."""
    from PIL import Image

    px = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS).tobytes()
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = bits << 1 | (px[row * 9 + col] > px[row * 9 + col + 1])
    return "" if bits in (0, 2**64 - 1) else f"{bits:016x}"


def near(a: str, b: str) -> int:
    """How many of the 64 bits differ between two looks."""
    return bin(int(a, 16) ^ int(b, 16)).count("1")
