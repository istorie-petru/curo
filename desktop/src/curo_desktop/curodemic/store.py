"""The notes: every .md file under one folder (the synced Notes folder, or one the user picks), read into memory and kept in
line with the disk. The folder is the truth; nothing here holds an id or a database.

Writing is careful because the same folder syncs: a save goes to a hidden ".goutputstream-" file first and is renamed over
the note, so the desktop service's grace window (files/watch.py) sees it as one edit; a removed note goes to the Curo Bin;
an outside edit made while a note is open wins only if the note was not changed here since, otherwise the outside text is
kept in the Bin beside it (canon 6.1: the later wins, the other is kept). Bulk work (import, renames that touch many notes)
asks first past the urgency numbers (500 files or 5 percent).
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from . import markdown as md

QUICK = "Quick Notes"
JOURNAL = "Journal"
UNFILED = "Unfiled"
ATTACHMENTS = ".attachments"
SKIP_DIRS = {ATTACHMENTS, ".stfolder", ".stversions", ".curodav", ".git", ".trash", ".Trash"}
CONFLICT = re.compile(r"\.sync-conflict-\d{8}-\d{6}-[A-Z0-9]{7}\.md$", re.I)
KINDS = ["Note", "Chapter", "Reading note", "Glossary", "Book", "Journal"]
IMAGE = re.compile(r"!\[([^\]]*)\]\((?:<([^<>\n]*)>|([^\s()]*))([^)]*)\)")
OBSIDIAN_IMAGE = re.compile(r"!\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")


@dataclass
class Note:
    path: Path
    rel: str
    title: str
    meta: dict[str, Any]
    body: str
    mtime: float
    digest: str = ""
    links: list[str] = field(default_factory=list)

    @property
    def kind(self) -> str:
        return str(self.meta.get("type") or "")

    @property
    def tags(self) -> list[str]:
        return md.tags_of(self.meta)

    @property
    def folder(self) -> str:
        return self.rel.rsplit("/", 1)[0] if "/" in self.rel else ""

    @property
    def top(self) -> str:
        return self.rel.split("/", 1)[0] if "/" in self.rel else ""

    @property
    def properties(self) -> dict[str, Any]:
        return {k: v for k, v in self.meta.items() if k.lower() not in md.RESERVED}


class TooMany(Exception):
    """A bulk change past the urgency numbers: the caller asks once, then calls again with sure=True."""

    def __init__(self, count: int, what: str):
        super().__init__(f"{count} {what}")
        self.count, self.what = count, what


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def bin_root() -> Path:
    from .. import paths

    return paths.data_dir() / "bin" / "Notes"


def too_many(count: int, total: int) -> bool:
    from .. import config

    cfg = config.load()
    return count >= cfg.urgency_files or (total >= 40 and count * 100 >= total * cfg.urgency_share and count >= 20)


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.notes: dict[str, Note] = {}  # rel path -> note
        self.signature = ""

    # Reading ---------------------------------------------------------------------------------------------------------

    def files(self) -> Iterable[Path]:
        if not self.root.is_dir():
            return
        for base, dirs, names in os.walk(self.root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for name in sorted(names):
                if name.lower().endswith(".md") and not name.startswith(".") and not CONFLICT.search(name):
                    yield Path(base) / name

    def load(self) -> bool:
        """Reads what changed on disk since last time. Answers whether anything did."""
        seen: dict[str, Note] = {}
        changed = False
        for p in self.files():
            rel = p.relative_to(self.root).as_posix()
            try:
                mtime = p.stat().st_mtime
            except OSError:
                continue
            old = self.notes.get(rel)
            if old and old.mtime == mtime:
                seen[rel] = old
                continue
            note = self.read(p)
            if note:
                seen[rel] = note
                changed = True
        if set(seen) != set(self.notes):
            changed = True
        self.notes = seen
        return changed

    def read(self, p: Path) -> Note | None:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            mtime = p.stat().st_mtime
        except OSError:
            return None
        meta, body = md.split(text)
        rel = p.relative_to(self.root).as_posix()
        return Note(p, rel, md.title_of(meta, p.stem), meta, body, mtime, digest(text), md.links(body))

    def get(self, rel: str) -> Note | None:
        return self.notes.get(rel)

    def by_title(self, title: str) -> Note | None:
        """The note a [[Title]] means: same title, else same file name, ignoring case."""
        low = title.strip().lower()
        hits = [n for n in self.notes.values() if n.title.lower() == low] or \
               [n for n in self.notes.values() if n.path.stem.lower() == md.safe_name(title).lower()]
        return sorted(hits, key=lambda n: n.rel)[0] if hits else None

    # Places and lists ------------------------------------------------------------------------------------------------

    def folders(self, under: str = "") -> list[str]:
        """Folders directly under `under` (relative), notes or not, hidden and Curodemic's own places left out."""
        base = self.root / under if under else self.root
        if not base.is_dir():
            return []
        out = [d.name for d in sorted(base.iterdir(), key=lambda d: d.name.lower())
               if d.is_dir() and d.name not in SKIP_DIRS and not d.name.startswith(".")]
        return [d for d in out if under or d not in (QUICK, JOURNAL, UNFILED)]

    def in_folder(self, folder: str, deep: bool = True) -> list[Note]:
        prefix = folder.rstrip("/") + "/" if folder else ""
        if not folder:
            return [n for n in self.notes.values() if "/" not in n.rel] if not deep else list(self.notes.values())
        return [n for n in self.notes.values() if n.rel.startswith(prefix) and (deep or "/" not in n.rel[len(prefix):])]

    def unfiled(self) -> list[Note]:
        return [n for n in self.notes.values() if "/" not in n.rel or n.rel.startswith(UNFILED + "/")]

    def tags(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for n in self.notes.values():
            for t in n.tags:
                out[t] = out.get(t, 0) + 1
        return dict(sorted(out.items(), key=lambda kv: kv[0].lower()))

    def tagged(self, tag: str) -> list[Note]:
        return [n for n in self.notes.values() if tag in n.tags]

    def space_of(self, note: Note, tag_space: dict[str, str]) -> str:
        """A note's space follows its tags (canon 6.1); a note with no tags keeps the `space:` its header names, else none.
        `tag_space` maps a tag, lower case, to its space."""
        for t in note.tags:
            if tag_space.get(t.lower()):
                return tag_space[t.lower()]
        return str(note.meta.get("space") or "").strip()

    def in_space(self, space: str, tag_space: dict[str, str]) -> list[Note]:
        return [n for n in self.notes.values() if self.space_of(n, tag_space).lower() == space.lower()]

    def without_space(self, tag_space: dict[str, str], leave: tuple[str, ...] = ()) -> list[Note]:
        """Notes in no space, besides those in the folders left out (Quick Notes, Journal)."""
        return [n for n in self.notes.values() if not self.space_of(n, tag_space)
                and not any(n.rel.startswith(f + "/") for f in leave)]

    def highlight_notes(self) -> list[Note]:
        return [n for n in self.notes.values() if n.title.startswith("Highlights: ")]

    def search(self, query: str, within: list[Note] | None = None) -> list[Note]:
        """Every word in the title, a tag or the text, ignoring case; title hits first."""
        words = [w for w in query.lower().split() if w]
        if not words:
            return []
        pool = within if within is not None else list(self.notes.values())
        hits = []
        for n in pool:
            hay_title = n.title.lower()
            hay = hay_title + " " + " ".join(n.tags).lower() + " " + n.body.lower()
            if all(w in hay for w in words):
                hits.append((0 if all(w in hay_title for w in words) else 1, -n.mtime, n))
        return [h[2] for h in sorted(hits, key=lambda h: (h[0], h[1]))]

    def backlinks(self, note: Note) -> list[Note]:
        low = note.title.lower()
        return sorted((n for n in self.notes.values() if n is not note and any(x.lower() == low for x in n.links)),
                      key=lambda n: n.title.lower())

    @staticmethod
    def sort(notes: list[Note], how: str = "changed") -> list[Note]:
        if how == "name":
            return sorted(notes, key=lambda n: n.title.lower())
        if how == "created":
            return sorted(notes, key=lambda n: str(n.meta.get("created") or ""), reverse=True)
        return sorted(notes, key=lambda n: -n.mtime)

    # Writing ---------------------------------------------------------------------------------------------------------

    def _write(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.parent / f".goutputstream-{path.name}.{os.getpid()}"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    @staticmethod
    def clean_folder(folder: str) -> str:
        """A folder path inside the notes folder, whatever was typed: no "..", no empty or hidden parts."""
        parts = [md.safe_name(p) for p in (folder or "").replace("\\", "/").split("/") if p.strip() not in ("", ".", "..")]
        return "/".join(p for p in parts if p and not p.startswith("."))

    def _free(self, folder: str, stem: str, mine: str = "") -> str:
        folder = self.clean_folder(folder)
        stem = md.safe_name(stem)
        rel, n = (f"{folder}/{stem}.md" if folder else f"{stem}.md"), 1
        while rel != mine and (self.root / rel).exists():
            n += 1
            rel = f"{folder}/{stem} ({n}).md" if folder else f"{stem} ({n}).md"
        return rel

    def create(self, title: str, folder: str = UNFILED, kind: str = "", body: str = "", meta: dict | None = None) -> Note:
        title = " ".join((title or "").split()) or "Untitled"
        head = dict(meta or {})
        if kind:
            head["type"] = kind
        head.setdefault("created", datetime.now().astimezone().replace(microsecond=0).isoformat())
        rel = self._free(folder, title)
        if md.safe_name(title) != title:
            head["title"] = title
        self._write(self.root / rel, md.join(head, body))
        note = self.read(self.root / rel)
        assert note
        self.notes[rel] = note
        return note

    def quick(self, text: str) -> Note | None:
        """A quick note: its first line is the title, the rest the text. Nothing for empty text."""
        text = text.strip("\n")
        if not text.strip():
            return None
        first, _, rest = text.partition("\n")
        title = re.sub(r"^#+\s*", "", first).strip()[:80] or datetime.now().strftime("%Y-%m-%d %H.%M")
        return self.create(title, QUICK, body=rest.lstrip("\n") + ("\n" if rest and not rest.endswith("\n") else ""))

    def journal(self, day: date | None = None) -> Note:
        """This week's journal entry (Journal/<year>/<YYYY-WW>.md), made if missing."""
        day = day or date.today()
        y, w, _ = day.isocalendar()
        week = f"{y}-{w:02d}"
        for n in self.notes.values():
            if str(n.meta.get("journal") or "") == week:
                return n
        return self.create(week, f"{JOURNAL}/{y}", meta={"journal": week})

    def save(self, note: Note, body: str | None = None, meta: dict | None = None, force: bool = False) -> Note:
        """Writes a note. If the file changed on disk since it was read, the disk's text goes to the Bin first (it is never
        lost) unless `force`."""
        if body is not None:
            note.body = body
        if meta is not None:
            note.meta = meta
        try:
            now = note.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            now = None
        if now is not None and not force and note.digest and digest(now) != note.digest:
            self._to_bin(note.path, now, "outside edit")
        text = md.join(note.meta, note.body)
        self._write(note.path, text)
        fresh = self.read(note.path)
        assert fresh
        self.notes[fresh.rel] = fresh
        return fresh

    def changed_outside(self, note: Note) -> bool:
        try:
            return digest(note.path.read_text(encoding="utf-8", errors="replace")) != note.digest
        except OSError:
            return False

    def set_meta(self, note: Note, key: str, value: Any) -> Note:
        meta = dict(note.meta)
        if value in ("", None, [], False):
            meta.pop(key, None)
        else:
            meta[key] = value
        return self.save(note, meta=meta)

    def rename(self, note: Note, title: str, sure: bool = False) -> Note:
        """Renames the file (the title) and rewrites [[old]] to [[new]] in every note that links to it."""
        title = " ".join(title.split())
        if not title or title == note.title:
            return note
        refs = [n for n in self.notes.values() if n is not note and any(x.lower() == note.title.lower() for x in n.links)]
        if not sure and too_many(len(refs), len(self.notes)):
            raise TooMany(len(refs), "notes link to it")
        old = note.title
        folder = str(Path(note.rel).parent) if "/" in note.rel else ""
        rel = self._free(folder, title, mine=note.rel)
        meta = dict(note.meta)
        meta.pop("title", None)
        if md.safe_name(title) != title:
            meta["title"] = title
        new_path = self.root / rel
        if new_path != note.path:
            os.replace(note.path, new_path)
        self.notes.pop(note.rel, None)
        moved = self.read(new_path)
        assert moved
        moved = self.save(moved, meta=meta, force=True)
        for ref in refs:
            fresh = self.read(ref.path) or ref
            linked = [x for x in md.links(fresh.body) if x.lower() == old.lower()]
            body = fresh.body
            for x in linked:
                body = md.rename_links(body, x, title)
            if body != fresh.body:
                self.save(fresh, body=body)
        for book in [n for n in self.notes.values() if isinstance(n.meta.get("chapters"), list) and old in n.meta["chapters"]]:
            self.set_meta(book, "chapters", [title if x == old else x for x in book.meta["chapters"]])  # a book's order follows
        return moved

    def move(self, note: Note, folder: str) -> Note:
        rel = self._free(folder.strip("/"), note.path.stem)
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(note.path, target)
        self.notes.pop(note.rel, None)
        moved = self.read(target)
        assert moved
        self.notes[moved.rel] = moved
        return moved

    def make_folder(self, folder: str) -> Path:
        path = self.root / self.clean_folder(folder)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def remove(self, note: Note) -> Path:
        """Into the Curo Bin (kept 90 days), never deleted here."""
        try:
            text = note.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = md.join(note.meta, note.body)
        kept = self._to_bin(note.path, text, "removed")
        note.path.unlink(missing_ok=True)
        self.notes.pop(note.rel, None)
        return kept

    def _to_bin(self, path: Path, text: str, why: str) -> Path:
        rel = path.relative_to(self.root) if path.is_relative_to(self.root) else Path(path.name)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = bin_root() / rel.parent / f"{rel.stem} ({why} {stamp}).md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    # Import ----------------------------------------------------------------------------------------------------------

    def import_paths(self, sources: list[Path], folder: str = "", sure: bool = False) -> dict[str, int]:
        """Brings .md files (and folders of them) in: subfolders kept, a file with the same text as a note already here
        skipped, pictures copied to .attachments beside the note and their links fixed, a name taken gets " (2)"."""
        pairs: list[tuple[Path, str]] = []
        for src in sources:
            src = Path(src)
            if src.is_dir():
                for p in sorted(src.rglob("*.md")):
                    if not any(part.startswith(".") for part in p.relative_to(src).parts):
                        pairs.append((p, (Path(src.name) / p.relative_to(src)).parent.as_posix()))
            elif src.suffix.lower() in (".md", ".markdown", ".txt"):
                pairs.append((src, ""))
        if not sure and too_many(len(pairs), max(len(self.notes), 1)) and len(pairs) >= 20:
            raise TooMany(len(pairs), "files to import")
        known = {n.digest for n in self.notes.values()} | {digest(n.body) for n in self.notes.values()}
        done = {"added": 0, "same": 0, "pictures": 0}
        for src, sub in pairs:
            try:
                text = src.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            meta, body = md.split(text)
            dest_folder = "/".join(x for x in (folder.strip("/"), sub) if x and x != ".")
            fixed, pics = self._bring_pictures(src.parent, body, dest_folder, dry=True)
            if {digest(text), digest(body), digest(fixed), digest(md.join(meta, fixed))} & known:
                done["same"] += 1
                continue
            body, pics = self._bring_pictures(src.parent, body, dest_folder)
            done["pictures"] += pics
            rel = self._free(dest_folder, src.stem)
            self._write(self.root / rel, md.join(meta, body))
            note = self.read(self.root / rel)
            if note:
                self.notes[rel] = note
            known.add(digest(text))
            done["added"] += 1
        return done

    def _bring_pictures(self, src_dir: Path, body: str, dest_folder: str, dry: bool = False) -> tuple[str, int]:
        count = 0
        target = self.root / dest_folder / ATTACHMENTS if dest_folder else self.root / ATTACHMENTS

        def copy(name: str) -> str | None:
            nonlocal count
            if re.match(r"^[a-z]+:", name):
                return None
            for cand in (src_dir / name, src_dir / ATTACHMENTS / name, src_dir / "attachments" / name):
                if cand.is_file():
                    dest = target / cand.name
                    if not dry and not dest.exists():
                        target.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(cand, dest)
                    count += 1
                    return f"{ATTACHMENTS}/{cand.name}"
            return None

        def std(m: re.Match) -> str:
            url = m.group(2) or m.group(3) or ""
            new = copy(url)
            return m.group(0) if not new else f"![{m.group(1)}](<{new}>{m.group(4)})"

        def obs(m: re.Match) -> str:
            new = copy(m.group(1).strip())
            return m.group(0) if not new else f"![](<{new}>)"

        body = IMAGE.sub(std, body)
        body = OBSIDIAN_IMAGE.sub(obs, body)
        return body, count
