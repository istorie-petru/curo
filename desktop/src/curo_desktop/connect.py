"""Connecting this computer to a Curo server with one code (FS-16, canon 5.2).

At home, with the code shown under Settings, Connections, Computers and the account password, one call pairs everything:
the server keeps this computer's public key for folder sync and answers with the computer's own API connection for tasks,
calendar, contacts and music. Nobody makes a token by hand. The background service is then started and set to start with
the session. Disconnect here, or Remove on the server, ends both.
"""

from __future__ import annotations

import socket

from . import activity, config, tokens


TOO_OLD = ("This Curodesk server is older than this app. Update it (sudo curo-ctl update on the server), then connect "
           "again. If it now lists this computer under Computers, remove it there.")


def server_address(text: str) -> str:
    text = text.strip().rstrip("/")
    if "://" in text:
        return text
    host = text.split(":")[0]
    local = host.endswith((".local", ".lan", ".home")) or host[:1].isdigit() or host == "localhost"
    return ("http://" if local else "https://") + text


def connect(server: str, code: str, password: str, name: str = "") -> dict[str, str]:
    """Pairs this computer. Answers {"server", "key", "service"}; raises with a plain reason when the server says no."""
    from .files import folders
    from .files.syncthing import Syncthing, SyncthingError
    from .service import set_autostart

    cfg = config.load()
    before = cfg.server
    cfg.server = server_address(server)
    cfg.device_name = name or cfg.device_name or socket.gethostname()
    config.save(cfg)
    try:
        got = folders.pair(Syncthing(), cfg, code, password)
    except Exception:
        cfg.server = before
        config.save(cfg)
        raise
    if not got.get("api"):  # a server from before one code: undo the half pairing and say what to do
        try:
            sealed = folders.sealed_or_none(config.load())
            if sealed is not None:
                sealed.call("POST", "/leave", {})
        except Exception:  # noqa: BLE001  an old server has no leave: Remove it there if it shows
            pass
        forget_here()
        raise SyncthingError(TOO_OLD)
    activity.log(f"Connected to {cfg.server}")
    try:
        folders.apply(None, Syncthing(), cfg)
    except Exception as exc:  # noqa: BLE001  folders can be set up later in Manage; the connection stands
        activity.log(f"Folders: {exc}", "warning")
    return {"server": cfg.server, "key": got["key"], "service": set_autostart(True)}


def disconnect() -> str:
    """Ends the connection on both sides: the server is told (it drops the key, the API connection and the Syncthing device),
    then this computer forgets them. Offline, it is forgotten here and Remove in Settings ends it there."""
    from .files import folders

    told = False
    try:
        sealed = folders.sealed_or_none(config.load())
        if sealed is not None:
            told = bool(sealed.call("POST", "/leave", {}).get("left"))
    except Exception:  # noqa: BLE001  unreachable or already removed there
        told = False
    forget_here()
    activity.log("Disconnected" + ("" if told else "; the server wasn't reached, Remove it there under Settings, Connections"))
    return "Disconnected" if told else "Disconnected here; remove it on the server too"


def forget_here() -> None:
    """This computer's side of the connection, forgotten: the API connection, the device key, the pairing. The local copy of
    tasks, events, contacts and folders stays."""
    from .files import device, folders

    tokens.forget()
    device.forget()
    folders.forget_pairing()
    try:  # Curo's own Syncthing (never the person's own one): nothing left to sync with, so it stops now
        from .files.syncthing import Syncthing

        Syncthing().stop()
    except Exception:  # noqa: BLE001
        pass
    cfg = config.load()
    cfg.server = ""
    config.save(cfg)


def removed_on_server() -> bool:
    """After the server refused this computer's API connection: was the computer removed there (Remove, or its connection
    revoked)? Then this side is forgotten too, so the app offers Connect instead of failing every round. The signed folder
    call decides, so a passing hiccup never disconnects anyone."""
    from .api.transport import ApiError
    from .files import folders

    try:
        sealed = folders.sealed_or_none(config.load())
        if sealed is not None:
            sealed.status()
            return False  # the computer is still known: the refusal was something else
    except ApiError as exc:
        if exc.status not in (401, 403, 404):
            return False
    except Exception:  # noqa: BLE001  unreachable: decide nothing now
        return False
    forget_here()
    activity.log("This computer was removed in Curodesk; connect again at home to sync", "warning")
    return True
