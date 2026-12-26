"""Books you write (step c of the plan): a book is a folder with an index note of type Book, whose header lists the chapters
in order (`chapters: [One, Two]`, by title, as [[links]] would name them). Chapters are ordinary notes in the folder, so the
editor, links and sync treat them like every other note. Parts are headings of the chapters (canon 6.4), never folders.

A book is exported as one Markdown file (each chapter under its title as a heading) or built as a PDF by Documents on the
server (`--book <chapters>`), which numbers notes per chapter by its own settings.
"""

from __future__ import annotations

from pathlib import Path

from . import markdown as md
from .store import Note, Store

BOOK = "Book"
CHAPTER = "Chapter"


def is_book(note: Note) -> bool:
    return note.kind == BOOK


def book_in(store: Store, folder: str) -> Note | None:
    """The index note of the book this folder holds, if it holds one."""
    for n in store.in_folder(folder, deep=False):
        if is_book(n):
            return n
    return None


def make(store: Store, title: str, under: str = "") -> Note:
    """A new book: its folder, its index note, and a first chapter."""
    title = " ".join(title.split()) or "Untitled Book"
    folder = (under.strip("/") + "/" if under else "") + md.safe_name(title)
    n = 1
    while (store.root / folder).exists():
        n += 1
        folder = (under.strip("/") + "/" if under else "") + f"{md.safe_name(title)} ({n})"
    store.make_folder(folder)
    first = store.create("Chapter 1", folder, CHAPTER, body="")
    return store.create(title, folder, BOOK, body="", meta={"chapters": [first.title]})


def chapters(store: Store, book: Note) -> list[Note]:
    """The chapters in the book's order; chapter notes in the folder that the list forgot come after, by name."""
    listed = book.meta.get("chapters") or []
    listed = listed if isinstance(listed, list) else [listed]
    out: list[Note] = []
    for name in listed:
        n = store.by_title(str(name))
        if n and n is not book and n not in out:
            out.append(n)
    rest = [n for n in store.in_folder(book.folder, deep=False) if n is not book and n not in out]
    return out + sorted(rest, key=lambda n: n.title.lower())


def _write_order(store: Store, book: Note, order: list[Note]) -> Note:
    return store.set_meta(book, "chapters", [n.title for n in order])


def add_chapter(store: Store, book: Note, title: str = "") -> Note:
    order = chapters(store, book)
    title = title.strip() or f"Chapter {len(order) + 1}"
    note = store.create(title, book.folder, CHAPTER)
    _write_order(store, store.get(book.rel) or book, order + [note])
    return note


def move_chapter(store: Store, book: Note, chapter: Note, step: int) -> Note:
    order = chapters(store, book)
    i = next((k for k, n in enumerate(order) if n.rel == chapter.rel), None)
    if i is None:
        return book
    j = max(0, min(len(order) - 1, i + step))
    order.insert(j, order.pop(i))
    return _write_order(store, book, order)


def renamed(store: Store, book: Note, old: str, new: str) -> Note:
    """A chapter's new title, kept in the order."""
    listed = [new if str(x) == old else x for x in (book.meta.get("chapters") or [])]
    return store.set_meta(book, "chapters", listed)


def export_markdown(store: Store, book: Note) -> str:
    """The whole book as one Markdown file: the book's own text first, then each chapter under its title."""
    parts = [f"# {book.title}\n"]
    if book.body.strip():
        parts.append(book.body.strip() + "\n")
    for ch in chapters(store, book):
        body = ch.body.strip()
        # a chapter's own headings go one level down, under its title
        body = "\n".join(("#" + line) if line.startswith("#") else line for line in body.split("\n"))
        parts.append(f"## {ch.title}\n\n{body}\n" if body else f"## {ch.title}\n")
    return "\n".join(parts)


def build_spec(store: Store, book: Note) -> dict:
    """What Documents on the server is asked to build (a spec, so a title with a comma stays one chapter): the chapters as notes of one book."""
    return {"doc_class": "book", "title": book.title, "sources": [{"note": c.title} for c in chapters(store, book)]}


def save_export(store: Store, book: Note, target: Path) -> Path:
    target = Path(target)
    if target.suffix.lower() != ".md":
        target = target.with_suffix(".md")
    target.write_text(export_markdown(store, book), encoding="utf-8")
    return target
