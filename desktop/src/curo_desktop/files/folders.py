"""Setting up and keeping folder sync with the server, in Curo's words: a folder is kept on this computer or off. Each folder
lives where the user puts it when setting it up (the folder picker opens at a suggestion, `suggestion()`), and can move later.
Folders set up before that (or from the terminal without --path) are in ~/Curo/<Name>. Pairing is done through the API (the server patch's /api/v1/sync), so the user never accepts
devices or folders by hand on either side.

Direction by kind (canon 5.1): Music, Books, Films and Pineart are read-only mirrors of the server here (anything changed
here is put back); Notes, Home and Photos go both ways.

Safety, after the December 2026 book loss: Syncthing never scans by itself. `check()` looks at each two-way folder through
the delete fuse (fuse.py) and only lets a batch go out when it passes; a trip pauses the folder and asks once (`resolve`).
What a sync deletes or replaces here goes to the Curo Bin (data/bin/<folder>, 90 days).
"""

from __future__ import annotations

import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .. import activity, config, paths
from ..api import Api, ApiError
from .fuse import Entry, Fuse, Verdict, size_words
from .syncthing import MARKER_LINE, Syncthing, SyncthingError

LABELS = {"music": "Music", "calibre": "Books", "notes": "Notes", "videos": "Videos", "pineart": "Pineart", "photos": "Photos", "home": "Home"}
MIRRORS = {"music", "calibre", "videos", "pineart"}  # server is the source of truth: read-only here (unless the server only receives it)


def local_path(kind: str) -> Path:
    """Where a folder lives here: the place picked when it was set up (or moved to later). Folders set up before places
    were asked for live in ~/Curo/<Name>, which stays their place."""
    s = state()
    vol = (s.get("volumes") or {}).get(kind)
    if vol:
        return Path(vol["path"])
    custom = (s.get("paths") or {}).get(kind)
    return Path(custom) if custom else paths.sync_root() / LABELS.get(kind, kind.title())


SUGGEST = {"music": "MUSIC", "photos": "PICTURES", "videos": "VIDEOS"}  # anything else: Documents


def suggestion(kind: str) -> Path:
    """Where the folder picker opens when a folder is set up: the user's own Music, Pictures, Videos or Documents folder
    (XDG user folders). Only where the picker starts: nothing has a fixed place."""
    import os

    if os.environ.get("CURO_HOME"):
        return Path(os.environ["CURO_HOME"])
    try:
        from gi.repository import GLib

        which = getattr(GLib.UserDirectory, "DIRECTORY_" + SUGGEST.get(kind, "DOCUMENTS"))
        found = GLib.get_user_special_dir(which)
    except Exception:  # noqa: BLE001
        found = None
    return Path(found) if found else Path.home()


def has_place(kind: str) -> bool:
    """Whether a folder already has its place here: picked, or it syncs already (an older ~/Curo one included)."""
    s = state()
    return bool((s.get("paths") or {}).get(kind) or (s.get("folders") or {}).get(kind) or (s.get("volumes") or {}).get(kind))


def sync_disk() -> Path:
    """A folder on the disk the synced folders live on, for free-room checks: the first one that syncs, else home."""
    s = state()
    for kind in s.get("folders") or {}:
        p = local_path(kind)
        if p.exists():
            return p
    return Path.home()


def set_place(kind: str, path: Path | None) -> None:
    """The place a server folder will live before it is added (None: the usual ~/Curo/<Name>)."""
    if path is not None and kind in MIRRORS and Path(path).is_dir() and any(Path(path).iterdir()):
        # a copy of the server's: files already there would be put back (into the Bin), so it has to start empty
        raise SyncthingError(f"{label(kind)} is a copy of the server's, so it needs an empty folder: {pretty(Path(path))} already has files")
    s = state()
    if path is None:
        (s.get("paths") or {}).pop(kind, None)
    else:
        s.setdefault("paths", {})[kind] = str(path)
    _save_state(s)


def by_rsync(kind: str, s: dict[str, Any] | None = None) -> bool:
    """Whether a volume comes by rsync (Music, Books, Films once the server offers it): Syncthing has no folder for it."""
    from .mirror import KINDS as MIRRORED

    s = state() if s is None else s
    # a row left by an rsync run counts too: a pre-release setup can keep that row after its rsync answer is gone
    return kind in MIRRORED and kind not in (s.get("folders") or {}) and bool(s.get("rsync") or kind in (s.get("mirrors") or {}))


def pause_folder(st: Syncthing, kind: str, paused: bool) -> str:
    """Pauses one folder by hand (nothing is sent or received) or lets it go on. Kept across home and away. A volume that
    comes by rsync is paused here only: the rounds skip it (files/mirrors_run.py)."""
    s = state()
    held = set(s.get("paused") or [])
    folder_id = (s.get("folders") or {}).get(kind)
    if not folder_id and not by_rsync(kind, s):
        raise SyncthingError(f"{label(kind)} doesn't sync here")
    (held.add if paused else held.discard)(kind)
    s["paused"] = sorted(held)
    _save_state(s)
    if not folder_id:
        activity.log(f"{label(kind)} {'paused' if paused else 'syncs again'}")
        return f"{label(kind)} {'is paused' if paused else 'syncs again'}"
    if paused or (kind not in (s.get("trips") or {}) and kind not in (s.get("away_paused") or []) and not s.get("paused_by_hand")):
        st.pause(folder_id, paused)
    activity.log(f"{label(kind)} {'paused' if paused else 'syncs again'}")
    return f"{label(kind)} {'is paused' if paused else 'syncs again'}"


def move_folder(st: Syncthing, kind: str, new: Path, progress=None) -> str:
    """Moves a volume to another place on this computer, as one action (István, 2026-12-27: moving Music to the SSD meant
    removing it, adding it again and downloading it all anew). Paused while it moves; on the same disk a rename, across
    disks a copy file by file with `progress(done, total, words)`, checked whole before the old place goes to the Trash; then
    pointed there under the same id, so nothing downloads twice, and going on. A copy of the server's (Music, Books, Films,
    Pineart) may move into a folder that already holds some of its files: those are kept, not copied again. Never overwrites."""
    from . import relocate

    s = state()
    folder_id = (s.get("folders") or {}).get(kind)
    if not folder_id and not by_rsync(kind, s):
        raise SyncthingError(f"{label(kind)} doesn't sync here")
    old, new = local_path(kind), Path(new).expanduser()
    if new.resolve() == old.resolve():
        return f"{label(kind)} is already in {pretty(new)}"
    others = [local_path(k).resolve() for k in {*(s.get("folders") or {}), *(s.get("mirrors") or {})} if k != kind]
    if any(new.resolve().is_relative_to(o) or o.is_relative_to(new.resolve()) for o in others) or new.resolve().is_relative_to(old.resolve()):
        raise SyncthingError("Pick a folder that isn't inside another synced folder")
    filled = new.exists() and any(new.iterdir())
    if filled and kind not in MIRRORS:
        raise SyncthingError(f"{pretty(new)} isn't empty: pick an empty folder or a new one")
    if folder_id:  # a volume by rsync has no Syncthing folder: its next round simply goes to the new place
        st.pause(folder_id, True)
    note, reused = "", 0
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        if not old.exists():
            new.mkdir(parents=True, exist_ok=True)
        elif not filled and old.stat().st_dev == (new if new.exists() else new.parent).stat().st_dev:
            if new.exists():
                new.rmdir()
            os.rename(old, new)  # the same disk: instant, whatever the size
        else:
            plan = relocate.plan(old, new)
            if plan.clashes:
                raise SyncthingError(f"{len(plan.clashes)} files in {pretty(new)} have the same name but other contents "
                                     f"(such as {plan.clashes[0]}); nothing was moved")
            reused = plan.reused
            if progress:
                progress(0, plan.total, "Starting")
            relocate.bring(plan, move=True, progress=progress)
            missing = relocate.arrived(plan)
            if missing:
                raise SyncthingError(f"{len(missing)} files did not arrive whole (such as {missing[0]}); "
                                     f"{label(kind)} stays in {pretty(old)}")
            if not relocate.to_trash(old):
                note = f"; the old copy stays in {pretty(old)}"
        if folder_id:
            st.rest("PATCH", "/rest/config/folders/" + __import__("urllib.request").request.quote(folder_id), {"path": str(new)})
            fuse = Fuse()
            fuse.mark(folder_id, new)
            fuse.accept(folder_id, new)
        s = state()
        if kind in (s.get("volumes") or {}):
            s["volumes"][kind]["path"] = str(new)
        else:
            s.setdefault("paths", {})[kind] = str(new)
        _save_state(s)
        try:
            if folder_id:
                st.scan(folder_id)  # what was already there counts at once, and only the rest comes from the server
        except (SyncthingError, AttributeError):
            pass
    finally:
        s = state()
        if folder_id and kind not in (s.get("paused") or []) and kind not in (s.get("trips") or {}) and not s.get("paused_by_hand"):
            st.pause(folder_id, False)
    kept = f" ({reused} files were already there)" if reused else ""
    activity.log(f"{label(kind)} moved to {pretty(new)}{kept}{note}")
    return f"{label(kind)} is now in {pretty(new)}{kept}{note}"


def fill_from(st: Syncthing, kind: str, source: Path, progress=None) -> str:
    """Copies into a copy of the server's (Music, Books, Films, Pineart) the files another folder here already holds, so
    Syncthing finds them and downloads only the rest. The source is only read. A file whose name is taken by another one
    stays as it is; a file the server doesn't have is put back (removed) by the next check, as any change here is."""
    from . import relocate

    s = state()
    folder_id = (s.get("folders") or {}).get(kind)
    if not folder_id and not by_rsync(kind, s):
        raise SyncthingError(f"{label(kind)} doesn't sync here")
    if kind not in MIRRORS:
        raise SyncthingError(f"Only a copy of the server's can be filled from another folder; {label(kind)} syncs both ways")
    source, target = Path(source).expanduser(), local_path(kind)
    if source.resolve() == target.resolve() or source.resolve().is_relative_to(target.resolve()):
        raise SyncthingError("Pick a folder outside the volume")
    if folder_id:
        st.pause(folder_id, True)
    try:
        target.mkdir(parents=True, exist_ok=True)
        plan = relocate.plan(source, target)
        if progress:
            progress(0, plan.total, "Starting")
        brought = relocate.bring(plan, move=False, progress=progress)
        try:
            if folder_id:
                st.scan(folder_id)
        except (SyncthingError, AttributeError):
            pass
    finally:
        s = state()
        if folder_id and kind not in (s.get("paused") or []) and kind not in (s.get("trips") or {}) and not s.get("paused_by_hand"):
            st.pause(folder_id, False)
    said = f"{label(kind)}: {len(plan.files)} files ({size_words(brought)}) copied from {pretty(source)}; only the rest downloads"
    activity.log(said)
    return said


def label(kind: str) -> str:
    """A folder's name: Music, Books... or the name a volume made here was given."""
    vol = (state().get("volumes") or {}).get(kind)
    return vol["name"] if vol else LABELS.get(kind, kind)


VOLUME_PREFIX = "vol-"


def rename_volume(st: Syncthing, kind: str, name: str, server=None) -> str:
    """A new name for a volume. It reaches the server and the other computers (FS-14); offline, or on a server from before
    that, it waits here and goes with a later round (`send_renames`)."""
    name = name.strip()
    s = state()
    vol = (s.get("volumes") or {}).get(kind)
    if not vol:
        raise SyncthingError("Only volumes made here can be renamed")
    if not name:
        raise SyncthingError("A volume needs a name")
    if any(v["name"].lower() == name.lower() for k, v in s["volumes"].items() if k != kind):
        raise SyncthingError(f"There is already a volume called {name}")
    old, vol["name"] = vol["name"], name
    _save_state(s)
    folder_id = (s.get("folders") or {}).get(kind)
    if folder_id:
        try:
            st.rest("PATCH", "/rest/config/folders/" + __import__("urllib.request").request.quote(folder_id), {"label": name})
        except Exception:  # noqa: BLE001  Syncthing's own label is only for its web page
            pass
    activity.log(f"{old} renamed to {name}")
    if folder_id:
        s = state()
        s.setdefault("renames", {})[folder_id] = name
        _save_state(s)
        send_renames(server)
    return f"Renamed to {name}"


def send_renames(server) -> None:
    """New volume names made here and not on the server yet. Never raises: what can't go now waits."""
    s = state()
    waiting = s.get("renames") or {}
    if not waiting or server is None:
        return
    for folder_id, name in list(waiting.items()):
        try:
            answer = server.rename_volume(folder_id, name)
        except ApiError as exc:
            if exc.status == 404:  # a server from before renaming, or not this computer's to rename: it stays here
                waiting.pop(folder_id)
            continue
        except Exception:  # noqa: BLE001  offline: later
            continue
        waiting.pop(folder_id)
        kind = next((k for k, f in (s.get("folders") or {}).items() if f == folder_id), None)
        if kind and kind in (s.get("volumes") or {}):
            s["volumes"][kind]["name"] = answer.get("name") or name
    _save_state(s)


def server_volumes(server) -> list[dict]:
    """The server's volumes, with names other computers gave them taken over here."""
    items = server.volumes()
    s = state()
    by_folder = {f: k for k, f in (s.get("folders") or {}).items()}
    changed = False
    for v in items:
        kind = by_folder.get(v["folder_id"])
        vol = (s.get("volumes") or {}).get(kind) if kind else None
        if vol and vol["name"] != v["name"] and v["folder_id"] not in (s.get("renames") or {}):
            activity.log(f"{vol['name']} was renamed {v['name']} on another computer")
            vol["name"] = v["name"]
            changed = True
    if changed:
        _save_state(s)
    return items


def join_volume(st: Syncthing, cfg: config.Config, folder_id: str, path: Path | None = None) -> str:
    """Joins a volume made on another computer (FS-15): the server shares it with this one, and it syncs into
    the folder picked for it, going through the same fuse and Bin as every two-way folder. Answers its key."""
    s = state()
    if not s.get("computer_id"):
        raise SyncthingError("Folder sync is not set up yet")
    if path is None:  # asked before the server shares anything
        raise SyncthingError("Pick the folder it syncs into")
    path = Path(path).expanduser()
    server = sealed(cfg)
    answer = server.join_volume(folder_id, s["my_device"])
    name = answer.get("name") or folder_id
    if path.exists() and any(path.iterdir()):
        raise SyncthingError(f"{pretty(path)} already has files: pick an empty folder")
    if not st.running():
        st.start()
    kind = VOLUME_PREFIX + folder_id
    st.put_folder(folder_id, name, path, [s["server_device"]], kind="sendreceive", bin_dir=paths.data_dir() / "bin" / name, no_media=True)
    s = state()
    s.setdefault("volumes", {})[kind] = {"name": name, "path": str(path)}
    s.setdefault("folders", {})[kind] = folder_id
    _save_state(s)
    Fuse().mark(folder_id, path)
    activity.log(f"Joined {name}: syncs with {pretty(path)}")
    return kind


def new_volume(st: Syncthing, cfg: config.Config, name: str, path: Path | None = None) -> str:
    """A volume of the user's own, made here and synced both ways: the folder on this computer picked for it, that the server takes as a new volume (POST /api/v1/sync/folders with `volume`, sealed). Answers its
    key; it then goes through the same delete fuse and Bin as every two-way folder."""
    import secrets

    name = " ".join(name.split()).strip()
    if not name:
        raise SyncthingError("A volume needs a name")
    s = state()
    if not s.get("computer_id"):
        raise SyncthingError("Folder sync is not set up yet")
    taken = {label(k).lower() for k in (s.get("folders") or {})}
    if name.lower() in taken:
        raise SyncthingError(f"There is already a volume called {name}")
    if path is None:
        raise SyncthingError("Pick the folder it syncs into")
    path = Path(path).expanduser()
    if not st.running():
        st.start()
    alphabet = "abcdefghijklmnopqrstuvwxyz234567"
    folder_id = "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(2))
    kind = VOLUME_PREFIX + folder_id
    st.put_folder(folder_id, name, path, [s["server_device"]], kind="sendreceive", bin_dir=paths.data_dir() / "bin" / name, no_media=True)
    try:
        answer = sealed(cfg).call("POST", "/folders", {"folder_id": folder_id, "device_id": s["my_device"], "volume": name})
    except Exception:
        st.remove_folder(folder_id)
        raise
    s = state()
    s.setdefault("volumes", {})[kind] = {"name": answer.get("name") or name, "path": str(path)}
    s.setdefault("folders", {})[kind] = folder_id
    _save_state(s)
    Fuse().mark(folder_id, path)
    activity.log(f"New volume {answer.get('name') or name}: syncs with {pretty(path)}")
    return kind


def stop_volume(st: Syncthing, kind: str) -> str:
    """Stops syncing a volume made here; its files stay on this computer and on the server."""
    s = state()
    folder_id = (s.get("folders") or {}).pop(kind, None)
    name = label(kind)
    (s.get("volumes") or {}).pop(kind, None)
    (s.get("trips") or {}).pop(kind, None)
    s["paused"] = [k for k in (s.get("paused") or []) if k != kind]
    _save_state(s)
    if folder_id:
        try:
            st.remove_folder(folder_id)
        except SyncthingError:
            pass
        Fuse().forget(folder_id)
    activity.log(f"{name} no longer syncs; its files stay")
    return f"{name} no longer syncs; its files stay"


def pretty(path: Path) -> str:
    """~/Curo/Music rather than /home/name/Curo/Music."""
    return "~/" + str(path.relative_to(Path.home())) if path.is_relative_to(Path.home()) else str(path)


def bin_dir(kind: str) -> Path:
    """Where a sync puts what it deletes or replaces in this folder, by the name people know it by (a volume's own name)."""
    return paths.data_dir() / "bin" / label(kind)


def _state_file() -> Path:
    return paths.data_dir() / "folders.json"


def state() -> dict[str, Any]:
    try:
        return json.loads(_state_file().read_text())
    except (OSError, ValueError):
        return {}


def sidebar(cfg: config.Config | None = None) -> None:
    """Keeps the Files sidebar in step with what syncs here (files/bookmarks.py); quietly does nothing when it can't."""
    from . import bookmarks

    cfg = cfg or config.load()
    s = state()
    ours = s.get("bookmarks") or []
    wanted = {} if not cfg.sidebar_bookmarks else {k: (local_path(k), label(k)) for k in (s.get("folders") or {})}
    try:
        mine = bookmarks.sync(wanted, ours)
    except OSError:
        return
    if mine != ours:
        s["bookmarks"] = mine
        _save_state(s)


def _save_state(value: dict[str, Any]) -> None:
    _state_file().write_text(json.dumps(value, indent=2))


def folder_type(kind: str) -> str:
    return "receiveonly" if kind in MIRRORS else "sendreceive"


PUBLIC = ("The server said no through its public address. Check the code and the password, or at home type the address "
          "Settings, Connections, Computers shows, such as http://192.168.1.10:8300.")
NO_PAIRING = "This server can't connect computers yet. Update it (sudo curo-ctl update on the server), then connect again."
REFUSED = ("The server said no: the code or the password was not right, the code is older than ten minutes, or this computer is "
           "not on the same network as the server. Make a new code and try again.")


def refusal(exc) -> str:
    """Why pairing failed, in words. The server never says why it refuses (always the 401 of any API address without a
    token), but a 404 means the address is missing there (a server from before pairing), and a Cloudflare answer means the
    public address, which pairing never accepts."""
    if exc.status == 404:
        return NO_PAIRING
    if getattr(exc, "tunnel", False):
        return PUBLIC
    if exc.status in (401, 403):
        return REFUSED
    return str(exc) or f"The server answered {exc.status}"


NOT_HOME = "You're not on the server's home network. Connect from home, then this computer syncs from anywhere."


def find_home(where: dict) -> str:
    """The server's home address, from its answer through the domain: the first one that answers here and proves it is the
    same server (the nonce's proof matches) before the password goes there. None reachable: not at home."""
    import hmac

    from ..api.transport import Transport

    nonce, proof = str(where.get("nonce") or ""), str(where.get("proof") or "")
    for address in where.get("addresses") or []:
        try:
            got = Transport(address, "", 3).request("GET", "/api/v1/sync/hello", {"nonce": nonce})
        except Exception:  # noqa: BLE001  not reachable from here
            continue
        if proof and hmac.compare_digest(str((got or {}).get("proof") or ""), proof):
            return address
    raise SyncthingError(NOT_HOME)


def pair(st: Syncthing, cfg: config.Config, code: str, password: str) -> dict[str, str]:
    """Pairs folder sync in person (canon 5.1, FS-8): only on the home network, with the one-time code from the server's
    Settings, Connections and the account password. Makes this computer's device key and pairs both Syncthings."""
    from ..api.transport import ApiError
    from . import device

    st.start()
    mine = st.device_id()
    at = cfg.server

    def ask(address: str):
        return device.pair(address, code, password, cfg.device_name or "Curodesk for GNOME", mine, sorted([*LABELS, "volumes"]))

    try:
        try:
            answer, where = ask(at)
        except ApiError as exc:
            if not (exc.status == 409 and exc.code == "not_home"):
                raise
            at = find_home(exc.current or {})  # typed the domain: pairing happens at the home address it points to
            answer, where = ask(at)
    except ApiError as exc:
        raise SyncthingError(refusal(exc)) from None
    if answer.get("token"):  # one code: the computer's own API connection comes with the pairing (FS-16)
        from .. import tokens

        tokens.store(answer["token"], cfg.server)
    host = urlparse(at).hostname or "127.0.0.1"  # the home address: Syncthing goes straight there at home
    st.add_device(answer["server_syncthing_id"], "Curodesk server", [f"tcp://{host}:{answer.get('sync_port') or 22000}", "dynamic"])
    s = state()
    s.update(server_device=answer["server_syncthing_id"], my_device=mine, computer_id=answer["computer_id"], key_kept=where,
             server_host=host, sync_port=int(answer.get("sync_port") or 22000), where="home")
    _save_state(s)
    activity.log(f"Folder sync paired in person; this computer's key is kept in the {'TPM' if where == 'tpm2' else where}")
    return {"mine": mine, "server": answer["server_syncthing_id"], "key": where, "api": bool(answer.get("token"))}


def forget_pairing() -> None:
    """This computer's side of the pairing, forgotten (Disconnect); folder choices stay for a later Connect."""
    s = state()
    for key in ("server_device", "my_device", "computer_id", "key_kept", "server_host", "sync_port", "where"):
        s.pop(key, None)
    _save_state(s)


def route(st: Syncthing, pipe, home: bool | None = None) -> str:
    """Home or away (canon 5.1): at home the server's Syncthing is reached straight on the LAN, at full speed; away, through the
    pipe, with Photos and Pineart capped and Music, Books and Films paused until home. Answers "home" or "away"."""
    from . import pipe as pipe_mod

    cfg = config.load()
    cap = max(256, int(cfg.away_kbps or pipe_mod.AWAY_CAP_KBPS))
    home_only = set() if cfg.media_away else pipe_mod.HOME_ONLY
    s = state()
    device, host, port = s.get("server_device"), s.get("server_host"), int(s.get("sync_port") or 22000)
    if not device or not host:
        return ""
    if home is None:
        home = pipe_mod.at_home(host, port)
    where = "home" if home else "away"
    st.set_device(device, addresses=[f"tcp://{host}:{port}"] if home else [pipe.address],
                  maxSendKbps=0 if home else cap, maxRecvKbps=0 if home else cap)
    held = set(s.get("away_paused") or [])
    trips = s.get("trips") or {}
    for kind, folder_id in (s.get("folders") or {}).items():
        if kind not in home_only and kind not in held:
            continue
        if not home and kind in home_only and kind not in held and kind not in trips:
            st.pause(folder_id, True)
            held.add(kind)
        elif (home or kind not in home_only) and kind in held:
            if kind not in trips and not s.get("paused_by_hand") and kind not in (s.get("paused") or []):
                st.pause(folder_id, False)
            held.discard(kind)
    if where != s.get("where"):
        activity.log("Away from home: notes, α, Photos and Pineart keep syncing through the pipe (Photos and Pineart slower); "
                     "Music, Books and Films wait for home" if not home else "Home again: everything syncs straight with the server")
    s.update(where=where, away_paused=sorted(held))
    _save_state(s)
    return where


def sealed_or_none(cfg: config.Config):
    try:
        return sealed(cfg)
    except (SyncthingError, PermissionError):
        return None


def sealed(cfg: config.Config):
    from .device import Sealed

    s = state()
    if not s.get("computer_id"):
        raise SyncthingError("This computer is not connected yet: at home, run `curo pair` with a code from Settings, Connections, Computers")
    return Sealed(cfg.server, s["computer_id"])


def apply(api: Api | None, st: Syncthing, cfg: config.Config) -> list[str]:
    """Makes the folders match the settings: kept ones shared and syncing, ones turned off stopped (their files stay).
    Sharing goes through the sealed, signed calls; the API token plays no part in folder sync."""
    s = state()
    if not s.get("computer_id"):
        if any(mode == "keep" for mode in cfg.folders.values()):
            raise SyncthingError("This computer is not connected yet: at home, run `curo pair` with a code from Settings, Connections, Computers")
        return []
    if not st.running():
        st.start()
    server = None
    shared: dict[str, str] = s.setdefault("folders", {})  # kind -> folder id
    said = []
    from .mirror import KINDS as MIRRORED

    for kind, mode in cfg.folders.items():
        if kind.startswith(VOLUME_PREFIX):
            continue  # volumes made here: new_volume and stop_volume
        if s.get("rsync") and kind in MIRRORED:  # Music, Books, Films come by rsync once the server offers it (files/mirrors_run.py)
            if kind in shared:  # was Syncthing's: it stops, the files stay where they are and rsync goes on from them
                try:
                    st.remove_folder(shared[kind])
                except SyncthingError:
                    pass
                Fuse().forget(shared[kind])
                del shared[kind]
                said.append(f"{LABELS.get(kind, kind)} now comes by rsync at home, into {pretty(local_path(kind))}")
            if mode != "keep" and kind in (s.get("mirrors") or {}):  # turned off: no rounds, no row, no old problem left
                del s["mirrors"][kind]
                s["paused"] = [k for k in (s.get("paused") or []) if k != kind]
                (s.get("paths") or {}).pop(kind, None)
                said.append(f"{LABELS.get(kind, kind)} no longer syncs; its files stay on this computer")
            continue
        if mode != "keep" and kind in (s.get("mirrors") or {}) and kind not in shared:  # an old rsync row, turned off
            del s["mirrors"][kind]
            s["paused"] = [k for k in (s.get("paused") or []) if k != kind]
            said.append(f"{LABELS.get(kind, kind)} no longer syncs; its files stay on this computer")
            continue
        if mode == "keep" and kind not in shared:
            server = server or sealed(cfg)
            answer = server.share(kind, s["my_device"])
            mode = "sendonly" if answer.get("receive_only") else folder_type(kind)
            st.put_folder(answer["folder_id"], LABELS.get(kind, kind), local_path(kind), [s["server_device"]],
                          kind=mode, bin_dir=bin_dir(kind), no_media=kind == "home")
            Fuse().mark(answer["folder_id"], local_path(kind))
            shared[kind] = answer["folder_id"]
            said.append(f"{LABELS.get(kind, kind)} now syncs with {pretty(local_path(kind))}")
        elif mode != "keep" and kind in shared:
            try:
                st.remove_folder(shared[kind])
            except SyncthingError:
                pass
            said.append(f"{LABELS.get(kind, kind)} no longer syncs; its files stay on this computer")
            Fuse().forget(shared[kind])
            s.get("trips", {}).pop(kind, None)
            s["paused"] = [k for k in (s.get("paused") or []) if k != kind]
            (s.get("paths") or {}).pop(kind, None)
            del shared[kind]
    _save_state(s)
    for line in said:
        activity.log(line)
    return said


def status(st: Syncthing) -> list[dict[str, Any]]:
    """One row per folder, in plain words: Up to date, Syncing 40%, Paused, or the problem."""
    s = state()
    rows = []
    running = st.running()
    connected = running and s.get("server_device") and st.connected(s["server_device"])
    for kind, m in (s.get("mirrors") or {}).items():  # by rsync (files/mirrors_run.py): what its last run said
        if kind not in (s.get("folders") or {}):
            total = m.get("total_bytes") or 0
            rows.append({"kind": kind, "label": label(kind), "path": str(local_path(kind)), "state": m.get("state") or "Starting",
                         "files": 0, "done": round(100 * (m.get("done_bytes") or 0) / total) if total else
                         (0 if str(m.get("state") or "").startswith("Syncing") else 100), "by": "rsync",
                         "bytes": m.get("done_bytes") or 0, "need": max(0, total - (m.get("done_bytes") or 0))})
    for kind, folder_id in (s.get("folders") or {}).items():
        row = {"kind": kind, "label": label(kind), "path": str(local_path(kind)), "state": "Off", "files": 0, "done": 0}
        if running:
            try:
                info = st.folder_status(folder_id)
                cfgs = {f["id"]: f for f in st.folders()}
                total, need = info.get("globalBytes", 0), info.get("needBytes", 0)
                row["files"] = info.get("localFiles", 0)
                row["bytes"] = info.get("localBytes", 0)  # what is on this computer now, also while it syncs
                row["done"] = 100 if not total else round(100 * (total - need) / total)
                row["need"] = need  # what is still to come: Secretary works out the rate and the time left from it
                if kind in (s.get("away_paused") or []):
                    row["state"] = "Waits for home"
                elif kind in (s.get("trips") or {}):
                    row["state"] = "Paused: " + s["trips"][kind]["reason"]
                elif cfgs.get(folder_id, {}).get("paused"):
                    row["state"] = "Paused"
                elif info.get("error"):
                    row["state"] = "Problem: " + info["error"]
                elif not connected:
                    row["state"] = "Waiting for the server"
                elif info.get("state") in ("syncing", "sync-preparing", "scanning") or need:
                    row["state"] = f"Syncing {row['done']}%"
                else:
                    row["state"] = "Up to date"
            except SyncthingError as exc:
                row["state"] = "Problem: " + str(exc)
        rows.append(row)
    return rows


def link_mbit(host: str) -> int:
    """The speed this PC's network link runs at toward `host` (Mbit/s), 0 when it can't be told (Wi-Fi often can't)."""
    import subprocess

    try:
        out = subprocess.run(["ip", "route", "get", host], capture_output=True, text=True, timeout=5).stdout
        dev = out.split(" dev ", 1)[1].split()[0]
        return max(0, int(Path(f"/sys/class/net/{dev}/speed").read_text().strip()))
    except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
        return 0


def server_link(st: Syncthing) -> dict[str, Any]:
    """Secretary's Syncing group: whether this computer's Syncthing has the server now, and when it last had it."""
    device = state().get("server_device")
    if not device or not st.running():
        return {"connected": False, "last_seen": ""}
    try:
        return {"connected": st.connected(device), "last_seen": st.last_seen(device)}
    except SyncthingError:
        return {"connected": False, "last_seen": ""}


def _by_sync(st: Syncthing, folder_id: str, root: Path):
    """A change Syncthing made itself (the server's copy arriving) matches Syncthing's own record of the file; a change
    made here does not, because nothing has scanned it yet."""
    asked = [0]

    def check(path: str, now: Entry | None) -> bool:
        asked[0] += 1
        if asked[0] > 5000:  # a huge batch: treat the rest as made here, the safe side
            return False
        local = st.file_info(folder_id, path.replace(os.sep, "/")).get("local") or {}
        if not local:
            return False
        if now is None:
            return bool(local.get("deleted"))
        try:
            modified = datetime.fromisoformat(local["modified"].replace("Z", "+00:00")).timestamp()
        except (KeyError, ValueError):
            return False
        return int(local.get("size", -1)) == now.size and abs(modified - now.mtime / 1e9) < 2

    return check


def check(st: Syncthing, fuse: Fuse | None = None, busy: set[str] | None = None) -> list[tuple[str, Verdict]]:
    """Curo's scan round. Mirrors: scan, and put back anything changed here. Two-way folders: the delete fuse decides
    whether the batch goes out. Answers the folders that tripped this round."""
    from .. import urgency

    if (urgency.active() or {}).get("scope") in ("files", "all"):
        return []  # stopped until the person chooses: nothing is looked at or sent
    cfg = config.load()
    s = state()
    fuse = fuse or Fuse()
    trips = s.setdefault("trips", {})
    tripped = []
    for kind, folder_id in (s.get("folders") or {}).items():
        if kind in trips:
            continue  # waiting for the user's answer
        if busy and folder_id in busy:
            continue  # someone is still editing there: looked at once the grace window has passed
        if kind in MIRRORS and folder_id in (s.get("looked") or {}):
            try:  # a copy still coming in: every file that lands would mean a walk of the whole folder, holding the loop
                if st.folder_status(folder_id).get("needBytes"):
                    continue
            except SyncthingError:
                pass
        root = local_path(kind)
        name = label(kind)
        try:
            ignored = [line for line in st.ignores(folder_id) if line and not line.startswith("//") and line != MARKER_LINE]
            if kind not in MIRRORS and root.is_dir():  # the same file changed on two computers: the later keeps the name
                from .conflicts import settle

                settled = settle(root, bin_dir(kind))
                if settled:
                    fuse.expect(folder_id, [kept for kept, _b in settled])
                    activity.log(f"{name}: {len(settled)} file(s) changed on two computers; the later change kept, "
                                 f"the other in the Bin" if any(b for _k, b in settled) else
                                 f"{name}: {len(settled)} file(s) brought back under their name")
            s.setdefault("looked", {})[folder_id] = True
            v = fuse.check(folder_id, root, ignored, _by_sync(st, folder_id, root))
            if v.first_look:
                fuse.mark(folder_id, root)
                st.scan(folder_id)
                fuse.accept(folder_id, root)
                continue
            if not v.ok and (kind not in MIRRORS or v.reason.startswith((str(root), "its marker", "it now sits"))):
                st.pause(folder_id, True)
                trips[kind] = {"reason": v.reason, "gone": v.gone[:20000], "gone_count": len(v.gone), "rewritten_paths": v.rewritten[:20000],
                               "rewritten": len(v.rewritten), "at": time.time()}
                tripped.append((kind, v))
                activity.log(f"{name}: {v.reason}, so syncing is paused. Run `curo folders yes {kind}` if you meant it, "
                             f"or `curo folders restore {kind}` to bring the files back.", "warning")
                continue
            reason = (urgency.count_files(len(v.gone) + len(v.rewritten), v.files_before, cfg, folder=kind)
                      if kind not in MIRRORS else None)
            if reason:  # too much across all folders: every folder stops before this batch goes out
                for other in (s.get("folders") or {}).values():
                    st.pause(other, True)
                s["urgency_paused"] = True
                trips[kind] = {"reason": reason, "gone": v.gone[:20000], "gone_count": len(v.gone), "at": time.time(),
                               "rewritten_paths": v.rewritten[:20000], "rewritten": len(v.rewritten), "urgency": True}
                _save_state(s)
                urgency.block("files", reason, folder=kind)
                return tripped
            st.scan(folder_id)
            if kind in MIRRORS:
                changed = int(st.folder_status(folder_id).get("receiveOnlyTotalItems") or 0)
                if changed:
                    st.revert(folder_id)
                    activity.log(f"{name} is a copy of the server's: {changed} changes made here were put back")
            elif v.gone or v.rewritten or v.added or v.moved:
                activity.log(f"{name}: sent {v.words()}")
            fuse.accept(folder_id, root)
        except (SyncthingError, OSError) as exc:
            activity.log(f"{name}: could not check ({exc})", "warning")
    _save_state(s)
    return tripped


def resolve(st: Syncthing, kind: str, answer: str, wait: float = 600, server=None) -> str:
    """The user's answer to a trip: "yes" sends the batch as it is; "restore" brings back from the server what went
    missing or was rewritten here, then syncs on."""
    s = state()
    folder_id = (s.get("folders") or {}).get(kind)
    name = label(kind)
    if not folder_id:
        raise SyncthingError(f"{name} is not syncing")
    fuse, root = Fuse(), local_path(kind)
    trip = (s.get("trips") or {}).pop(kind, None)
    if answer == "yes":
        if trip and server is not None:  # one question, not two: the server's own fuse lets exactly this batch through
            try:
                server.expect(folder_id, [p.replace(os.sep, "/") for p in trip.get("gone") or []],
                              [p.replace(os.sep, "/") for p in trip.get("rewritten_paths") or []])
            except Exception as exc:  # noqa: BLE001  offline: the server may ask once more, nothing is lost
                activity.log(f"{name}: could not tell the server in advance ({exc}); it may ask you once more", "warning")
        fuse.mark(folder_id, root)
        st.pause(folder_id, False)
        st.scan(folder_id)
        fuse.accept(folder_id, root)
        said = f"{name}: sent as it is" + (f" ({trip['gone_count']} removed)" if trip else "")
    elif answer == "restore":
        root.mkdir(parents=True, exist_ok=True)
        fuse.mark(folder_id, root)
        st.set_type(folder_id, "receiveonly")  # changes made here become "local changes" that revert puts back
        st.pause(folder_id, False)
        st.scan(folder_id)
        st.revert(folder_id)
        deadline = time.time() + wait
        while time.time() < deadline:
            time.sleep(2)
            info = st.folder_status(folder_id)
            if info.get("state") == "idle" and not info.get("needFiles") and not info.get("receiveOnlyTotalItems"):
                break
        st.set_type(folder_id, folder_type(kind))
        fuse.accept(folder_id, root)
        said = f"{name}: files brought back from the server"
    else:
        raise ValueError(answer)
    s.setdefault("counts", {}).pop(kind, None)
    _save_state(s)
    activity.log(said)
    return said


def resume(st: Syncthing, kind: str) -> str:
    return resolve(st, kind, "yes")


def server_only(st: Syncthing, kind: str, sub: str, on: bool = True) -> str:
    """Keeps a sub-folder of a read-only mirror on the server only (canon 5.1 case 11): it goes into the ignore list, so
    this is never a delete on the server; the copy here is removed to free space. `on=False` brings it back."""
    s = state()
    folder_id = (s.get("folders") or {}).get(kind)
    name = label(kind)
    if not folder_id:
        raise SyncthingError(f"{name} is not syncing")
    if kind not in MIRRORS:
        raise SyncthingError(f"{name} goes both ways; only Music, Books, Films and Pineart can keep parts on the server only")
    sub = sub.strip("/")
    target = (local_path(kind) / sub).resolve()
    if not target.is_relative_to(local_path(kind).resolve()) or not sub:
        raise SyncthingError("Give a sub-folder inside the folder")
    line = "/" + sub
    lines = [x for x in st.ignores(folder_id) if x != line]
    if on:
        st.set_ignores(folder_id, lines + [line])
        freed = 0
        if target.is_dir():
            freed = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
            shutil.rmtree(target)
        Fuse().accept(folder_id, local_path(kind))
        said = f"{name}/{sub} now stays on the server only ({size_words(freed)} freed here)"
    else:
        st.set_ignores(folder_id, lines)
        st.scan(folder_id)
        said = f"{name}/{sub} comes back to this computer"
    activity.log(said)
    return said


def storage(st: Syncthing | None = None) -> dict[str, Any]:
    """Sizes from the fuse's index, free disk, and the server-only parts."""
    s = state()
    fuse = Fuse()
    rows = []
    for kind, folder_id in (s.get("folders") or {}).items():
        files, total, parts = fuse.sizes(folder_id)
        only = []
        if st is not None:
            try:
                only = [x.lstrip("/") for x in st.ignores(folder_id) if x.startswith("/") and x != MARKER_LINE]
                # The fuse's index is drawn at Curo's own scan rounds; Syncthing knows what has arrived since (a first copy
                # showed "17 B" while hundreds of songs came in).
                info = st.folder_status(folder_id)
                if info.get("localBytes", 0) > total:
                    files, total = info.get("localFiles", files), info["localBytes"]
            except SyncthingError:
                pass
        rows.append({"kind": kind, "label": label(kind), "files": files, "bytes": total, "mirror": kind in MIRRORS,
                     "parts": sorted(((k or "(top)", v) for k, v in parts.items()), key=lambda kv: -kv[1])[:12], "server_only": only})
    du = shutil.disk_usage(sync_disk())
    bin_bytes = sum(f.stat().st_size for f in (paths.data_dir() / "bin").rglob("*") if f.is_file()) if (paths.data_dir() / "bin").exists() else 0
    return {"folders": rows, "disk_total": du.total, "disk_free": du.free, "disk_used_share": 1 - du.free / du.total,
            "warn": du.free / du.total < config.load().disk_warn_percent / 100, "bin_bytes": bin_bytes,
            "bin_path": str(paths.data_dir() / "bin")}


def pause_all(st: Syncthing, paused: bool) -> str:
    """Pauses every folder by hand (or lets them go again). A folder the fuse stopped stays stopped until it is answered."""
    s = state()
    trips = s.get("trips") or {}
    held = set(s.get("away_paused") or [])
    for kind, folder_id in (s.get("folders") or {}).items():
        if kind in trips or (not paused and (kind in held or kind in (s.get("paused") or []))):
            continue  # resuming leaves a folder paused on its own (by hand, by the fuse, or waiting for home) as it was
        st.pause(folder_id, paused)
    s["paused_by_hand"] = paused
    _save_state(s)
    said = "Folder sync paused by hand" if paused else "Folder sync goes on"
    activity.log(said)
    return said
