"""What the Explorer's New menus offer to make, decided in one place.

In α, a volume and the Templates folder: a folder, one blank file of each kind (Markdown, text, table, bibliography,
LaTeX; in α the Notebook's note stands in for the Markdown file), the person's own templates (two Markdown entries at
most) and an upload. The apps' own folders (Books, Music...) offer what their app takes, and the Files root offers nothing. A right click on
a folder row offers what the folder offers.
Feature document: docs/canon.md (5. Files, volumes and Syncthing)
"""

from __future__ import annotations
from . import i18n

from urllib.parse import parse_qs, urlencode, urlsplit

from . import explorer, explorer_files, modules, volumes


def _on(module: str) -> bool:
    return not module or modules.is_enabled(module)


def _note(space: str = "", tag: str = "") -> dict:
    params = {"label": space} | ({"tag": tag} if tag else {}) if space and space != explorer.UNFILED else {}
    return {"href": "/notebook/new" + ("?" + urlencode(params) if params else ""), "label": "Note" + (" in " + (tag or space) if params else ""), "icon": "notebook"}


def _entry(kind: str = "", space: str = "") -> dict:
    params = {k: v for k, v in (("type", kind), ("space", space if space != explorer.UNFILED else "")) if v}
    return {"href": "/library/new" + ("?" + urlencode(params) if params else ""), "label": "Add to the library", "icon": "library"}


BOOKS = _entry("book")
CONTACT = {"href": "/contacts/new", "label": "Contact", "icon": "user-plus"}
JOURNAL = {"form_action": "/notebook/journal/week", "label": "This week's journal", "icon": "calendar"}
GLOSSARY = {"href": "/notebook/glossary/new?return_to=/explorer", "label": "Glossary entry", "icon": "tag"}
FINANCE_ACCOUNT = {"href": "/finance/accounts/new", "label": "Finance account", "icon": "wallet"}


def _transaction(account: str = "") -> dict:
    return {"href": "/finance/transactions/new" + ("?" + urlencode({"account": account}) if account else ""), "label": "Transaction", "icon": "receipt"}


def _upload(path: str, label: str) -> dict:
    return {"href": "/explorer/files/upload?" + urlencode({"path": path}), "label": label, "icon": "upload"}


def _folder(rel: str) -> dict:
    return {"href": "/explorer/files/new-folder?" + urlencode({"path": rel}), "label": i18n.N_("Folder"), "icon": "folder-plus"}


def _note_here(rel: str) -> dict:
    """A note made in this folder of α: its file starts here (notes_files.place)."""
    return {"href": "/notebook/new?" + urlencode({"folder": rel.strip("/")}), "label": "Note", "icon": "notebook"}


def _collection(name: str, rel: str) -> list[dict]:
    """The Collections folder `name`, at any depth inside it (`rel` is the folder)."""
    return []


def _collections_root() -> list[dict]:
    made = [_note()] if _on("notebook") else []
    made += [BOOKS] if _on("library") else []  # songs, books and films are added in their players (MG-6)
    return made


MARKDOWN_MOST = 2  # Markdown entries in one New menu: the blank file (a note in α) and one template of the person's own


def _kinds(rel: str, alpha: bool) -> list[dict]:
    """One blank file per kind. In α a Markdown file is a note, so the Notebook's Note stands in for it when it is on."""
    note = alpha and _on("notebook")
    return ([_note_here(rel)] if note else []) + [
        {"href": "/explorer/files/new?" + urlencode({"path": rel, "kind": k["kind"]}), "label": k["name"], "icon": k["icon"]}
        for k in explorer_files.KINDS if not (note and k["kind"] == "md")]


def _plain_files(rel: str, folders: bool, templates: tuple, alpha: bool = False) -> list[dict]:
    made = _kinds(rel, alpha)
    markdown = 1
    for t in templates:
        if t["path"].lower().endswith(".md"):
            if markdown >= MARKDOWN_MOST:
                continue
            markdown += 1
        made.append({"href": "/explorer/files/new?" + urlencode({"path": rel, "template": t["path"]}), "label": t["name"].rsplit("/", 1)[-1], "icon": t["icon"]})
    return ([_folder(rel)] if folders else []) + made + [_upload(rel, "Upload files")]


def offers(folder: str, space: str, tag: str, kind: str, rel: str, writable: bool, folders: bool = False, templates: tuple = ()) -> list[dict]:
    """The entries of the New menu for a folder: `folder` is its key, `rel` its path when it is a file folder."""
    top = folder.split(":")[0]
    if folder == "files" or folder.startswith("files:"):
        parts = [p for p in rel.strip("/").split("/") if p]
        if not parts:
            return []
        if volumes.in_alpha(rel):
            return _plain_files(rel, folders, templates, alpha=True)
        if parts[0] == "Collections":
            return _collections_root() if len(parts) == 1 else ([_folder(rel)] if folders else []) + _collection(parts[1], rel)
        return _plain_files(rel, folders, templates) if writable else []
    if top == "journal":
        return [JOURNAL]
    if top == "terms":
        return [GLOSSARY]
    if top in ("notebook", "templates", "pinned", "recent"):
        return [_note(), JOURNAL]
    if top in ("library", "lib"):
        return [_entry(folder.split(":", 2)[2] if folder.startswith("library:type:") else "")]
    if top == "contacts":
        return [CONTACT]
    if top == "finance":
        return [_transaction(folder[len("finance:acct:"):] if folder.startswith("finance:acct:") else ""), FINANCE_ACCOUNT] if _on("finance") else []
    if folder:
        return []
    if kind:
        return [_entry(kind, space)]
    return [_note(space, tag), _entry("", space)]


def for_rows(rows: list[dict]) -> list[dict]:
    """Each folder row says what can be made in it, for its right-click menu: the same offers as a right click inside it."""
    for row in rows:
        query = parse_qs(urlsplit(row.get("href") or "").query)

        def one(name: str) -> str:
            return (query.get(name) or [""])[0]

        key = one("folder")
        files = key == "files" or key.startswith("files:")
        rel = explorer_files._rel(key) if files else ""
        offered = offers(key, one("space"), one("tag"), one("kind"), rel, files and explorer_files.writable(rel), files and explorer_files.custom_area(rel))
        row["new"] = [{"href": o["href"], "label": o["label"], "icon": o["icon"]} for o in offered if o.get("href")]
    return rows


def window_kinds(conn, rel: str) -> tuple[list[dict], list[dict]]:
    """The New window of a file folder (UP-1): its kinds as tabs, Folder | Note | File | Upload, each that kind's own window, and the
    File window's choices (one blank file per kind and the person's templates), each the address of its own New file window.
    Only what the folder's New menu offers: an app folder or a folder that cannot be written has fewer or none."""
    made = offers("files:" + rel, "", "", "", rel, explorer_files.writable(rel), explorer_files.custom_area(rel),
                  tuple(explorer_files.templates(conn)) if explorer_files.writable(rel) else ())
    files = [m for m in made if m.get("href", "").startswith("/explorer/files/new?")]
    tabs = [{"key": "folder", **m} for m in made if m.get("href", "").startswith("/explorer/files/new-folder")]
    tabs += [{"key": "note", **m, "label": i18n.N_("Note")} for m in made if m.get("href", "").startswith("/notebook/new")]
    if files:
        tabs.append({"key": "file", "href": files[0]["href"], "label": i18n.N_("File"), "icon": "file-plus"})
    tabs += [{"key": "upload", **m, "label": i18n.N_("Upload")} for m in made if m.get("href", "").startswith("/explorer/files/upload")]
    return tabs, [{"uid": m["href"], "name": m["label"]} for m in files]
