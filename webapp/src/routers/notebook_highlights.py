"""Curodemic's highlights (István 2026-12-25: Curodemic owns highlights, citing and sources): the Highlights page beside Notes,
Entries and Sources, "send to note" for one highlight, and the note editor's picker that puts one into a Quote block with its
citation. All of it is shown only while Curodemic's citation system is on (plugins.PAGES); the readers keep highlighting when
it is off (book_annotations.py).
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from .. import citation_formats, db, book_highlight_notes, book_annotations, notebook_page
from ..deps import get_db, templates

router = APIRouter(prefix="/notebook/highlights", tags=["notebook-highlights"])


def _plain(markup: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", markup or "")).strip()


def _with_citations(conn, found: dict) -> dict:
    notes: dict[str, str] = {}
    for item in found["items"]:
        uid = item["citation_uid"]
        if uid not in notes:
            c = db.get_citation(conn, uid)
            notes[uid] = _plain(citation_formats.footnote(c)) if c else item["title"]
        item["citation"] = notes[uid]
    return found


SHOW = (("", "All"), ("notes", "With a note"), ("waiting", "Not in a note yet"))


@router.get("")
def highlights_page(request: Request, q: str = "", color: str = "", show: str = "", conn=Depends(get_db)):
    """Every highlight from every book, newest book first, grouped by book: a row opens the book at the highlight, its menu sends it
    to the book's highlights note (or opens that note) and changes its colour."""
    found = book_annotations.search(conn, q, colors=[color] if color in book_annotations.COLORS else None, only_notes=show == "notes", limit=500)
    items = book_highlight_notes.marked(conn, found["items"])
    if show == "waiting":  # not in their book's note yet: the ones to send
        items = [h for h in items if not h["in_note"]]
        found["total"] -= len(found["items"]) - len(items)
    groups: list[dict] = []
    by_book: dict[str, dict] = {}
    for item in items:  # newest first, so a book's place is that of its newest highlight
        book = by_book.get(item["citation_uid"])
        if book is None:
            book = by_book[item["citation_uid"]] = {"uid": item["citation_uid"], "title": item["title"], "items": [],
                                                    "note_uid": book_highlight_notes.note_uid(conn, item["citation_uid"])}
            groups.append(book)
        book["items"].append(item)
    for book in groups:
        book["items"].sort(key=lambda h: (h["section"], h["created_at"]))  # in the book, they read in its order
    return templates.TemplateResponse("notebook_highlights_page.html", {
        "request": request, "active_tab": "notebook", "crumbs": [{"url": "/notebook", "name": "Notebook"}], "groups": groups,
        "total": found["total"], "shown": len(items), "q": q, "color": color, "show": show,
        "filters": [{"name": "color", "label": "Colour", "value": color, "options": [("", "Any colour")] + [(c, c.capitalize()) for c in book_annotations.COLORS]},
                    {"name": "show", "label": "Show", "value": show, "options": list(SHOW)}],
        "nb_tabs": notebook_page.app_tabs(conn, "highlights")})


@router.post("/{aid}/send")
def send_to_note(aid: str, conn=Depends(get_db)):
    """Sends one highlight to its book's highlights note (made with the first one); answers the note's uid."""
    try:
        note = book_highlight_notes.send(conn, aid)
    except LookupError:
        raise HTTPException(404) from None
    except PermissionError:
        raise HTTPException(404) from None  # Curodemic is off: its pages answer "not found" too
    return JSONResponse({"note_uid": note})


@router.get("/pick")
def highlights_modal(request: Request, q: str = "", book: list[str] = Query([]), color: list[str] = Query([]), notes: str = "", conn=Depends(get_db)):
    found = _with_citations(conn, book_annotations.search(conn, q, book, color, bool(notes)))
    return templates.TemplateResponse("notebook_highlights_modal.html", {
        "request": request, "items": found["items"], "total": found["total"], "q": q,
        "book_items": [{"uid": b["uid"], "name": f"{b['title']} ({b['n']})"} for b in book_annotations.books_with_highlights(conn)],
        "colors": [{"uid": c, "name": c.capitalize()} for c in book_annotations.COLORS], "selected_books": book, "selected_colors": color, "only_notes": bool(notes),
    })


@router.get("/pick/list")
def highlights_list(request: Request, q: str = "", book: list[str] = Query([]), color: list[str] = Query([]), notes: str = "", conn=Depends(get_db)):
    found = _with_citations(conn, book_annotations.search(conn, q, book, color, bool(notes)))
    return templates.TemplateResponse("_notebook_highlights_list.html", {"request": request, "items": found["items"], "total": found["total"]})


@router.post("/attach")
def attach_citation(notebook_uid: str = Form(""), citation_uid: str = Form(""), conn=Depends(get_db)):
    """Adds the book to the document's bibliography when it is not there yet (the quote's source)."""
    if db.get_citation_raw(conn, citation_uid) is None or db.get_notebook_document(conn, notebook_uid) is None:
        raise HTTPException(404)
    have = {c["citation_uid"] if "citation_uid" in c else c["uid"] for c in db.list_notebook_citations(conn, notebook_uid)}
    if citation_uid not in have:
        db.attach_notebook_citation(conn, notebook_uid, citation_uid, position=len(have))
    return JSONResponse({"ok": True})
