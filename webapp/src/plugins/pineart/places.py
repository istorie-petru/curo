"""Place names from a photo's GPS position with no outside service: a list of towns kept beside the code (data/places.tsv.gz,
GeoNames, CC BY 4.0, see data/NOTICE-places.md). Nothing about a position ever leaves the server. Taken from Curodav Captures (places.py).
"""

from __future__ import annotations

import gzip
import math
import threading
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "places.tsv.gz"  # src/data
TOWN_KM = 12  # a town this close counts as "in" it, and the biggest of them is the name
MAX_KM = 50  # beyond this there is no name
IDLE_SECONDS = 120  # the list is kept in memory (about 45 MB) only while photos are being named
Place = tuple[str, str, float, float, int]  # name, country, latitude, longitude, population
_timer: threading.Timer | None = None


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))


@lru_cache(maxsize=1)
def _grid() -> dict[tuple[int, int], list[Place]]:
    """The towns by one-degree cell, so a lookup looks at a handful of them and not at 170,000."""
    cells: dict[tuple[int, int], list[Place]] = {}
    if not DATA.is_file():
        return cells
    with gzip.open(DATA, "rt", encoding="utf-8") as handle:
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            try:
                place = (parts[0], parts[1], float(parts[3]), float(parts[4]), int(parts[5]))
            except (IndexError, ValueError):
                continue
            cells.setdefault((math.floor(place[2]), math.floor(place[3])), []).append(place)
    return cells


def release() -> None:
    """Lets go of the list; it is read again the next time a position needs a name."""
    _grid.cache_clear()


def _keep_awhile() -> None:
    global _timer
    if _timer is not None:
        _timer.cancel()
    _timer = threading.Timer(IDLE_SECONDS, release)
    _timer.daemon = True
    _timer.start()


def nearest(lat: float | None, lon: float | None) -> str:
    """"Town, Country" for a position, or empty. The biggest town within 12 km names it (a suburb reads as its city); with none
    that close, the nearest one within 50 km."""
    if lat is None or lon is None:
        return ""
    grid = _grid()
    _keep_awhile()
    span_lat = math.ceil(MAX_KM / 111)
    span_lon = math.ceil(MAX_KM / (111 * max(math.cos(math.radians(lat)), 0.05)))
    near: list[tuple[float, Place]] = []
    for i in range(math.floor(lat) - span_lat, math.floor(lat) + span_lat + 1):
        for j in range(math.floor(lon) - span_lon, math.floor(lon) + span_lon + 1):
            for place in grid.get((i, ((j + 180) % 360) - 180), ()):
                distance = _distance_km(lat, lon, place[2], place[3])
                if distance <= MAX_KM:
                    near.append((distance, place))
    if not near:
        return ""
    close = [p for d, p in near if d <= TOWN_KM]
    best = max(close, key=lambda p: p[4]) if close else min(near, key=lambda x: x[0])[1]
    return f"{best[0]}, {best[1]}"
