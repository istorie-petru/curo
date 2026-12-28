"""The explorer's frame around an opened file: the folder tree in the sidebar, open at the file's folder, and the address bar
with the file's real path. Notes, books and the viewers all open inside it (routers/explorer_open.py).

Feature document: docs/canon.md (5. Files, volumes and Syncthing)
"""

from __future__ import annotations

import sqlite3
from typing import Any
from urllib.parse import quote, urlencode

from . import explorer_files
from .plugins.curonotes import interface as notes_interface


def url(rel: str) -> str:
    return "/explorer/open/" + quote(rel)


def folder_of(rel: str) -> str:
    parent = rel.rsplit("/", 1)[0] if "/" in rel else ""
    return "files:" + parent if parent else "files"


def context(conn: sqlite3.Connection, rel: str) -> dict[str, Any]:
    """What a page needs to sit in the frame: base.html draws the tree, the header draws the address bar."""
    folder = folder_of(rel)
    parent = explorer_files._rel(folder)
    path = [dict(c) for c in explorer_files.path_crumbs(folder, conn)]
    path[-1]["href"] = "/explorer?" + urlencode({"folder": folder})
    path.append({"name": rel.rsplit("/", 1)[-1], "href": ""})
    return {"folder": folder, "explorer_frame": {
        "rel": rel, "folder": folder, "folder_href": "/explorer?" + urlencode({"folder": folder}), "path": path,
        "tree": {"disk": explorer_files.tree_nodes(conn, "", parent, 1)}, "tree_current": parent}}


def item(conn: sqlite3.Connection, rel: str) -> dict[str, Any] | None:
    """The file as its folder lists it: what it is (a note, a library book, a plain file) and which viewer shows it."""
    return next((i for i in explorer_files.items(conn, folder_of(rel)) if i["uid"] == rel), None)


def note_path(conn: sqlite3.Connection, uid: str) -> str:
    return notes_interface.file_path(conn, uid)


def book_path(conn: sqlite3.Connection, citation_uid: str) -> str:
    """The book file of a library entry in Collections/Books, the first one the folders list."""
    from .plugins.curotrack import book_store

    return next((path for path, uid in book_store.files_by_path(conn, "Collections/Books").items() if uid == citation_uid), "")
