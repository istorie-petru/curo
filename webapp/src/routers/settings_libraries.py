"""The music folder (Settings > Library) and the Syncthing that brings music and the Calibre library from the user's computer (Settings > Connections)."""

from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse

from .. import files_tree, sync_computers, sync_fuse
from ..plugins.curotrack import media_books
from ..plugins.curosound import music
from .. import syncthing_service as st
from ..deps import get_db

router = APIRouter(prefix="/settings/libraries", tags=["settings"])


def _back(**msg) -> RedirectResponse:
    return RedirectResponse("/settings/connections" + ("?" + urlencode(msg) if msg else ""), status_code=303)


def _db_path(request: Request):
    return request.app.state.settings.db_path


def _day(epoch) -> str:
    from datetime import datetime

    return datetime.fromtimestamp(epoch).date().isoformat() if epoch else ""


def _sync_prefs(conn) -> dict:
    from .. import sync_engine

    return sync_engine.prefs(conn)


def library_context(request: Request, conn) -> dict:
    """What Settings, Library shows about the music folder and the sync (templates/_library_sync.html)."""
    folder = music.folder()
    place = music.place()
    return {"music_folder": folder, "music_link": place.resolve() if place.is_symlink() else None, "music_counts": music.counts(conn),
            "music_reader": music.reader() is not None, "sync": st.status(conn, _db_path(request)), "sync_prefs": _sync_prefs(conn), "local": files_tree.linking(),
            "kinds": [{"uid": k, "name": st.TARGETS[k][0]} for k in st.OFFERED],
            "sync_computers": [{"id": k, **v, "last_day": _day(v.get("last_seen"))} for k, v in sync_computers.computers(conn).items()],
            "sync_trips": [{"id": k, **v} for k, v in sync_fuse.trips(conn).items()],
            "sync_pair_code": sync_computers.shown_code(), "sync_home_address": sync_computers.home_address(request)}


@router.get("/sync")
def sync_modal(request: Request, conn=Depends(get_db)):
    from ..deps import templates

    return templates.TemplateResponse("settings_library_sync_modal.html", {"request": request, **library_context(request, conn)})


@router.get("")
def libraries_page():
    return RedirectResponse("/settings/web-apps/plack", status_code=303)  # folded into Settings > Web apps > Curotrack


@router.post("/syncthing")
def syncthing_switch(request: Request, on: str = Form(""), conn=Depends(get_db)):
    try:
        if on == "1":
            st.start(conn, _db_path(request))
        else:
            st.stop(conn)
    except st.SyncthingError as exc:
        return _back(error=str(exc))
    return _back(note="The sync engine is running" if on == "1" else "The sync engine is stopped")


@router.post("/sync-engine")
def sync_engine_pref(key: str = Form(""), value: str = Form(""), conn=Depends(get_db)):
    """One Sync engine setting (sync_engine.py): saved, then laid on the engine at once when it runs."""
    from .. import sync_engine

    try:
        sync_engine.save(conn, key, value or "0")
        if st.running(conn):
            sync_engine.apply(conn)
    except ValueError as exc:
        return _back(error=str(exc))
    except st.SyncthingError as exc:
        return _back(error=str(exc))
    return _back(note="Saved")


@router.post("/sync-engine/do")
def sync_engine_do(action: str = Form(""), conn=Depends(get_db)):
    """Check every folder now, or pause and resume every computer at once."""
    from .. import sync_engine

    try:
        if action == "scan":
            sync_engine.scan_all(conn)
        elif action in ("pause", "resume"):
            sync_engine.pause_all(conn, action == "pause")
        else:
            return _back(error="Unknown action")
    except st.SyncthingError as exc:
        return _back(error=str(exc))
    return _back(note={"scan": "Checking every folder", "pause": "Sync paused", "resume": "Sync resumed"}[action])


@router.post("/device")
def device(request: Request, device: str = Form(""), name: str = Form(""), action: str = Form("accept"), conn=Depends(get_db)):
    try:
        if action == "remove":
            st.remove_device(conn, device)
        else:
            st.accept_device(conn, device.strip(), name)
    except st.SyncthingError as exc:
        return _back(error=str(exc))
    return _back(note="Computer removed" if action == "remove" else "Computer paired. Now share your folders from it.")


@router.post("/folder")
def folder(request: Request, folder: str = Form(""), device: str = Form(""), kind: str = Form(""), action: str = Form("accept"), conn=Depends(get_db)):
    db_path = _db_path(request)
    try:
        if action == "remove":
            st.remove_folder(conn, folder, db_path)
        else:
            st.accept_folder(conn, db_path, folder, device, kind)
            if kind == "calibre":
                kept = media_books.use_synced_library(conn, st.target(db_path, "calibre"))
                if kept:
                    return _back(note=f"The folder is syncing, but Curodesk still reads the books in {kept}. To use the synced ones, set the Library folder to {st.target(db_path, 'calibre')}")
    except st.SyncthingError as exc:
        return _back(error=str(exc))
    return _back(note="Syncing stopped; the files already here stay" if action == "remove" else "The folder is syncing")


@router.post("/resume")
def resume(folder: str = Form(""), conn=Depends(get_db)):
    """A folder paused while files moved (syncthing_hold.py), or by hand, syncs again."""
    from .. import syncthing_hold

    try:
        syncthing_hold.resume(conn, folder)
    except st.SyncthingError as exc:
        return _back(error=str(exc))
    return _back(note="Syncing again")


@router.get("/volume")
def volume_modal(request: Request, folder: str = "", device: str = "", action: str = "accept", conn=Depends(get_db)):
    from ..deps import templates

    sync = st.status(conn, _db_path(request))
    offer = next((f for f in sync["pending_folders"] if f["id"] == folder and f["device"] == device), {})
    name = st.volumes(conn).get(folder, {}).get("name", "") if action == "rename" else offer.get("label", folder)
    return templates.TemplateResponse("settings_volume_modal.html", {"request": request, "action": "rename" if action == "rename" else "accept", "folder": folder,
                                                                    "device": device, "name": name, "label": offer.get("label", folder),
                                                                    "device_name": offer.get("device_name", "your device")})


@router.post("/volume")
def volume(request: Request, folder: str = Form(""), device: str = Form(""), name: str = Form(""), action: str = Form("accept"), conn=Depends(get_db)):
    """Volumes: take an offered folder as one, rename, sync direction, share with another device, stop, or ignore an offer."""
    db_path = _db_path(request)
    try:
        if action == "rename":
            note = "Renamed to " + st.rename_volume(conn, folder, name)
        elif action in ("both", "receive"):
            st.set_volume_direction(conn, folder, action == "receive")
            note = "Syncs both ways" if action == "both" else "Only receives from the devices"
        elif action == "share-home":
            st.share_home(conn, device)
            note = "Home is offered to that device. Accept it there, in Syncthing"
        elif action == "share":
            st.add_volume_device(conn, folder, device)
            note = "The volume is shared with that device too"
        elif action == "stop":
            moved = st.remove_folder(conn, folder, db_path)
            note = "Syncing stopped" + ("; the files are in " + moved if moved else "")
        elif action == "ignore":
            st.ignore_folder(conn, folder, device, name)
            note = "That folder is no longer offered"
        else:
            note = "Syncing as the volume " + st.accept_volume(conn, db_path, folder, device, name)
    except st.SyncthingError as exc:
        return _back(error=str(exc))
    files_tree.kick(conn)
    return _back(note=note)


@router.post("/pair-code")
def pair_code(conn=Depends(get_db)):
    """A one-time code for connecting a computer in person (sync_computers.py): typed into Curo on it, on the home network."""
    sync_computers.new_code(conn)  # shown from memory (sync_computers.shown_code), never in the address
    return RedirectResponse("/settings/libraries/pair-code", status_code=303)


@router.get("/pair-code")
def pair_code_modal(request: Request):
    """The code and the address to type on the computer, in a window of their own (Settings audit 3: connecting opens a window)."""
    from ..deps import templates

    return templates.TemplateResponse("settings_computer_code_modal.html", {
        "request": request, "code": sync_computers.shown_code(), "home_address": sync_computers.home_address(request)})


@router.post("/computer-remove")
def computer_remove(computer: str = Form(""), conn=Depends(get_db)):
    gone = sync_computers.remove(conn, computer)
    return _back(note=f"{gone['name']} is disconnected" if gone else "Already removed")


@router.post("/fuse")
def fuse_answer(folder: str = Form(""), answer: str = Form("yes"), conn=Depends(get_db)):
    """The answer to a folder the server's fuse paused: keep what the device did, or restore from the Bin."""
    try:
        return _back(note=sync_fuse.resolve(conn, folder, "restore" if answer == "restore" else "yes"))
    except st.SyncthingError as exc:
        return _back(error=str(exc))
