"""What the in-person pairing and the sync fuse calls answer (api_sync.py, canon 5.1). canon: 23. Spheres and the ecosystem"""

from __future__ import annotations

from .common import Model


class SyncChallenge(Model):
    challenge: str


class SyncRsync(Model):
    """Where a computer reads the one-way mirrors (D33): rsync over SSH as `user` on `host`:`port`, the host key pinned by its
    fingerprint, one of `modules` (music, books, films) at a time, home network only."""

    host: str
    port: int
    user: str
    host_key_fingerprint: str
    modules: list[str]


class SyncComputerPaired(Model):
    """`computer_id` signs every later call; the desktop pairs its Syncthing with `server_syncthing_id` on `sync_port`, and
    reads the mirrors as `rsync` says when it sent an `rsync_key`."""

    computer_id: str
    server_syncthing_id: str
    sync_port: int
    token: str = ""  # the computer's own API connection (tasks, calendar, contacts, music), shown once
    rsync: SyncRsync | None = None


class SyncRsyncKeyed(Model):
    rsync: SyncRsync


class SyncMirror(Model):
    files: int
    bytes: int
    updated_at: str


class SyncMirrors(Model):
    """Each mirror's size now, so a run knows what it should bring and stops before deleting far more."""

    modules: dict[str, SyncMirror]
    reachable_port: int


class SyncTrip(Model):
    """A folder the server's fuse paused: why, and how many files a device deleted or rewrote."""

    folder_id: str
    label: str
    reason: str
    deleted_count: int
    rewritten: int
    at: int


class SyncTrips(Model):
    items: list[SyncTrip]


class SyncAnswered(Model):
    said: str


class SyncBinItem(Model):
    path: str
    kept: str
    size: int
    at: int


class SyncBin(Model):
    items: list[SyncBinItem]


class SyncRestored(Model):
    restored: int


class SyncExpected(Model):
    expected: int


class SyncLeft(Model):
    left: bool


class SyncVolume(Model):
    """A volume the server holds (a folder some computer made and shares): its name, and whether this computer has it."""

    folder_id: str
    name: str
    here: bool


class SyncVolumes(Model):
    items: list[SyncVolume]


class SyncHello(Model):
    proof: str
