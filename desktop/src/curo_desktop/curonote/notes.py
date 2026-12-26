"""Curonote's notes: quick notes and the journal, nothing else (no wikilinks, no lecture notes, no documents; István 2026-12-25).

The folder is the truth and the person picks it (István 2026-12-25 23:14: real .md files, no automatic locations), so Curonote has
no place of its own until one is picked. It writes the same files as Curodemic and the web (Quick Notes/<title>.md and
Journal/<year>/<YYYY-WW>.md, curodemic/store.py), so the same folder can be open in both apps.

A journal entry is the week's file, as the server keeps it. Each day writes under its own heading ("## Friday 26 December"),
which the editor adds for today but writes only once something is typed under it, so opening the journal changes no file.

Size guard (DESIGN.md 31): a folder that is gone, or that suddenly lost many notes at once (a disk not mounted, a sync gone
wrong), is never read as "everything deleted": Curonote keeps showing what it had, writes nothing, and says so once.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from pathlib import Path

from .. import config
from ..curodemic import markdown as md
from ..curodemic.store import JOURNAL, QUICK, Note, Store, too_many

PARTS = {"journal": "Journal", "day_headings": "Day Headings", "search": "Search", "quick": "Quick Note Window", "faint": "Faint Markdown"}
DAY_HEADING = re.compile(r"^##[ \t]+(.+?)[ \t]*$", re.M)


def on(part: str) -> bool:
    return config.load().curonote.get(part, True)


def folder() -> Path | None:
    """The folder the person picked, or None: Curonote never picks one by itself."""
    picked = config.load().curonote_folder
    return Path(picked).expanduser() if picked else None


def state(root: Path | None) -> str:
    """none (nothing picked yet), missing (picked, but not there now: never made again here), or ok."""
    if root is None:
        return "none"
    return "ok" if root.is_dir() else "missing"


def day_heading(day: date) -> str:
    return "## " + day.strftime("%A %-d %B")


def week_of(day: date) -> str:
    y, w, _ = day.isocalendar()
    return f"{y}-{w:02d}"


def week_label(day: date, today: date | None = None) -> str:
    """This Week, Last Week, else the Monday's date."""
    today = today or date.today()
    monday = day - timedelta(days=day.weekday())
    this = today - timedelta(days=today.weekday())
    if monday == this:
        return "This Week"
    if monday == this - timedelta(days=7):
        return "Last Week"
    return monday.strftime("%-d %B") if monday.year == today.year else monday.strftime("%-d %B %Y")


def with_today(body: str, day: date) -> str:
    """The week's text with today's heading at its end when it has none yet."""
    head = day_heading(day)
    if any(m.group(0).strip() == head for m in DAY_HEADING.finditer(body)):
        return body
    text = body.rstrip("\n")
    return (text + "\n\n" if text else "") + head + "\n\n"


def worth_saving(shown: str, original: str, day: date) -> bool:
    """Whether the journal's text holds more than the file plus today's empty heading."""
    return shown.strip() != original.strip() and shown.strip() != with_today(original, day).strip()


def split_title(text: str) -> tuple[str, str]:
    """What the editor shows (the title on the first line, the text under it) back to a title and a body."""
    first, _, rest = text.partition("\n")
    title = re.sub(r"^#+\s*", "", first).strip()
    return title, rest.lstrip("\n")


def editor_text(note: Note) -> str:
    return note.title + "\n\n" + note.body.lstrip("\n")


def snippet(note: Note, width: int = 90) -> str:
    """The first line of text under the title, its Markdown marks gone."""
    for line in note.body.splitlines():
        plain = re.sub(r"^\s*(#{1,6}|[-*+]|>|\d+\.)\s+", "", line)
        plain = re.sub(r"[*_`~]|\[\[|\]\]", "", plain).strip()
        if plain and not plain.startswith("---"):
            return plain[:width] + ("…" if len(plain) > width else "")
    return ""


class Notes:
    """Store with Curonote's two places, and the size guard on reading."""

    def __init__(self, root: Path):
        self.store = Store(root)
        self.held = 0  # notes that vanished in one read past the urgency numbers, still shown and never written over

    @property
    def root(self) -> Path:
        return self.store.root

    def load(self) -> bool:
        if not self.root.is_dir():  # gone (a disk not mounted): keep what was read, write nothing
            self.held = len(self.store.notes)
            return False
        before = dict(self.store.notes)
        changed = self.store.load()
        gone = [rel for rel in before if rel not in self.store.notes]
        if before and too_many(len(gone), len(before)) and len(gone) >= 20:
            self.store.notes = before
            self.held = len(gone)
            return False
        self.held = 0
        return changed

    def accept(self) -> None:
        """The person says the notes really are gone: read the folder as it is."""
        self.held = 0
        self.store.load()

    # Quick notes -----------------------------------------------------------------------------------------------------

    def quick_notes(self, how: str = "changed") -> list[Note]:
        mine = [n for n in self.store.notes.values() if n.rel.startswith(QUICK + "/")]
        return Store.sort(mine, how)

    def search(self, query: str) -> list[Note]:
        return self.store.search(query, self.quick_notes() + self.journal_entries())

    def new(self, text: str) -> Note | None:
        return self.store.quick(text)

    def save(self, note: Note, text: str) -> Note:
        """Saves what the editor shows. The title (its first line) renames the file only when it changed."""
        title, body = split_title(text)
        if not body.endswith("\n") and body:
            body += "\n"
        fresh = self.store.save(note, body=body) if body != note.body else note
        if title and title != fresh.title:
            fresh = self.store.rename(fresh, title, sure=True)
        return fresh

    def remove(self, note: Note) -> Path:
        return self.store.remove(note)

    # The journal -----------------------------------------------------------------------------------------------------

    def journal_entries(self) -> list[Note]:
        mine = [n for n in self.store.notes.values() if n.rel.startswith(JOURNAL + "/")]
        return sorted(mine, key=lambda n: str(n.meta.get("journal") or n.path.stem), reverse=True)

    def week(self, day: date) -> Note | None:
        """The week's entry if it exists (never made just by looking)."""
        week = week_of(day)
        for n in self.store.notes.values():
            if str(n.meta.get("journal") or "") == week:
                return n
        return None

    def write_week(self, day: date, body: str) -> Note:
        note = self.week(day) or self.store.journal(day)
        if not body.endswith("\n"):
            body += "\n"
        return self.store.save(note, body=body)

    def weeks_with_entries(self) -> list[str]:
        return [str(n.meta.get("journal") or "") for n in self.journal_entries() if n.meta.get("journal")]


def monday_of(week: str) -> date:
    y, w = week.split("-")
    return date.fromisocalendar(int(y), int(w), 1)


__all__ = ["Notes", "PARTS", "md", "folder", "state", "on"]
