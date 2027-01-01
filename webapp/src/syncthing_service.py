"""Syncthing run by Curo to bring the user's music, Calibre library and Pineart data from their computer to the server (Settings, Libraries),
and volumes: any other folder a device shares, shown in the explorer as a folder of its own (`Volumes/<name>`, István 2026-12-02).

Curo starts its own Syncthing with its own home (`syncthing/` next to the database), a GUI that answers only on the loopback
address, and an API key Curo makes, so the browser never talks to Syncthing. Folders sync both ways (István, 2026-11-28, as
he ran Calibre-Web before): books added or tags edited in Curo reach the computer too. Folders land where Curo reads them: music, books and films in their players' own folders (media_places, MG-6). Pairing: the user adds the server's device ID in Syncthing
on their computer, then accepts the computer on the page; a folder the computer offers is accepted as Music or Calibre.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import supervise
from .log import get_logger

logger = get_logger(__name__)

TARGETS = {"music": ("Music", "Music"), "videos": ("Videos", "Videos"), "notes": ("Notes", "Notes"), "calibre": ("Books", "Calibre"),
           "pineart": ("Pineart", "Pineart"), "photos": ("Photos", "Photos")}  # kind -> (label, folder name)
IN_TREE = ("notes",)  # folders that live in the file tree itself, under Collections
MEDIA = {"music": "music", "calibre": "books", "videos": "films"}  # kind -> media_places kind: each player's own folder
IGNORES = ["(?d).DS_Store", "(?d)Thumbs.db", "(?d)desktop.ini", "(?d)*.tmp", "(?d)~$*", "(?d).~lock.*#", "(?d)*.lock", "(?d)*.swp",
           "metadata.db", "metadata_db_prefs_backup.json", "*.opf"]  # what other programs leave beside notes and books
# α and the volumes sync both ways and hold only plain files (D33): Syncthing passes no song or film there, either way; what is
# there already stays where it is. Music, Books and Films go one way, by rsync (mirror.py).
NO_MEDIA = ["(?i)*" + ext for ext in (".mp3", ".flac", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".m4b", ".aac", ".wma", ".aif", ".aiff",
                                      ".alac", ".ape", ".wv", ".dsf", ".mka", ".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi", ".wmv",
                                      ".mpg", ".mpeg", ".ts", ".m2ts", ".3gp", ".flv", ".ogv")]
PLAIN_IGNORES = IGNORES + NO_MEDIA
NOTES_OPTIONS = {"fsWatcherDelayS": 30, "order": "newestFirst"}  # the Notes folder: wait for typing to pause, newest note first
VOLUMES_META = "syncthing_volumes"  # {folder id: {"name": shown name}}; a volume's files live in libraries/Volumes/<folder id>
SERVER_IS_SOURCE = {"music", "calibre", "videos"}  # canon 5.1: made by share_kind, these send only; a desktop keeps a read-only copy
OFFERED = [k for k in TARGETS if k != "pineart"]  # Pineart left Curo (D7): an old Pineart folder keeps working, no new one is offered
RECEIVE_ONLY = {"pineart", "photos"}  # folders Curo only reads from the computer: Pineart's own data, and the pictures a computer sends to Photos
HOME_ID = "curodav-home"  # α, the user's own volume on the server (Home before 2026-12-17), offered by Curo to the devices the user picks
KEY_META = "syncthing_api_key"
ON_META = "syncthing_on"
BIN_DAYS = "90"  # canon 5.1: the Curo Bin keeps what a sync deletes or replaces on the server 90 days
VERSIONS = {"type": "trashcan", "params": {"cleanoutDays": BIN_DAYS}}
_process: subprocess.Popen | None = None
_lock = threading.Lock()


class SyncthingError(Exception):
    pass


def binary() -> str | None:
    return os.environ.get("CC_SYNCTHING_BIN") or shutil.which("syncthing")


def _no_probing(exe: str) -> list[str]:
    """The flag that keeps `generate` from looking for free ports, under the name this Syncthing knows; none when it has no such flag."""
    help_text = subprocess.run([exe, "generate", "--help"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")
    return next(([flag] for flag in ("--no-port-probing", "--skip-port-probing") if flag in help_text), [])  # 2.x and late 1.x differ


def data_dir(db_path: str | Path) -> Path:
    return Path(db_path).parent


def home(db_path: str | Path) -> Path:
    return data_dir(db_path) / "syncthing"


def libraries_dir(db_path: str | Path) -> Path:
    return data_dir(db_path) / "libraries"


def target(db_path: str | Path, kind: str) -> Path:
    from . import media_places

    if kind in MEDIA:  # each in its player's own folder (MG-6)
        return media_places.place(db_path, MEDIA[kind])
    tree = Path(os.environ.get("CC_FILES_DIR", "").strip() or Path(db_path).parent / "files").expanduser() / "Collections"
    if kind in IN_TREE:  # the notes live in the file tree itself, where the explorer and the Notebook read them
        return tree / TARGETS[kind][1]
    return libraries_dir(db_path) / TARGETS[kind][1]


def volume_path(db_path: str | Path, folder_id: str) -> Path:
    from . import files_tree

    return libraries_dir(db_path) / "Volumes" / files_tree.safe_name(folder_id, "volume")


def volumes(conn) -> dict[str, dict]:
    """The volumes: folders shared by the user's devices that show in the explorer as their own folder, by Syncthing folder id."""
    from . import db

    try:
        return json.loads(db.get_app_meta(conn, VOLUMES_META) or "{}")
    except ValueError:
        return {}


def _save_volumes(conn, value: dict) -> None:
    from . import db

    db.set_app_meta(conn, VOLUMES_META, json.dumps(value, sort_keys=True))


def _volume_name(conn, name: str, keep: str = "") -> str:
    from . import files_tree

    clean = files_tree.safe_name(name, "")
    if not clean or clean.startswith("."):
        raise SyncthingError("Choose a name for the volume")
    if any(v["name"].lower() == clean.lower() for k, v in volumes(conn).items() if k != keep):
        raise SyncthingError(f"A volume called {clean} already exists")
    return clean


def gui_port() -> int:
    return int(os.environ.get("CC_SYNCTHING_GUI_PORT", "8385"))


def sync_port() -> int:
    return int(os.environ.get("CC_SYNCTHING_PORT", "22000"))


def _key(conn) -> str:
    from . import secret_store

    key = secret_store.get(conn, KEY_META)
    if not key:
        key = secrets.token_urlsafe(32)
        secret_store.put(conn, KEY_META, key)
    return key


def running(conn=None) -> bool:
    """Curo's Syncthing runs: the process it started, or (after Curo itself restarted) one still answering with its key."""
    if _process is not None and _process.poll() is None:
        return True
    if conn is None:
        return False
    try:
        _call(conn, "GET", "/rest/system/ping")
        return True
    except SyncthingError:
        return False


def start(conn, db_path: str | Path) -> None:
    """Starts Curo's Syncthing (making its keys the first time) and remembers that it should run."""
    global _process
    from . import db

    exe = binary()
    if not exe:
        raise SyncthingError("The sync engine is not installed on the server")
    with _lock:
        if running(conn):
            db.set_app_meta(conn, ON_META, "1")
            return
        folder = home(db_path)
        if not (folder / "config.xml").is_file():
            folder.mkdir(parents=True, exist_ok=True)
            done = subprocess.run([exe, "generate", f"--home={folder}", *_no_probing(exe)], capture_output=True, timeout=60)
            if done.returncode != 0:
                raise SyncthingError("Syncthing could not set itself up: " + done.stderr.decode("utf-8", "replace")[-300:])
        log_dir = data_dir(db_path) / "services"
        log_dir.mkdir(parents=True, exist_ok=True)
        supervise.cap_log(log_dir / "syncthing.log")
        with open(log_dir / "syncthing.log", "ab") as log:
            # The API key goes in the environment, not the command line, where every user of the machine could read it (ps).
            _process = subprocess.Popen([exe, "serve", f"--home={folder}", f"--gui-address=127.0.0.1:{gui_port()}",
                                         "--no-browser", "--no-restart"], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                        start_new_session=True, env={**os.environ, "STGUIAPIKEY": _key(conn)})
        db.set_app_meta(conn, ON_META, "1")
    for _ in range(60):
        try:
            _call(conn, "GET", "/rest/system/ping")
            break
        except SyncthingError:
            time.sleep(0.5)
    else:
        raise SyncthingError("Syncthing started but does not answer")
    _settle(conn)


def stop(conn=None) -> None:
    global _process
    from . import db

    if (_process is None or _process.poll() is not None) and conn is not None and running(conn):
        try:
            _call(conn, "POST", "/rest/system/shutdown")
        except SyncthingError:
            pass
    with _lock:
        if _process is not None and _process.poll() is None:
            _process.terminate()
            try:
                _process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                _process.kill()
        _process = None
    if conn is not None:
        db.set_app_meta(conn, ON_META, "")


_restarts = supervise.Backoff()


def _bring_back(conn, db_path: str | Path) -> None:
    """Syncthing should run but stopped (it crashed, or was killed for memory): start it again, waiting longer after each failure."""
    if not wanted(conn) or not binary() or not _restarts.ready():
        return
    try:
        logger.warning("Syncthing stopped while it should run; starting it again")
        start(conn, db_path)
        _restarts.succeeded()
    except Exception as exc:  # noqa: BLE001  told below, tried again later
        failures = _restarts.failed()
        logger.warning("Syncthing did not come back (%d in a row): %s", failures, exc)
        if failures == supervise.TELL_AFTER:
            from . import notifications

            notifications.problem(conn, "Syncthing stopped and does not start again", str(exc)[:300], "/settings/connections",
                                  key="syncthing:down")


def wanted(conn) -> bool:
    from . import db

    return db.get_app_meta(conn, ON_META) == "1"


def _call(conn, method: str, path: str, body=None):
    request = urllib.request.Request(f"http://127.0.0.1:{gui_port()}{path}", method=method, headers={"X-API-Key": _key(conn), "Content-Type": "application/json"},
                                     data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(request, timeout=10) as resp:  # noqa: S310 (Curo's own Syncthing on the loopback address)
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        raise SyncthingError(f"The sync engine refused that ({exc.code})") from exc
    except (urllib.error.URLError, OSError) as exc:
        raise SyncthingError("The sync engine is not running") from exc
    return json.loads(raw) if raw.strip() else None


def _settle(conn) -> None:
    """Server-side settings Curo wants: its own sync port, no usage reports, no self-upgrade, no default folder."""
    options = {"listenAddresses": [f"tcp://:{sync_port()}", f"quic://:{sync_port()}", "dynamic+https://relays.syncthing.net/endpoint"],
               "urAccepted": -1, "autoUpgradeIntervalH": 0, "startBrowser": False}
    _call(conn, "PATCH", "/rest/config/options", options)
    for f in _call(conn, "GET", "/rest/config/folders") or []:
        if f.get("id") == "default":
            _call(conn, "DELETE", "/rest/config/folders/default")
        elif not (f.get("versioning") or {}).get("type"):  # folders accepted before 5.1.4
            _call(conn, "PATCH", "/rest/config/folders/" + urllib.request.quote(f["id"], safe=""), {"versioning": VERSIONS})
        elif f["versioning"].get("type") == "trashcan" and (f["versioning"].get("params") or {}).get("cleanoutDays") != BIN_DAYS:
            versioning = {**f["versioning"], "params": {**(f["versioning"].get("params") or {}), "cleanoutDays": BIN_DAYS}}  # 30 -> 90 days
            _call(conn, "PATCH", "/rest/config/folders/" + urllib.request.quote(f["id"], safe=""), {"versioning": versioning})
    _media_folders(conn)
    _plain_folders(conn)
    from . import sync_engine

    sync_engine.apply(conn)  # the Sync engine settings (reach, speed, watching, compression, priority) win over the defaults above


def _plain_folders(conn) -> None:
    """α and every volume pass no song or film (D33), also those shared before the rule: the patterns are added to theirs."""
    db_path = conn.execute("PRAGMA database_list").fetchone()[2]
    alpha = home_path(conn)
    places = {p.resolve() for p in (alpha, target(db_path, "notes") if db_path else None) if p is not None}
    plain = set(volumes(conn)) | {HOME_ID}
    for f in _call(conn, "GET", "/rest/config/folders") or []:
        if f["id"] not in plain and Path(f["path"]).resolve() not in places:
            continue
        url = "/rest/db/ignores?folder=" + urllib.request.quote(f["id"], safe="")
        have = list((_call(conn, "GET", url) or {}).get("ignore") or [])
        missing = [p for p in NO_MEDIA if p not in have]
        if missing:
            _call(conn, "POST", url, {"ignore": have + missing})


def _media_folders(conn) -> None:
    """A folder Syncthing still finds at a media folder's old place follows it to its player's own folder (media_places, MG-6)."""
    db_path = conn.execute("PRAGMA database_list").fetchone()[2]
    if not db_path:
        return
    from . import media_places

    for f in _call(conn, "GET", "/rest/config/folders") or []:
        for _kind, old, new in media_places.moves(db_path):
            if Path(f["path"]).resolve() == old.resolve() and new.is_dir():
                (new / ".stfolder").mkdir(parents=True, exist_ok=True)  # without its marker Syncthing stops the folder ("folder marker missing")
                _call(conn, "PATCH", _folder_url(f["id"]), {"path": str(new)})


def pause_paths(db_path: str | Path, paths: list[Path]) -> list[str]:
    """Pauses the folders Curo's Syncthing serves from these paths, while it runs; returns the ids it paused."""
    from . import db

    wanted = {Path(p).resolve() for p in paths}
    paused: list[str] = []
    try:
        with db.connect(Path(db_path), reuse_schema=True) as conn:
            if not running(conn):
                return []
            for f in _call(conn, "GET", "/rest/config/folders") or []:
                if Path(f["path"]).resolve() in wanted and not f.get("paused"):
                    pause_folder(conn, f["id"], True)
                    paused.append(f["id"])
    except SyncthingError:
        return paused
    return paused


def repoint_paths(db_path: str | Path, moved: dict[Path, Path], paused: list[str]) -> None:
    """After a media move: the folders point at the new places, and those paused for it run again."""
    from . import db

    try:
        with db.connect(Path(db_path), reuse_schema=True) as conn:
            if moved and running(conn):
                _media_folders(conn)
            for folder_id in paused:
                pause_folder(conn, folder_id, False)
    except SyncthingError:
        logger.warning("The sync engine's folders were not pointed at the moved media folders; its next start does it")


def status(conn, db_path: str | Path) -> dict:
    """What the Libraries page shows: whether Syncthing runs, the server's ID, the paired computers, offers waiting and folder progress."""
    out = {"installed": bool(binary()), "running": running(conn), "wanted": wanted(conn), "device_id": "", "devices": [], "pending_devices": [],
           "pending_folders": [], "folders": [], "volumes": [], "home_shared": False, "error": ""}
    if not out["running"]:
        return out
    try:
        me = _call(conn, "GET", "/rest/system/status")["myID"]
        out["device_id"] = me
        connections = (_call(conn, "GET", "/rest/system/connections") or {}).get("connections", {})
        out["devices"] = [{"id": d["deviceID"], "name": d.get("name") or d["deviceID"][:7], "connected": connections.get(d["deviceID"], {}).get("connected", False)}
                          for d in _call(conn, "GET", "/rest/config/devices") if d["deviceID"] != me]
        out["pending_devices"] = [{"id": k, "name": v.get("name") or k[:7], "address": v.get("address", "")}
                                  for k, v in (_call(conn, "GET", "/rest/cluster/pending/devices") or {}).items()]
        for folder_id, offer in (_call(conn, "GET", "/rest/cluster/pending/folders") or {}).items():
            for device_id, info in (offer.get("offeredBy") or {}).items():
                out["pending_folders"].append({"id": folder_id, "label": info.get("label") or folder_id, "device": device_id,
                                               "device_name": next((d["name"] for d in out["devices"] if d["id"] == device_id), device_id[:7]),
                                               "joins": folder_id if folder_id in volumes(conn) else ""})  # the same folder from a second device joins its volume
        shared = volumes(conn)
        from . import syncthing_hold

        held = syncthing_hold.held_folders(conn)
        names = {d["id"]: d["name"] for d in out["devices"]}
        for f in _call(conn, "GET", "/rest/config/folders") or []:
            kind = next((k for k in TARGETS if Path(f["path"]).resolve() == target(db_path, k).resolve()), "")
            kind = "volume" if not kind and (f["id"] in shared or f["id"] == HOME_ID) else kind
            state = _call(conn, "GET", "/rest/db/status?folder=" + f["id"]) or {}
            total, need = state.get("globalBytes", 0), state.get("needBytes", 0)
            out["folders"].append({"id": f["id"], "label": f.get("label") or f["id"], "kind": kind, "path": f["path"], "state": state.get("state", ""),
                                   "files": state.get("localFiles", 0), "done": 100 if not total else round(100 * (total - need) / total),
                                   "error": state.get("error", ""), "name": "α" if f["id"] == HOME_ID else shared.get(f["id"], {}).get("name", ""), "home": f["id"] == HOME_ID,
                                   "receive_only": f.get("type") == "receiveonly", "paused": bool(f.get("paused")), "held": f["id"] in held, "devices": [names.get(d["deviceID"], d["deviceID"][:7]) for d in f.get("devices", []) if d["deviceID"] != me],
                                   "device_ids": [d["deviceID"] for d in f.get("devices", [])]})
        out["volumes"] = [f for f in out["folders"] if f["kind"] == "volume"]
        out["home_shared"] = any(f["home"] for f in out["volumes"])
    except SyncthingError as exc:
        out["error"] = str(exc)
    return out


def accept_device(conn, device_id: str, name: str = "") -> None:
    _call(conn, "PUT", "/rest/config/devices/" + urllib.request.quote(device_id), {"deviceID": device_id, "name": name or "My computer", "autoAcceptFolders": False})


def remove_device(conn, device_id: str) -> None:
    _call(conn, "DELETE", "/rest/config/devices/" + urllib.request.quote(device_id))


def accept_folder(conn, db_path: str | Path, folder_id: str, device_id: str, kind: str) -> None:
    """Takes a folder the computer offers as the Music, Calibre or Pineart folder, at the place Curo reads it from. Music
    and Calibre sync both ways; Pineart only comes in."""
    if kind not in TARGETS:
        raise SyncthingError("Choose Music, Videos, Notes, Calibre library or Photos")
    path = target(db_path, kind)
    taken = [f for f in _call(conn, "GET", "/rest/config/folders") or [] if Path(f["path"]).resolve() == path.resolve()]
    if taken:
        raise SyncthingError(f"{TARGETS[kind][0]} already comes from another folder")
    path.mkdir(parents=True, exist_ok=True)
    _call(conn, "PUT", "/rest/config/folders/" + urllib.request.quote(folder_id, safe=""), {
        "id": folder_id, "label": TARGETS[kind][0], "path": str(path), "type": "receiveonly" if kind in RECEIVE_ONLY else "sendreceive",
        "devices": [{"deviceID": device_id}], "rescanIntervalS": 0, "fsWatcherEnabled": False, "ignorePerms": True, "versioning": VERSIONS,
        **(NOTES_OPTIONS if kind == "notes" else {})})
    if kind in ("notes", "calibre"):
        _call(conn, "POST", "/rest/db/ignores?folder=" + urllib.request.quote(folder_id, safe=""), {"ignore": PLAIN_IGNORES if kind == "notes" else IGNORES})


def scan_notes(conn, rels: list[str] = ()) -> None:
    """After Curo wrote notes: Syncthing looks at just those files at once (its own watcher is off, FS-5)."""
    if not running(conn):
        return
    db_path = conn.execute("PRAGMA database_list").fetchone()[2]
    notes = target(db_path, "notes").resolve()
    from . import sync_scan

    for f in _call(conn, "GET", "/rest/config/folders") or []:
        if Path(f["path"]).resolve() == notes:
            if not rels:  # the whole folder: looked at first, like any other change (FS-5)
                sync_scan.check(conn, db_path, f)
                continue
            for rel in list(rels)[:50]:
                _call(conn, "POST", "/rest/db/scan?folder=" + urllib.request.quote(f["id"], safe="") + "&sub=" + urllib.request.quote(rel))
            sync_scan.noted(db_path, f["id"], notes, list(rels)[:50])


def remove_folder(conn, folder_id: str, db_path: str | Path | None = None) -> str:
    """Stops syncing a folder; the files already on the server stay. A volume's files move into α, under its name; returns where."""
    _call(conn, "DELETE", "/rest/config/folders/" + urllib.request.quote(folder_id, safe=""))
    from . import sync_scan

    sync_scan.forget(db_path or conn.execute("PRAGMA database_list").fetchone()[2], folder_id)
    shared = volumes(conn)
    if folder_id not in shared or db_path is None:
        return ""
    name = shared.pop(folder_id)["name"]
    _save_volumes(conn, shared)
    from . import files_tree

    path = volume_path(db_path, folder_id)
    root = files_tree.root_for(conn)
    if not path.is_dir() or root is None:
        return ""
    home = root / files_tree.ALPHA
    home.mkdir(parents=True, exist_ok=True)
    dest, n = home / name, 1
    while dest.exists():
        n += 1
        dest = home / f"{name} ({n})"
    shutil.move(str(path), str(dest))
    return files_tree.ALPHA + "/" + dest.name


def _folder_url(folder_id: str) -> str:
    return "/rest/config/folders/" + urllib.request.quote(folder_id, safe="")


def accept_volume(conn, db_path: str | Path, folder_id: str, device_id: str, name: str) -> str:
    """Takes a folder a device offers as a new volume, synced both ways, or adds the device to the volume with that folder id."""
    shared = volumes(conn)
    if folder_id in shared:
        add_volume_device(conn, folder_id, device_id)
        return shared[folder_id]["name"]
    clean = _volume_name(conn, name)
    path = volume_path(db_path, folder_id)
    path.mkdir(parents=True, exist_ok=True)
    _call(conn, "PUT", _folder_url(folder_id), {
        "id": folder_id, "label": clean, "path": str(path), "type": "sendreceive", "devices": [{"deviceID": device_id}],
        "rescanIntervalS": 0, "fsWatcherEnabled": False, "ignorePerms": True, "versioning": VERSIONS})
    _call(conn, "POST", "/rest/db/ignores?folder=" + urllib.request.quote(folder_id, safe=""), {"ignore": PLAIN_IGNORES})
    shared[folder_id] = {"name": clean}
    _save_volumes(conn, shared)
    return clean


def home_path(conn) -> Path | None:
    """α on disk: the folder Curo offers as the user's own volume."""
    from . import files_tree

    root = files_tree.root_for(conn)
    return root / files_tree.ALPHA if root is not None else None


def _alpha_folder(conn, path: Path) -> dict | None:
    """The Syncthing folder that already syncs α (the Home folder pointed there, or the Notes folder), if any."""
    real = path.resolve()
    return next((f for f in _call(conn, "GET", "/rest/config/folders") or [] if Path(f["path"]).resolve() == real), None)


def home_folder(conn) -> dict | None:
    """Syncthing's folder for Home (before it moved into α), when Curo's Syncthing has one. Raises SyncthingError when
    Syncthing should run but does not answer; None when it is off or has no such folder."""
    if not wanted(conn):
        return None
    return next((f for f in _call(conn, "GET", "/rest/config/folders") or [] if f["id"] == HOME_ID), None)


def pause_folder(conn, folder_id: str, paused: bool) -> None:
    try:
        _call(conn, "PATCH", _folder_url(folder_id), {"paused": paused})
    except SyncthingError:
        logger.warning("Syncthing folder %s could not be %s", folder_id, "paused" if paused else "resumed")


def share_home(conn, device_id: str) -> None:
    """Curo offers α, the user's own volume, to a paired device by itself; the device accepts it where it likes. Shared
    already (by this folder or the Notes folder), the device is added to it."""
    if not any(d["deviceID"] == device_id for d in _call(conn, "GET", "/rest/config/devices") or []):
        raise SyncthingError("That device is not paired")
    path = home_path(conn)
    if path is None:
        raise SyncthingError("The file tree is off")
    existing = _alpha_folder(conn, path) if path.exists() else None
    existing = existing or next((f for f in _call(conn, "GET", "/rest/config/folders") or [] if f["id"] == HOME_ID), None)
    if existing is not None:
        add_volume_device(conn, existing["id"], device_id)
        return
    path.mkdir(parents=True, exist_ok=True)
    (path / ".stfolder").mkdir(exist_ok=True)
    _call(conn, "PUT", _folder_url(HOME_ID), {
        "id": HOME_ID, "label": "α", "path": str(path), "type": "sendreceive", "devices": [{"deviceID": device_id}],
        "rescanIntervalS": 0, "fsWatcherEnabled": False, "ignorePerms": True, "versioning": VERSIONS, **NOTES_OPTIONS})
    _call(conn, "POST", "/rest/db/ignores?folder=" + urllib.request.quote(HOME_ID, safe=""), {"ignore": PLAIN_IGNORES})


def rename_volume(conn, folder_id: str, name: str) -> str:
    """Renames the volume in Curo; the device keeps its own folder name."""
    shared = volumes(conn)
    if folder_id not in shared:
        raise SyncthingError("That volume is gone")
    shared[folder_id]["name"] = _volume_name(conn, name, keep=folder_id)
    _save_volumes(conn, shared)
    return shared[folder_id]["name"]


def volume_list(conn) -> list[dict]:
    """The volumes with the devices each is shared with (FS-15: a computer lists them to join one made elsewhere)."""
    shared = volumes(conn)
    if not shared:
        return []
    folders = {f["id"]: f for f in _call(conn, "GET", "/rest/config/folders") or []}
    return [{"folder_id": fid, "name": v["name"], "devices": [d["deviceID"] for d in (folders.get(fid) or {}).get("devices") or []]}
            for fid, v in sorted(shared.items(), key=lambda kv: kv[1]["name"].lower()) if fid in folders]


def set_volume_direction(conn, folder_id: str, receive_only: bool) -> None:
    if folder_id not in volumes(conn) and folder_id != HOME_ID:
        raise SyncthingError("That volume is gone")
    _call(conn, "PATCH", _folder_url(folder_id), {"type": "receiveonly" if receive_only else "sendreceive"})


def share_kind(conn, db_path: str | Path, kind: str, device_id: str) -> dict:
    """Shares the server's folder for a kind (or α, kind "home") with a paired device, making the folder when there is none; the
    device then adds a folder with the same id wherever it likes, so nothing waits on either side (Curo for GNOME, api_sync.py)."""
    if kind == "home":
        share_home(conn, device_id)
        path = home_path(conn)
        home = (_alpha_folder(conn, path) if path is not None and path.exists() else None) or {"id": HOME_ID}
        return {"folder_id": home["id"], "label": "α", "receive_only": False}
    if kind not in TARGETS:
        raise SyncthingError("Choose one of: " + ", ".join([*TARGETS, "home"]))
    if not any(d["deviceID"] == device_id for d in _call(conn, "GET", "/rest/config/devices") or []):
        raise SyncthingError("That device is not paired")
    path = target(db_path, kind)
    existing = next((f for f in _call(conn, "GET", "/rest/config/folders") or [] if Path(f["path"]).resolve() == path.resolve()), None)
    if existing is not None:
        add_volume_device(conn, existing["id"], device_id)
        return {"folder_id": existing["id"], "label": existing.get("label") or TARGETS[kind][0], "receive_only": existing.get("type") == "receiveonly"}
    folder_id = "curodav-" + kind
    path.mkdir(parents=True, exist_ok=True)
    (path / ".stfolder").mkdir(exist_ok=True)
    _call(conn, "PUT", _folder_url(folder_id), {
        "id": folder_id, "label": TARGETS[kind][0], "path": str(path),
        "type": "receiveonly" if kind in RECEIVE_ONLY else "sendonly" if kind in SERVER_IS_SOURCE else "sendreceive",
        "devices": [{"deviceID": device_id}], "rescanIntervalS": 0, "fsWatcherEnabled": False, "ignorePerms": True, "versioning": VERSIONS,
        **(NOTES_OPTIONS if kind == "notes" else {})})
    if kind in ("notes", "calibre"):
        _call(conn, "POST", "/rest/db/ignores?folder=" + urllib.request.quote(folder_id, safe=""), {"ignore": PLAIN_IGNORES if kind == "notes" else IGNORES})
    return {"folder_id": folder_id, "label": TARGETS[kind][0], "receive_only": kind in RECEIVE_ONLY}


def add_volume_device(conn, folder_id: str, device_id: str) -> None:
    """Shares the volume with one more paired device."""
    folder = next((f for f in _call(conn, "GET", "/rest/config/folders") or [] if f["id"] == folder_id), None)
    if folder is None:
        raise SyncthingError("That volume is gone")
    devices = folder.get("devices") or []
    if not any(d["deviceID"] == device_id for d in devices):
        _call(conn, "PATCH", _folder_url(folder_id), {"devices": devices + [{"deviceID": device_id}]})


def leave_one_way(conn, db_path: str | Path, device_id: str) -> int:
    """A computer that reads Music, Books and Films by rsync now (D33) leaves the Syncthing folders that brought them; its files
    stay where they are, and computers that have not moved on keep theirs. Returns how many folders it left."""
    places = {target(db_path, kind).resolve() for kind in SERVER_IS_SOURCE} | {(libraries_dir(db_path) / TARGETS[k][1]).resolve() for k in SERVER_IS_SOURCE}
    left = 0
    for f in _call(conn, "GET", "/rest/config/folders") or []:
        devices = f.get("devices") or []
        if Path(f["path"]).resolve() in places and any(d["deviceID"] == device_id for d in devices):
            _call(conn, "PATCH", _folder_url(f["id"]), {"devices": [d for d in devices if d["deviceID"] != device_id]})
            left += 1
    return left


def ignore_folder(conn, folder_id: str, device_id: str, label: str = "") -> None:
    """A folder the user never wants stops being offered by that device."""
    device = next((d for d in _call(conn, "GET", "/rest/config/devices") or [] if d["deviceID"] == device_id), None)
    if device is None:
        raise SyncthingError("That device is not paired")
    ignored = device.get("ignoredFolders") or []
    if not any(i.get("id") == folder_id for i in ignored):
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        _call(conn, "PATCH", "/rest/config/devices/" + urllib.request.quote(device_id), {"ignoredFolders": ignored + [{"id": folder_id, "label": label, "time": stamp}]})


def after_sync(conn, db_path: str | Path) -> list[str]:
    """When a folder has finished a sync that changed it: starts the music scan or the book import in the background. Returns those folders."""
    from . import db
    from .plugins.curotrack import media_calibre_audit

    try:
        seen = json.loads(db.get_app_meta(conn, "syncthing_sequences") or "{}")
    except ValueError:
        seen = {}
    done = []
    for f in status(conn, db_path)["folders"]:
        try:
            sequence = (_call(conn, "GET", "/rest/db/status?folder=" + f["id"]) or {}).get("sequence", 0)
        except SyncthingError:
            continue
        if f["state"] != "idle" or f["done"] != 100 or seen.get(f["id"]) == sequence:
            continue
        if f["kind"] == "notes":
            from .plugins.curonotes import files as notes_files

            notes_files.sync(conn)
        elif f["kind"] == "music":
            from .plugins.curosound import scan_job

            scan_job.start(conn)
        elif f["kind"] and f["kind"] != "videos":  # the videos folder is read when Tracker opens
            media_calibre_audit.start_job(conn, "sync_books", queue=True)
        seen[f["id"]] = sequence
        done.append(f["id"])
    db.set_app_meta(conn, "syncthing_sequences", json.dumps(seen))
    return done


def start_scheduler(db_path) -> threading.Event:
    """Starts Syncthing with Curo when it was on, and rescans what it brings in; stopped with the app."""
    from . import db

    stop_event = threading.Event()

    def loop():
        try:
            with db.connect(db_path, reuse_schema=True) as conn:
                from . import syncthing_hold

                syncthing_hold.recover(conn)  # folders a move left paused when Curo stopped half way stay paused, and the user is told
                if wanted(conn) and binary():
                    start(conn, db_path)
        except Exception:
            logger.exception("Syncthing did not start")
        from . import heartbeat

        while not stop_event.wait(60):
            heartbeat.beat("syncthing", 60)
            try:
                with db.connect(db_path, reuse_schema=True) as conn:
                    if not running(conn):
                        _bring_back(conn, db_path)
                        continue
                    _restarts.succeeded()
            except Exception:
                continue
            supervise.cap_log(data_dir(db_path) / "services" / "syncthing.log")
            try:
                with db.connect(db_path, reuse_schema=True) as conn:
                    after_sync(conn, db_path)
            except Exception:
                logger.exception("Syncthing check failed")
        heartbeat.forget("syncthing")

    threading.Thread(target=loop, daemon=True, name="syncthing").start()
    from . import sync_fuse

    sync_fuse.start(db_path, stop_event)  # the server's own delete fuse over what devices send (FS-6)
    from . import sync_scan

    sync_scan.start(db_path, stop_event)  # Curo, not Syncthing, decides when a folder is scanned (FS-5)
    return stop_event
