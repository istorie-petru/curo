"""Notes from Curo's volumes (István, 2026-12-27: "stream all markdown files from all volumes, or selected volumes, kept in a
cache locally to edit them locally too or create new ones").

Every .md file in the volumes picked in Preferences is kept in one folder on this computer (Curo's data, not a cache that may
be cleared: it can hold edits not sent yet). Notes works on that folder as on any other; this module brings it in line with
the server, both ways, a round at a time:

- the first volume picked (the default, where new notes go) lies at the folder's top; each other volume is a folder named
  after it;
- a note changed only on the server is fetched; changed only here, it is sent with the version it was read at (If-Match), so
  a change made elsewhere meanwhile is never written over;
- changed in both places: the server's keeps the name, this computer's is kept beside it as "<title> (this PC, <date>).md"
  and sent as a new note next round, unless both hold the same words (then there is nothing to keep twice);
- a new note here is uploaded into its volume (folders made as needed); one removed here is moved to the server's Bin if it
  wasn't changed there; one removed on the server leaves here unless it was changed here (then it goes back as new).

The server answers GET /api/v1/files/notes with the volumes and every note's path and version; the rest is the files API
(/files/content, /files/upload, /files/folder, DELETE /files). Nothing here runs on the GTK thread.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from .. import paths
from .store import SKIP_DIRS

NOTE_SUFFIXES = (".md", ".markdown")


def root() -> Path:
    d = paths.data_dir() / "notes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_file() -> Path:
    return paths.data_dir() / "notes-remote.json"


def load_index() -> dict[str, Any]:
    try:
        return json.loads(_index_file().read_text())
    except (OSError, ValueError):
        return {"notes": {}, "volumes": []}


def _save_index(index: dict[str, Any]) -> None:
    tmp = _index_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1))
    os.replace(tmp, _index_file())


def volumes() -> list[dict[str, Any]]:
    """The volumes the server offered at the last round (for Preferences), each {id, name, path}."""
    return load_index().get("volumes") or []


def _local_notes(base: Path) -> dict[str, Path]:
    out = {}
    for dirpath, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for n in files:
            if n.lower().endswith(NOTE_SUFFIXES) and not n.startswith("."):
                p = Path(dirpath) / n
                out[p.relative_to(base).as_posix()] = p
    return out


def _stat(p: Path) -> tuple[float, int]:
    s = p.stat()
    return s.st_mtime, s.st_size


def _write(p: Path, data: bytes) -> tuple[float, int]:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{uuid.uuid4().hex[:6]}.part")
    tmp.write_bytes(data)
    os.replace(tmp, p)
    return _stat(p)


class Layout:
    """Where a volume's note lies here, and back: the default volume at the top, the others in folders of their names."""

    def __init__(self, picked: list[dict[str, Any]]):
        self.default = picked[0] if picked else None
        self.others: dict[str, dict[str, Any]] = {}
        for v in picked[1:]:
            name = (v.get("name") or v["id"]).replace("/", "-")
            while name in self.others:
                name += "-2"
            self.others[name] = v

    def local(self, item: dict[str, Any]) -> str | None:
        vol = item.get("volume")
        for name, v in self.others.items():
            if v["id"] == vol:
                return f"{name}/{_inside(v, item['path'])}"
        if self.default and self.default["id"] == vol:
            inside = _inside(self.default, item["path"])
            if inside.split("/")[0] in self.others:  # a folder of the default volume named like another volume: not shown
                return None
            return inside
        return None

    def server(self, rel: str) -> tuple[dict[str, Any], str] | None:
        """(volume, files-tree path) for a note here."""
        first, _, rest = rel.partition("/")
        if rest and first in self.others:
            v = self.others[first]
            return v, f"{v['path'].rstrip('/')}/{rest}"
        if self.default is None:
            return None
        return self.default, f"{self.default['path'].rstrip('/')}/{rel}"


def _inside(volume: dict[str, Any], path: str) -> str:
    base = volume["path"].strip("/")
    return path.strip("/")[len(base):].lstrip("/") if base else path.strip("/")


class Remote:
    """The calls a round makes; `t` is the API transport (request(method, path, query, body, headers, raw))."""

    def __init__(self, t):
        self.t = t

    def listing(self) -> dict[str, Any]:
        return self.t.request("GET", "/api/v1/files/notes", {})

    def fetch(self, path: str) -> bytes:
        got = self.t.request("GET", "/api/v1/files/content", {"path": path})
        return got if isinstance(got, bytes) else json.dumps(got).encode()

    def save(self, path: str, text: str, version: str) -> dict[str, Any]:
        return self.t.request("PUT", "/api/v1/files/content", {"path": path}, body={"text": text},
                              headers={"If-Match": f'"{version}"'} if version else None)

    def upload(self, folder: str, name: str, data: bytes) -> dict[str, Any]:
        boundary = "curo" + uuid.uuid4().hex
        parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="path"\r\n\r\n{folder}\r\n'.encode(),
                 f'--{boundary}\r\nContent-Disposition: form-data; name="conflict"\r\n\r\nkeep_both\r\n'.encode(),
                 f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                 f"Content-Type: text/markdown\r\n\r\n".encode() + data + b"\r\n", f"--{boundary}--\r\n".encode()]
        return self.t.request("POST", "/api/v1/files/upload", {}, raw=b"".join(parts),
                              headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})

    def make_folder(self, parent: str, name: str) -> None:
        self.t.request("POST", "/api/v1/files/folder", {}, body={"path": parent, "name": name})

    def remove(self, path: str, version: str) -> None:
        self.t.request("DELETE", "/api/v1/files", {"path": path}, headers={"If-Match": f'"{version}"'} if version else None)


def _status(exc: Exception) -> int:
    return int(getattr(exc, "status", 0) or 0)


def sync(remote: Remote, picked_ids: list[str] | None = None, base: Path | None = None) -> dict[str, Any]:
    """One round both ways. `picked_ids` are the volumes Notes shows, the first the default (empty: all the server has).
    Answers what it did: {"fetched", "sent", "new", "removed", "kept_both", "changed"} (changed: the folder here changed)."""
    from ..api.transport import ApiError

    base = base or root()
    got = remote.listing()
    offered = [v for v in got.get("volumes") or [] if v.get("id")]
    by_id = {v["id"]: v for v in offered}
    picked = [by_id[i] for i in (picked_ids or []) if i in by_id] or offered
    layout = Layout(picked)
    index = load_index()
    known: dict[str, Any] = index.get("notes") or {}
    remote_notes: dict[str, dict[str, Any]] = {}
    for item in got.get("items") or []:
        rel = layout.local(item)
        if rel and rel.lower().endswith(NOTE_SUFFIXES):
            remote_notes[rel] = item
    picked_now = {v["id"] for v in picked}
    for rel, k in list(known.items()):  # a volume no longer shown (or the layout moved): its notes leave, edits sent first
        if k.get("volume") in picked_now and remote_notes.get(rel, {}).get("volume", k.get("volume")) == k.get("volume"):
            continue
        p = base / rel
        try:
            if p.is_file() and _stat(p) != (k["mtime"], k["size"]):
                remote.save(k["server"], p.read_text(encoding="utf-8"), k.get("version") or "")
            p.unlink(missing_ok=True)
        except ApiError as exc:
            if _status(exc) != 409:
                raise
            continue  # changed in both places: left here, in the index, for a later round to keep both
        except (OSError, UnicodeDecodeError):
            continue
        known.pop(rel, None)
    here = _local_notes(base)
    did = {"fetched": 0, "sent": 0, "new": 0, "removed": 0, "kept_both": 0, "changed": False}

    def fetch(rel: str, item: dict[str, Any], data: bytes | None = None) -> None:
        mtime, size = _write(base / rel, remote.fetch(item["path"]) if data is None else data)
        known[rel] = {"server": item["path"], "version": item.get("modified") or "", "mtime": mtime, "size": size,
                      "volume": item.get("volume") or ""}
        did["fetched"] += 1
        did["changed"] = True

    def keep_both(rel: str, item: dict[str, Any]) -> None:
        mine = (base / rel).read_bytes()
        theirs = remote.fetch(item["path"])
        if theirs.strip() == mine.strip():  # the same words on both sides (a first round, a forgotten index): one note, no copy
            mtime, size = _stat(base / rel)
            known[rel] = {"server": item["path"], "version": item.get("modified") or "", "mtime": mtime, "size": size,
                          "volume": item.get("volume") or ""}
            return
        p = base / rel
        stem = p.stem
        beside = p.with_name(f"{stem} (this PC, {date.today().isoformat()}){p.suffix}")
        n = 2
        while beside.exists():
            beside = p.with_name(f"{stem} (this PC, {date.today().isoformat()}, {n}){p.suffix}")
            n += 1
        _write(beside, mine)
        fetch(rel, item, theirs)
        did["kept_both"] += 1

    def upload_new(rel: str, p: Path) -> None:
        where = layout.server(rel)
        if where is None:
            return
        vol, path = where
        folder, _, name = path.rpartition("/")
        data = p.read_bytes()
        try:
            item = remote.upload(folder, name, data)
        except ApiError as exc:
            if _status(exc) not in (404, 422):
                raise
            _make_folders(remote, folder)
            item = remote.upload(folder, name, data)
        mtime, size = _stat(p)
        if item.get("path") and item["path"] != path:  # the name was taken there: the note takes the server's name here too
            new_rel = rel.rpartition("/")[0] + ("/" if "/" in rel else "") + item["path"].rpartition("/")[2]
            p.rename(base / new_rel)
            rel = new_rel
            did["changed"] = True
        known[rel] = {"server": item.get("path") or path, "version": item.get("modified") or "", "mtime": mtime, "size": size,
                      "volume": vol["id"]}
        did["new"] += 1

    for rel in sorted(set(known) | set(remote_notes) | set(here)):
        k, item, p = known.get(rel), remote_notes.get(rel), here.get(rel)
        try:
            if p is not None and k is not None:
                changed_here = _stat(p) != (k["mtime"], k["size"])
                if item is None:  # gone on the server
                    if changed_here:
                        known.pop(rel, None)
                        upload_new(rel, p)
                    else:
                        p.unlink(missing_ok=True)
                        known.pop(rel, None)
                        did["removed"] += 1
                        did["changed"] = True
                    continue
                changed_there = (item.get("modified") or "") != k.get("version")
                if changed_here and changed_there:
                    keep_both(rel, item)
                elif changed_there:
                    fetch(rel, item)
                elif changed_here:
                    try:
                        saved = remote.save(item["path"], p.read_text(encoding="utf-8"), k.get("version") or "")
                    except ApiError as exc:
                        if _status(exc) != 409:
                            raise
                        keep_both(rel, item)
                        continue
                    mtime, size = _stat(p)
                    known[rel] = {"server": item["path"], "version": (saved or {}).get("modified") or "", "mtime": mtime, "size": size,
                                  "volume": item.get("volume") or ""}
                    did["sent"] += 1
            elif p is not None:  # new here
                if item is not None:  # and there under the same name: both kept, the server's keeps it
                    keep_both(rel, item)
                else:
                    upload_new(rel, p)
            elif item is not None:
                if k is not None and (item.get("modified") or "") == k.get("version"):  # removed here, unchanged there
                    try:
                        remote.remove(item["path"], k.get("version") or "")
                    except ApiError as exc:
                        if _status(exc) != 409:
                            raise
                        fetch(rel, item)  # changed there meanwhile: it comes back
                        continue
                    known.pop(rel, None)
                    did["removed"] += 1
                else:
                    fetch(rel, item)
            else:
                known.pop(rel, None)
        except (OSError, UnicodeDecodeError):
            continue  # this note next round; the others go on
    index["notes"] = known
    index["volumes"] = offered
    index["at"] = time.time()
    _save_index(index)
    return did


def _make_folders(remote: Remote, folder: str) -> None:
    from ..api.transport import ApiError

    parts = folder.strip("/").split("/")
    for i in range(1, len(parts) + 1):
        parent, name = "/".join(parts[: i - 1]), parts[i - 1]
        try:
            remote.make_folder(parent, name)
        except ApiError as exc:
            if _status(exc) not in (409, 422, 400):
                raise
