"""The routers and file types of the core apps (Notebook, Library, Finance, Academic, Accounts), declared in one place so main.py names no module.

Declaration order is mount order. The citation routers come before the notebook one because the notebook router has paths that would catch theirs.
"""

from __future__ import annotations
from . import i18n

from .plugins.curotrack import db as curotrack_db, jobs as curotrack_jobs, worker as curotrack_worker  # noqa: F401  Curotrack's own database (attached to every connection) and worker
from .plugins.curosound import db as curosound_db
from .plugins.documents import db as documents_db
from .plugins.curodemic import db as curodemic_db
from .plugins.curonotes import db as curonotes_db
from .plugins.curocast import db as curocast_db
from .plugins.purse import db as purse_db  # noqa: F401  the other plugins' own databases (plugin_db)
from .plugins.curotrack import book_find, video  # noqa: F401  they register their module and schemas
from . import module_kit, modules
from .plugins.curodemic import teaching, teaching_docs
from .plugins.curosound import music, care as music_care, listening as music_listening, loudness as music_loudness
from .plugins.pineart import art, collections as art_collections  # noqa: F401  Pineart's schema (D25): art_* tables in Curo's database, as Curodav kept them
from .plugins.curodemic import academic_merge  # noqa: F401  Teaching's classes move into Academic once, at the first start after them (5.9.1)
from .plugins.documents.texign import jobs as texign_jobs  # noqa: F401  registers the Texign module, its table and its worker


def _r(path: str, name: str):
    def load():
        import importlib

        return getattr(importlib.import_module(path, __package__), name)

    return load


modules.route(music.MODULE_KEY, _r(".plugins.curosound.router", "router"))
modules.route("library", _r(".plugins.curotrack.router", "router"))
modules.route("library", _r(".plugins.curotrack.router", "pages"))
modules.route("library", _r(".plugins.curotrack.opds_router", "router"))
modules.route("library", _r(".plugins.curotrack.media_router", "router"))
modules.route("notebook", _r(".plugins.curodemic.highlights_router", "router"))
modules.route("library", _r(".plugins.curotrack.media_router", "settings_router"))
modules.route("library", _r(".plugins.curotrack.media_router", "calibre_router"))
modules.route("library", _r(".plugins.curonotes.router", "legacy_citations_router"))
modules.route("library", _r(".plugins.curonotes.router", "citations_router"))
modules.route("notebook", _r(".plugins.curodemic.sources_router", "router"))  # before the notebook router, whose /{uid} would catch /notebook/sources
modules.route("notebook", _r(".plugins.curonotes.router", "glossary_router"))
modules.route("notebook", _r(".plugins.curonotes.export_router", "router"))
modules.route("notebook", _r(".routers.notebook_markdown", "router"))
modules.route("notebook", _r(".plugins.curonotes.router", "router"))
modules.route("notebook", _r(".plugins.curonotes.router", "field_settings_router"))
modules.route("notebook", _r(".plugins.curonotes.router", "frontmatter_settings_router"))
modules.route("texign", _r(".plugins.documents.texign.router", "router"))
modules.route("texign", _r(".plugins.documents.texign.api", "router"))
modules.route("texign", _r(".plugins.documents.texign.page", "router"))
modules.route("texign", _r(".routers.settings_apps", "pdf_router"), guard=False)  # before Texign's /{view}
modules.route("texign", _r(".routers.settings_apps", "moved_router"), guard=False)
modules.route("texign", _r(".plugins.documents.texign.page", "settings_router"))
modules.route("texign", _r(".routers.settings_apps", "documents_router"))
modules.route("notebook", _r(".routers.settings_apps", "feeds_router"), guard=False)
modules.route("finance", _r(".plugins.purse.router", "router"))
modules.route("finance", _r(".plugins.purse.router", "settings_router"))
modules.route("finance", _r(".plugins.purse.router", "old_settings_router"), guard=False)
modules.route("library", _r(".routers.explorer_books", "router"))
modules.route("notebook", _r(".routers.explorer_files", "router"), guard=False)
modules.route("feeds", _r(".plugins.curocast.router", "router"))
modules.route("pineart", _r(".plugins.pineart.router", "router"))
modules.route("notebook", _r(".routers.settings_sidebar", "router"), guard=False)
modules.route("notebook", _r(".routers.explorer_open", "router"), guard=False)
modules.route("notebook", _r(".routers.explorer", "router"), guard=False)  # lists notes and entries of whichever of Notebook and Library is on


def _explorer_redirect(path, params):
    from .routers.explorer import legacy_page

    return legacy_page(path, params)


modules.redirect(_explorer_redirect)
for _name in ("app_router", "router", "legacy_router", "old_app_router", "notes_router"):
    modules.route("academic", _r(".plugins.curodemic.university", _name), guard=False)  # these routers check the module themselves
for _name in ("router", "legacy_router"):
    modules.route("academic", _r(".plugins.curodemic.university_discipline", _name), guard=False)
modules.route("teaching", _r(".plugins.curodemic.teaching_router", "router"))
modules.route("teaching", _r(".plugins.curodemic.teaching_router", "settings_router"))
modules.route("library", _r(".routers.settings_libraries", "router"), guard=False)
for _name in ("router", "settings_router"):
    modules.route(music.MODULE_KEY, _r(".plugins.curosound.music_router", _name))

for _file_type in (
    modules.FileType("note", "Note", "notebook", (".cnote",), "notebook", "editor"),
    modules.FileType("markdown", "Markdown", "notebook", (".md",), "file-text", "editor"),
    modules.FileType("pdf", "PDF", "notebook", (".pdf",), "file-text", "pdf"),
    modules.FileType("book", "Book", "library", (".epub", ".mobi"), "book", "reader"),
    modules.FileType("image", "Image", "library", (".jpg", ".jpeg", ".png", ".svg", ".webp"), "image", "image"),
    modules.FileType("audio", "Audio", music.MODULE_KEY, (".mp3", ".flac", ".wav", ".ogg"), "music", "audio"),
    modules.FileType("video", "Video", "library", (".mp4", ".mkv", ".webm"), "film", "video"),
):
    modules.register_file_type(_file_type)


def _library_search(conn, q, limit):
    from . import db

    needle = q.lower()
    hits = [c for c in db.list_citations(conn) if needle in (c.get("title") or "").lower()][:limit]
    return [{"title": c["title"], "url": f"/plack?open={c['uid']}", "subtitle": "Tracker"} for c in hits]


def _finance_search(conn, q, limit):
    from .plugins.purse import finance

    rows = finance.list_transactions(conn, {"q": q, "sort": "date", "dir": "desc"}, limit=limit)
    return [{"title": t.get("description") or "Transaction", "url": f"/finance/transactions/{t['uid']}/edit", "subtitle": "Finance · " + (t.get("date") or "")} for t in rows]


modules.search_provider("library", _library_search)
modules.search_provider("finance", _finance_search)

