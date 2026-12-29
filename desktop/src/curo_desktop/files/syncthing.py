"""Curo's own Syncthing on the desktop. It is a separate instance from any Syncthing the user runs themselves: its own home
folder (data/syncthing), its own GUI port on the loopback address only (8486) and its own sync port (22020), no local
discovery broadcasts, no relays, no browser, no auto-upgrade, no usage reports. The user never opens it: Curo drives it
through its REST API with a key it made. A Syncthing the user starts by hand keeps its own config and ports, untouched.
"""

from __future__ import annotations

import json
import os
import secrets as pysecrets
import shutil
import signal
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .. import paths

GUI_PORT = int(os.environ.get("CURO_SYNCTHING_GUI_PORT", "8486"))
SYNC_PORT = int(os.environ.get("CURO_SYNCTHING_PORT", "22020"))


MARKER_LINE = "/.curodav-folder"
# Two-way volumes and Home hold plain files, never audio or video (István, 2026-12-27: "never allow mp3 or mp4 on these
# volumes or the explorer"): Music, Films and Photos have their own places. Ignored here, so they are never sent; the server
# refuses them too and keeps listing what it already has.
MEDIA = ("mp3", "flac", "ogg", "opus", "m4a", "aac", "wav", "wma", "aiff", "alac", "ape", "wv", "mka",
         "mp4", "m4v", "mkv", "avi", "mov", "webm", "wmv", "flv", "mpg", "mpeg", "ts", "3gp")
MEDIA_LINES = [f"(?i)*.{ext}" for ext in MEDIA]
BIN_DAYS = 90  # canon 5.1: deleted or replaced files are kept 90 days


class SyncthingError(RuntimeError):
    pass


def binary() -> str | None:
    return os.environ.get("CURO_SYNCTHING_BIN") or shutil.which("syncthing")


def major(exe: str) -> int:
    """Syncthing's major version: 2 renamed --logfile and dropped --no-default-folder (Debian 12 still has 1.x)."""
    try:
        out = subprocess.run([exe, "--version"], capture_output=True, timeout=10).stdout.decode()
        return int(out.split()[1].lstrip("v").split(".")[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 1


class Syncthing:
    def __init__(self, home: Path | None = None, gui_port: int = GUI_PORT, sync_port: int = SYNC_PORT):
        self.home = home or paths.data_dir() / "syncthing"
        self.gui_port, self.sync_port = gui_port, sync_port
        self.pid_file = paths.runtime_dir() / "syncthing.pid" if home is None else self.home / "curodav.pid"
        self.log_file = paths.state_dir() / "syncthing.log" if home is None else self.home / "syncthing.log"

    # setup -----------------------------------------------------------------------------------------------------------
    @property
    def config_file(self) -> Path:
        return self.home / "config.xml"

    def ensure_config(self) -> None:
        exe = binary()
        if not exe:
            raise SyncthingError("Syncthing is not installed. Install the syncthing package; Curodesk runs its own copy of it.")
        if not self.config_file.exists():
            self.home.mkdir(parents=True, exist_ok=True)
            args = [exe, "generate", f"--home={self.home}"] + (["--no-default-folder"] if major(exe) < 2 else [])
            done = subprocess.run(args, capture_output=True, timeout=120, env={**os.environ, "STNODEFAULTFOLDER": "1"})
            if done.returncode != 0:
                raise SyncthingError("Syncthing could not set itself up: " + done.stderr.decode("utf-8", "replace")[-300:])
        tree = ET.parse(self.config_file)
        root = tree.getroot()
        for folder in root.findall("folder"):
            if folder.get("id") == "default":  # Syncthing's own ~/Sync, never Curo's
                root.remove(folder)
        gui = root.find("gui")
        gui.set("enabled", "true")
        gui.set("tls", "false")
        _set(gui, "address", f"127.0.0.1:{self.gui_port}")
        if not (gui.findtext("apikey") or "").strip():
            _set(gui, "apikey", pysecrets.token_urlsafe(32))
        gui.set("debugging", "false")
        _set(gui, "insecureSkipHostcheck", "false")
        opts = root.find("options")
        for el in opts.findall("listenAddress"):
            opts.remove(el)
        for addr in (f"tcp://0.0.0.0:{self.sync_port}", f"quic://0.0.0.0:{self.sync_port}"):
            ET.SubElement(opts, "listenAddress").text = addr
        for key, value in {"globalAnnounceEnabled": "false", "localAnnounceEnabled": "false", "relaysEnabled": "false",
                           "natEnabled": "false", "startBrowser": "false", "urAccepted": "-1", "urSeen": "3", "autoUpgradeIntervalH": "0",
                           "crashReportingEnabled": "false", "announceLANAddresses": "false"}.items():
            _set(opts, key, value)
        tree.write(self.config_file)

    @property
    def api_key(self) -> str:
        try:
            return (ET.parse(self.config_file).getroot().find("gui").findtext("apikey") or "").strip()
        except (OSError, ET.ParseError, AttributeError):
            return ""

    # process ---------------------------------------------------------------------------------------------------------
    def pid(self) -> int | None:
        try:
            pid = int(self.pid_file.read_text())
            os.kill(pid, 0)
            return pid
        except (OSError, ValueError):
            return None

    def running(self) -> bool:
        if not self.pid():
            return False
        try:
            self.rest("GET", "/rest/system/ping", timeout=3)
            return True
        except SyncthingError:
            return False

    def start(self) -> None:
        if self.running():
            return
        self.ensure_config()
        log = open(self.log_file, "ab")
        env = dict(os.environ, STNOUPGRADE="1", STGUIADDRESS=f"127.0.0.1:{self.gui_port}")
        proc = subprocess.Popen([binary(), "serve", f"--home={self.home}", "--no-browser", "--no-restart", (f"--log-file={self.log_file}" if major(binary()) >= 2 else f"--logfile={self.log_file}")],
                                stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=env, start_new_session=True)
        self.pid_file.write_text(str(proc.pid))
        for _ in range(100):
            time.sleep(0.2)
            if proc.poll() is not None:
                raise SyncthingError("Syncthing stopped right after starting; see " + str(self.log_file))
            try:
                self.rest("GET", "/rest/system/ping", timeout=2)
                return
            except SyncthingError:
                continue
        raise SyncthingError("Syncthing did not answer after 20 seconds")

    def stop(self) -> None:
        pid = self.pid()
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
                for _ in range(50):
                    time.sleep(0.1)
                    os.kill(pid, 0)
            except OSError:
                pass
        self.pid_file.unlink(missing_ok=True)

    # REST ------------------------------------------------------------------------------------------------------------
    def rest(self, method: str, path: str, body: Any = None, timeout: float = 15) -> Any:
        req = urllib.request.Request(f"http://127.0.0.1:{self.gui_port}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("X-API-Key", self.api_key)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raise SyncthingError(f"Syncthing said {exc.code}: {exc.read()[:200].decode('utf-8', 'replace')}") from None
        except (urllib.error.URLError, OSError) as exc:
            raise SyncthingError(f"Syncthing is not answering: {exc}") from None
        return json.loads(raw) if raw.strip() else None

    def device_id(self) -> str:
        return self.rest("GET", "/rest/system/status")["myID"]

    def add_device(self, device_id: str, name: str, addresses: list[str]) -> None:
        self.rest("PUT", "/rest/config/devices/" + urllib.request.quote(device_id),
                  {"deviceID": device_id, "name": name, "addresses": addresses or ["dynamic"], "autoAcceptFolders": False})

    def set_device(self, device_id: str, **fields: Any) -> None:
        self.rest("PATCH", "/rest/config/devices/" + urllib.request.quote(device_id), fields)

    def folders(self) -> list[dict[str, Any]]:
        return self.rest("GET", "/rest/config/folders") or []

    def put_folder(self, folder_id: str, label: str, path: Path, device_ids: list[str], kind: str = "sendreceive", bin_dir: Path | None = None,
                   no_media: bool = False) -> None:
        """A folder shared with the server. What a sync deletes or replaces here goes to the Curo Bin (kept 90 days).
        Syncthing never scans on its own (no watcher, no timed rescans): Curo checks each batch first, then asks for a scan."""
        path.mkdir(parents=True, exist_ok=True)
        versioning = {"type": "trashcan", "params": {"cleanoutDays": str(BIN_DAYS)}, "fsPath": str(bin_dir) if bin_dir else "", "fsType": "basic"}
        self.rest("PUT", "/rest/config/folders/" + urllib.request.quote(folder_id),
                  {"id": folder_id, "label": label, "path": str(path), "type": kind, "devices": [{"deviceID": d} for d in device_ids],
                   "versioning": versioning, "fsWatcherEnabled": False, "rescanIntervalS": 0, "ignorePerms": True})
        lines = self.ignores(folder_id)
        head = [] if MARKER_LINE in lines else [MARKER_LINE]  # Curo's marker stays here (a receive-only folder would put it "back" away)
        tail = [x for x in MEDIA_LINES if no_media and x not in lines]
        if head or tail:
            self.set_ignores(folder_id, head + lines + tail)

    def set_type(self, folder_id: str, kind: str) -> None:
        self.rest("PATCH", "/rest/config/folders/" + urllib.request.quote(folder_id), {"type": kind})

    def scan(self, folder_id: str) -> None:
        self.rest("POST", "/rest/db/scan?folder=" + urllib.request.quote(folder_id), timeout=120)

    def revert(self, folder_id: str) -> None:
        """Receive-only folders: put back what was changed here, from the server's copy."""
        self.rest("POST", "/rest/db/revert?folder=" + urllib.request.quote(folder_id))

    def file_info(self, folder_id: str, path: str) -> dict:
        """Syncthing's own record of one file: {"local": {...}, "global": {...}}; {} when it has none."""
        q = urllib.parse.urlencode({"folder": folder_id, "file": path})
        try:
            return self.rest("GET", "/rest/db/file?" + q) or {}
        except SyncthingError:
            return {}

    def ignores(self, folder_id: str) -> list[str]:
        return (self.rest("GET", "/rest/db/ignores?folder=" + urllib.request.quote(folder_id)) or {}).get("ignore") or []

    def set_ignores(self, folder_id: str, lines: list[str]) -> None:
        self.rest("POST", "/rest/db/ignores?folder=" + urllib.request.quote(folder_id), {"ignore": lines})

    def remove_folder(self, folder_id: str) -> None:
        """Stops syncing a folder. The files stay where they are."""
        self.rest("DELETE", "/rest/config/folders/" + urllib.request.quote(folder_id))

    def pause(self, folder_id: str, paused: bool) -> None:
        self.rest("PATCH", "/rest/config/folders/" + urllib.request.quote(folder_id), {"paused": paused})

    def pending_folders(self) -> dict[str, Any]:
        return self.rest("GET", "/rest/cluster/pending/folders") or {}

    def folder_status(self, folder_id: str) -> dict[str, Any]:
        return self.rest("GET", "/rest/db/status?folder=" + urllib.request.quote(folder_id)) or {}

    def last_seen(self, device_id: str) -> str:
        """When Syncthing last had the device, as it says it (ISO time); empty when never."""
        seen = str(((self.rest("GET", "/rest/stats/device") or {}).get(device_id) or {}).get("lastSeen") or "")
        return "" if seen.startswith("1970") else seen

    def connected(self, device_id: str) -> bool:
        conns = (self.rest("GET", "/rest/system/connections") or {}).get("connections", {})
        return bool(conns.get(device_id, {}).get("connected"))


def _set(parent: ET.Element, tag: str, text: str) -> None:
    el = parent.find(tag)
    if el is None:
        el = ET.SubElement(parent, tag)
    el.text = text
