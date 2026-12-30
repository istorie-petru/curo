"""The settings file (config.json): which server, which folders sync and how, which desktop features are on. No secrets here:
the token lives in the keyring (secrets.py)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import paths

FOLDER_MODES = ("keep", "off")  # "server only" (files fetched when opened) needs a virtual drive: planned, not in the first version
FEATURES = {
    "calendar": "Calendar, tasks and contacts in GNOME's own apps",
    "notifications": "Reminders with Done and Snooze, and sync problems",
    "files": "Curodesk in GNOME Files",
    "search": "Search from Activities",
}


CURODEMIC_PARTS = {"quick": "Quick Notes", "journal": "Journal", "books": "Books", "articles": "Articles",
                   "highlights": "Highlights", "tags": "Tags Under Spaces", "panel": "Outline Panel", "reading": "Reading View", "split": "Split View", "bookmaker": "Books You Write"}


@dataclass
class Config:
    server: str = ""
    device_name: str = ""
    folders: dict[str, str] = field(default_factory=dict)  # kind -> mode ("keep" | "off")
    search: dict[str, bool] = field(default_factory=dict)  # GNOME's overview: tasks, events, notes, songs (missing = on)
    translator: dict[str, bool] = field(default_factory=dict)  # tasks, events kept as .ics files (missing = off)
    translator_dir: str = ""  # where those files go; empty = ~/.local/share/curo/files
    features: dict[str, bool] = field(default_factory=lambda: {k: True for k in FEATURES})
    sync_minutes: int = 2
    sidebar_bookmarks: bool = True  # synced folders in the GNOME Files sidebar
    sound_volume: float = 1.0  # Sound's own volume, on GNOME's scale; kept between runs
    sound_gapless: bool = True  # one song straight into the next, no silence between
    sound_crossfade: float = 0.0  # seconds, 0 is off; songs of one album that run into each other never fade
    sound_latin: bool = False  # lyrics and names read in Latin letters, as the web's setting
    sound_loudness: str = "off"  # off, or track: each song at the level Curo measured
    sound_step_back: bool = True  # after a pause of 5 minutes or more, a few seconds back
    sound_zero_pauses: bool = True  # the volume at 0 pauses, up again plays on
    sound_device: str = ""  # the sound output; "" is the system's own choice
    sound_show_missing: bool = True  # a playlist's songs not in the picked folder, greyed
    sound_lyrics_size: str = "normal"  # small, normal, large
    sound_start: str = "home"  # home, or last: the page Sound was on
    sound_last_page: str = "home"
    sound_keep_playing: bool = True  # closing the window while music plays keeps it playing
    sound_folder: str = ""  # Sound's music: the synced Music folder unless another is picked (Sound → Preferences)
    curodemic_folder: str = ""  # Curodemic's notes: the synced Notes folder unless another is picked
    curodemic_source: str = "curo"  # curo: every note of Curo's volumes, kept here (curodemic/remote.py); folder: a folder here
    curodemic_volumes: list[str] = field(default_factory=list)  # the volumes Notes shows, the first where new notes go; empty = all
    curodemic: dict[str, bool] = field(default_factory=dict)  # Curodemic's parts, each switchable (missing = on): see CURODEMIC_PARTS
    curodemic_sort: str = "changed"  # changed, name, created
    curodemic_style: str = ""  # citation style for endnotes: chicago or romanian; empty = the server's
    curodemic_theme: str = "system"  # reading background: system, light, sepia, dark
    curodemic_size: int = 13  # writing and reading size, in points
    curodemic_reader_font: str = "system"  # the reader's font: system (the desktop's document font) or literata
    curodemic_grid: bool = True  # books and articles as covers (else a list)
    curonote_folder: str = ""  # the folder picked in Curonote, which became part of Notes in Curo 6: Notes' last fallback (notes_root)
    curoread_folder: str = ""  # Curoread's copies kept for offline; empty = Curo's own cache (out of the home folder)
    curoread: dict[str, bool] = field(default_factory=dict)  # Curoread's parts, each switchable (missing = on): curoread/shelf.py PARTS
    curoread_theme: str = "system"  # reading background: system, light, sepia, dark
    curoread_size: int = 14  # reading size, in points
    curoread_font: str = "system"  # system or literata
    curoread_line: float = 1.5  # line height, times the text size
    curoread_letters: float = 0.0  # letter spacing, in pixels
    curoread_paragraph: int = 9  # space between paragraphs, in pixels
    curoread_width: int = 720  # the text column's widest, in pixels
    curoread_justify: bool = False  # text justified to both edges
    curoread_direction: str = "auto"  # comics: auto (manga right to left), ltr, rtl
    curoread_fit: str = "page"  # comics: page (whole page) or width
    curoread_grid: bool = True  # Browse as covers (else a list)
    text_numbers: bool = True  # Curodemic Text: line numbers
    text_wrap: bool = True  # Curodemic Text: wrap long lines
    appearance: str = "system"  # system | light | dark (the window only)
    remind_events: bool = True  # an event's own reminders
    remind_tasks: bool = True  # a task at its due time
    snooze_minutes: int = 60  # "Later" on a reminder
    urgency_files: int = 500  # files gone or rewritten across all folders in ten minutes that stop sync (urgency.py)
    urgency_share: int = 5  # or this share of everything, in percent
    urgency_records: int = 50  # tasks, events or contacts deleted or changed in one round that stop sync
    grace_seconds: int = 30  # edits made outside Curo wait this long without a write before they are sent
    offline_notice: bool = True  # one calm notification once the server has been out of reach for OFFLINE_NOTICE_MIN
    morning_hour: int = 9  # "Tomorrow" on a reminder
    quiet_hours: bool = False  # Do Not Disturb on a schedule: GNOME's own, switched at dnd_from and back at dnd_to
    dnd_from: str = "22:00"
    dnd_to: str = "07:00"
    away_kbps: int = 4096  # Photos and Pineart through the pipe away from home (canon 5.1: no bulk over the tunnel)
    media_away: bool = False  # Music, Books and Films wait for home unless this is on
    disk_warn_percent: int = 10  # warn when less than this much of the disk is free

    @property
    def paired(self) -> bool:
        return bool(self.server)


def _file() -> Path:
    return paths.config_dir() / "config.json"


def load() -> Config:
    try:
        raw: dict[str, Any] = json.loads(_file().read_text())
    except (OSError, ValueError):
        return Config()
    cfg = Config()
    for key, value in raw.items():
        if hasattr(cfg, key):
            setattr(cfg, key, value)
    for name in FEATURES:  # a feature added in a later version starts on
        cfg.features.setdefault(name, True)
    return cfg


def save(cfg: Config) -> None:
    target = _file()
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False))
    os.replace(tmp, target)
