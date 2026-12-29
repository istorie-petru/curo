"""Folder sync over /api/v1, for Curo for GNOME: the desktop pairs its own Syncthing with the server's and has the server share
its folders, without the user ever opening Syncthing. The server side is the Syncthing that Settings > Connections drives
(syncthing_service.py).

- GET  /api/v1/sync           -> the server's Syncthing: running, device id, sync port, paired devices, folders
- POST /api/v1/sync/start     -> {running}
- POST /api/v1/sync/devices   {device_id, name}          -> {paired}
- POST /api/v1/sync/folders   {folder_id, device_id, kind | volume}  -> {folder_id, name}   a folder the desktop offers, taken
- POST /api/v1/sync/share     {kind, device_id}          -> {folder_id, label, receive_only}  a server folder (or α) offered to it
- POST /api/v1/sync/pair      {code, password, name, public_key, syncthing_id, folders}  -> {computer_id, ...}  home network only
- POST /api/v1/sync/rsync/key {public_key} -> {rsync}   this computer's ed25519 key for the one-way mirrors (D33), replacing any
- GET  /api/v1/sync/rsync     -> {modules: {music|books|films: {files, bytes, updated_at}}, reachable_port}
- GET  /api/v1/sync/challenge -> {challenge}   for a paired computer (X-Curo-Computer), single use, one minute
- GET  /api/v1/sync/trips, POST /api/v1/sync/trips/{folder_id}/{yes|restore}   the server's fuse (sync_fuse.py)
- GET  /api/v1/sync/bin?folder_id=, POST /api/v1/sync/bin/restore {folder_id, since}   the Curo Bin, 90 days
- GET  /api/v1/sync/volumes, POST /api/v1/sync/volumes/{folder_id}/rename {name}, POST .../join {device_id}   volumes across
  computers: rename one this computer has (FS-14), join one made elsewhere (FS-15, needs "volumes" among its folders)

Sealed shut (canon 5.1, roadmap FS-8): no bearer token reaches these, whatever its scopes. Only a computer paired in person on
the home network (sync_computers.py), signing a fresh challenge with its own device key, does. Everything else answers the
same plain 404 as a missing page, so nobody can tell the routes are here (no token and no signature gets the 401 of every
API address).
canon: 23. Spheres and the ecosystem (Curo for GNOME)
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import Depends, HTTPException, Request

from .. import access_tokens, api_activity, api_auth, api_contract, mirror, sync_computers, sync_fuse
from .. import syncthing_service as st
from ..api_contract import takes
from ..api_models import bodies_sync, bodies_sync_pairing
from ..api_models.sync import SyncFolder, SyncPaired, SyncRunning, SyncShared, SyncStatus
from ..api_models.sync_pairing import (SyncAnswered, SyncBin, SyncChallenge, SyncComputerPaired, SyncExpected, SyncLeft, SyncMirrors,
                                      SyncRestored, SyncRsyncKeyed, SyncHello, SyncTrips, SyncVolume, SyncVolumes)
from ..deps import get_db
from ..log import get_logger

logger = get_logger(__name__)
router = api_contract.router("/api/v1/sync")
# Syncthing's device id: eight groups of seven base32 letters and digits, with dashes.
DEVICE_ID = re.compile(r"^[A-Z2-7]{7}(-[A-Z2-7]{7}){7}$")


MISSING = HTTPException(404, detail="Not Found")


async def sealed(request: Request, conn=Depends(get_db)) -> dict[str, Any]:
    """The paired computer that signed this call (FS-8), or a refusal: no token and no signature is the 401 of every API address;
    a real token whatever its scopes, or a signature that does not check out, is the plain 404 of a missing page."""
    if request.headers.get("x-curodav-computer"):
        try:
            return sync_computers.verify(conn, request, await request.body())
        except sync_computers.Refused:
            raise MISSING from None
    api_auth.authenticate(request, conn, None)
    raise MISSING


def _own_device(computer: dict[str, Any], device_id: str) -> str:
    """A computer pairs and shares only its own Syncthing device."""
    if device_id != computer.get("syncthing_id"):
        raise MISSING
    return device_id


def _db_path(request: Request):
    return request.app.state.settings.db_path


def _log(conn, token: dict[str, Any], request: Request) -> None:
    if token.get("computer_id"):
        logger.info("Sync: %s %s by %s", request.method, request.url.path, token.get("name"))
        return
    what, where = api_activity.describe_request(conn, request.method, request.url.path, "")
    access_tokens.log_activity(conn, token["uid"], "api", what, where)


def _device(value: Any) -> str:
    device_id = str(value or "").strip().upper()
    if not DEVICE_ID.match(device_id):
        raise HTTPException(422, detail={"error": "invalid", "message": "device_id must be a Syncthing device ID"})
    return device_id


def _run(run, *args, **kwargs):
    try:
        return run(*args, **kwargs)
    except st.SyncthingError as exc:
        raise HTTPException(409, detail={"error": "sync", "message": str(exc)}) from None


@router.get("", response_model=SyncStatus, operation_id="syncStatus")
def sync_status(request: Request, conn=Depends(get_db), token=Depends(sealed)):
    out = st.status(conn, _db_path(request))
    return {"running": out["running"], "installed": out["installed"], "device_id": out["device_id"], "sync_port": st.sync_port(),
            "devices": out["devices"], "folders": out["folders"], "home_shared": out["home_shared"], "error": out["error"],
            "kinds": [{"kind": k, "name": st.TARGETS[k][0]} for k in st.OFFERED]}


@router.post("/start", response_model=SyncRunning, operation_id="syncStart")
def sync_start(request: Request, conn=Depends(get_db), token=Depends(sealed)):
    """Starts the server's Syncthing; it stays on, as the switch in Settings does."""
    if not st.running(conn):
        _run(st.start, conn, _db_path(request))
    _log(conn, token, request)
    return {"running": st.running(conn)}


@router.post("/devices", response_model=SyncPaired, operation_id="syncPairDevice")
def sync_pair_device(request: Request, body: takes(bodies_sync.SyncDeviceBody), conn=Depends(get_db), token=Depends(sealed)):
    device_id = _own_device(token, _device(body.get("device_id")))
    _run(st.accept_device, conn, device_id, str(body.get("name") or "Curodesk for GNOME")[:80])
    _log(conn, token, request)
    return {"paired": device_id}


@router.post("/folders", response_model=SyncFolder, operation_id="syncAcceptFolder")
def sync_accept_folder(request: Request, body: takes(bodies_sync.SyncFolderBody), conn=Depends(get_db), token=Depends(sealed)):
    """Takes a folder a paired device offers: as a library kind (music, calibre, pineart...) or, with `volume`, as a volume."""
    folder_id, device_id = str(body.get("folder_id") or "").strip(), _own_device(token, _device(body.get("device_id")))
    kind, volume = str(body.get("kind") or ""), str(body.get("volume") or "").strip()
    if not folder_id or not (kind or volume):
        raise HTTPException(422, detail={"error": "invalid", "message": "folder_id and kind or volume are needed"})
    if volume:
        name = _run(st.accept_volume, conn, _db_path(request), folder_id, device_id, volume)
    else:
        _run(st.accept_folder, conn, _db_path(request), folder_id, device_id, kind)
        name = st.TARGETS[kind][0]
    _log(conn, token, request)
    return {"folder_id": folder_id, "name": name}


@router.post("/share", response_model=SyncShared, operation_id="syncShare")
def sync_share(request: Request, body: takes(bodies_sync.SyncShareBody), conn=Depends(get_db), token=Depends(sealed)):
    """Shares the server's Music, Books, Notes, Videos, Pineart or Photos folder, or with kind "home" α, with a paired device."""
    kind, device_id = str(body.get("kind") or ""), _own_device(token, _device(body.get("device_id")))
    if not sync_computers.may_sync(token, kind):
        raise MISSING
    out = _run(st.share_kind, conn, _db_path(request), kind, device_id)
    _log(conn, token, request)
    return out


# ---------------------------------------------------------------- in-person pairing (sync_computers.py)
def _not_at_home(request: Request, conn=Depends(get_db)) -> None:
    """Checked before the body is read: from outside the home network the pairing address answers like any API address."""
    if not sync_computers.at_home(request):
        _refuse(request, conn)


def _refuse(request: Request, conn) -> None:
    """The answer of any API address to this caller: the 401 without a token, the plain 404 of a missing page with one."""
    api_auth.authenticate(request, conn, None)
    raise MISSING


@router.post("/pair", response_model=SyncComputerPaired, operation_id="syncPairComputer")
def sync_pair_computer(request: Request, body: takes(bodies_sync_pairing.SyncPairBody, optional=True) = None, conn=Depends(get_db)):
    """Home network only, with the one-time code from Settings, Connections and the account password. A refusal, for whatever
    reason, is the answer of any API address (`_refuse`), so it says nothing about why. Asked through the public address with
    the right code and password, it answers 409 not_home with where the server is at home (sync_computers.directions)."""
    try:
        if not sync_computers.at_home(request):
            where = sync_computers.directions(conn, request.app.state.settings, request, body or {})
            raise HTTPException(409, detail={"error": "not_home", "message": "Pairing happens at home: connect to the home address",
                                             "current": where})
        return _run(sync_computers.pair, conn, request.app.state.settings, request, body or {})
    except sync_computers.Refused:
        _refuse(request, conn)


@router.get("/hello", response_model=SyncHello, operation_id="syncHello")
def sync_hello(request: Request, nonce: str = "", conn=Depends(get_db), _home=Depends(_not_at_home)):
    """Home network only: this server's proof for a nonce, so a computer knows the home address is the server it asked
    through the domain before it sends the password there."""
    if not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise HTTPException(422, detail={"error": "invalid", "message": "nonce: 32 hex characters"})
    return {"proof": sync_computers.proof(conn, nonce)}


@router.get("/challenge", response_model=SyncChallenge, operation_id="syncChallenge")
def sync_challenge(request: Request, conn=Depends(get_db)):
    """A fresh challenge, only for a computer on the list (X-Curo-Computer)."""
    if request.headers.get("x-curodav-computer", "") not in sync_computers.computers(conn):
        api_auth.authenticate(request, conn, None)
        raise MISSING
    return {"challenge": sync_computers.challenge()}


@router.post("/leave", response_model=SyncLeft, operation_id="syncLeave")
def sync_leave(conn=Depends(get_db), token=Depends(sealed)):
    """Disconnect on the computer: off the list, its API connection and its Syncthing device gone, as Remove in Settings does."""
    return {"left": sync_computers.remove(conn, token["computer_id"]) is not None}


# ---------------------------------------------------------------- the one-way mirrors (D33)
@router.post("/rsync/key", response_model=SyncRsyncKeyed, operation_id="syncRsyncKey")
def sync_rsync_key(request: Request, body: takes(bodies_sync_pairing.SyncRsyncKeyBody, optional=True) = None, conn=Depends(get_db),
                   token=Depends(sealed)):
    """This computer's ed25519 key for reading Music, Books and Films over SSH, in place of any earlier one. From then on it
    leaves the Syncthing folders that brought them (its files stay); older desktops that never sent a key keep those."""
    db_path = request.app.state.settings.db_path
    try:
        mirror.set_key(db_path, token["computer_id"], str((body or {}).get("public_key") or ""))
    except mirror.BadKey as exc:
        raise HTTPException(422, detail={"error": "invalid", "message": str(exc)}) from None
    if token.get("syncthing_id"):
        try:
            st.leave_one_way(conn, db_path, token["syncthing_id"])
        except st.SyncthingError:
            logger.warning("Syncthing did not answer; %s keeps its music, books and films folders for now", token["computer_id"])
    return {"rsync": mirror.target(request.app.state.settings.db_path)}


@router.get("/rsync", response_model=SyncMirrors, operation_id="syncRsyncStatus")
def sync_rsync_status(request: Request, token=Depends(sealed)):
    """Each mirror's files, bytes and newest change: what a run should bring, and how much it may delete before it stops to ask."""
    return mirror.status(request.app.state.settings.db_path)


# ---------------------------------------------------------------- volumes across computers (FS-14, FS-15)
@router.get("/volumes", response_model=SyncVolumes, operation_id="syncVolumes")
def sync_volumes(conn=Depends(get_db), token=Depends(sealed)):
    """The volumes on the server: this computer's own, and with the volumes folder allowed (lock 5), those made elsewhere."""
    mine, others = token.get("syncthing_id"), sync_computers.may_sync(token, "volumes")
    items = [{"folder_id": v["folder_id"], "name": v["name"], "here": mine in v["devices"]}
             for v in _run(st.volume_list, conn) if others or mine in v["devices"]]
    return {"items": items}


@router.post("/volumes/{folder_id}/rename", response_model=SyncVolume, operation_id="syncRenameVolume")
def sync_rename_volume(request: Request, folder_id: str, body: takes(bodies_sync.SyncVolumeNameBody), conn=Depends(get_db),
                       token=Depends(sealed)):
    """A new name made on a computer that has the volume reaches the server and the other devices (FS-14)."""
    if folder_id not in st.volumes(conn) or not sync_computers.owns_folder(conn, token, folder_id):
        raise MISSING
    name = _run(st.rename_volume, conn, folder_id, str(body.get("name") or ""))
    _log(conn, token, request)
    return {"folder_id": folder_id, "name": name, "here": True}


@router.post("/volumes/{folder_id}/join", response_model=SyncVolume, operation_id="syncJoinVolume")
def sync_join_volume(request: Request, folder_id: str, body: takes(bodies_sync.SyncJoinBody), conn=Depends(get_db),
                     token=Depends(sealed)):
    """Shares a volume made on another computer with this one (FS-15); it then adds the folder wherever it likes."""
    device_id = _own_device(token, _device(body.get("device_id")))
    if not sync_computers.may_sync(token, "volumes") or folder_id not in st.volumes(conn):
        raise MISSING
    _run(st.add_volume_device, conn, folder_id, device_id)
    _log(conn, token, request)
    return {"folder_id": folder_id, "name": st.volumes(conn)[folder_id]["name"], "here": True}


# ---------------------------------------------------------------- the server's fuse and the Bin (sync_fuse.py)
@router.get("/trips", response_model=SyncTrips, operation_id="syncTrips")
def sync_trips(conn=Depends(get_db), token=Depends(sealed)):
    """The paused folders shared with the calling computer (not the others')."""
    return {"items": [{"folder_id": k, "label": v.get("label") or k, "reason": v.get("reason", ""), "deleted_count": int(v.get("deleted_count", 0)),
                       "rewritten": int(v.get("rewritten", 0)), "at": int(v.get("at", 0))}
                      for k, v in sync_fuse.trips(conn).items() if sync_computers.owns_folder(conn, token, k)]}


def _own_folder(conn, computer: dict[str, Any], folder_id: str) -> str:
    """A computer answers for, and reads the Bin of, only folders shared with its own device; others look missing."""
    if not sync_computers.owns_folder(conn, computer, folder_id):
        raise MISSING
    return folder_id


@router.post("/trips/{folder_id}/{answer}", response_model=SyncAnswered, operation_id="syncAnswerTrip")
def sync_answer_trip(folder_id: str, answer: str, request: Request, conn=Depends(get_db), token=Depends(sealed)):
    if answer not in ("yes", "restore"):
        raise HTTPException(422, detail={"error": "invalid", "message": "answer is yes or restore"})
    said = _run(sync_fuse.resolve, conn, _own_folder(conn, token, folder_id), answer)
    _log(conn, token, request)
    return {"said": said}


@router.post("/expect", response_model=SyncExpected, operation_id="syncExpect")
def sync_expect(request: Request, body: takes(bodies_sync_pairing.SyncExpectBody), conn=Depends(get_db), token=Depends(sealed)):
    """The computer's own fuse asked and got "Yes, remove": the server's fuse lets exactly these paths through (sync_fuse.expect)."""
    folder_id = _own_folder(conn, token, str(body.get("folder_id") or ""))
    count = sync_fuse.expect(conn, folder_id, token.get("name") or "A computer", list(body.get("deleted") or []), list(body.get("rewritten") or []))
    _log(conn, token, request)
    return {"expected": count}


@router.get("/bin", response_model=SyncBin, operation_id="syncBin")
def sync_bin(folder_id: str, conn=Depends(get_db), token=Depends(sealed)):
    return {"items": _run(sync_fuse.bin_items, conn, _own_folder(conn, token, folder_id))}


@router.post("/bin/restore", response_model=SyncRestored, operation_id="syncRestoreBin")
def sync_restore_bin(request: Request, body: takes(bodies_sync_pairing.SyncRestoreBody), conn=Depends(get_db), token=Depends(sealed)):
    folder_id = _own_folder(conn, token, str(body.get("folder_id") or ""))
    restored = _run(sync_fuse.restore_all, conn, folder_id, float(body.get("since") or 0))
    _log(conn, token, request)
    return {"restored": restored}
