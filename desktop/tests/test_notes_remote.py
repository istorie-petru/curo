"""Notes from Curo's volumes, kept here and synced both ways (curodemic/remote.py), against a server held in memory."""

import os
import time

import pytest

from curo_desktop.api.transport import ApiError


class Server:
    """The files API as Notes uses it: paths in one tree, a version per file that changes with each write."""

    def __init__(self):
        self.files = {"Vol/Ideas.md": b"# Ideas\n", "Vol/Thesis/Ch1.md": b"one", "Work/Plan.md": b"plan", "Work/photo.jpg": b"x"}
        self.ver = {p: "v1" for p in self.files}
        self.folders = {"Vol", "Vol/Thesis", "Work"}
        self.n = 1
        self.calls = []

    def bump(self, p, data):
        self.n += 1
        self.files[p], self.ver[p] = data, f"v{self.n}"

    def request(self, method, path, query=None, body=None, headers=None, raw=None):
        self.calls.append((method, path, (query or {}).get("path")))
        q = query or {}
        if path == "/api/v1/files/notes":
            return {"volumes": [{"id": "vol", "name": "α", "path": "Vol"}, {"id": "work", "name": "Work", "path": "Work"}],
                    "items": [{"path": p, "volume": "vol" if p.startswith("Vol/") else "work", "modified": self.ver[p], "size": len(d)}
                              for p, d in self.files.items() if p.endswith(".md")]}
        if path == "/api/v1/files/content" and method == "GET":
            return self.files[q["path"]]
        if path == "/api/v1/files/content" and method == "PUT":
            p = q["path"]
            if (headers or {}).get("If-Match", "").strip('"') != self.ver.get(p):
                raise ApiError(409, "changed", "changed")
            self.bump(p, body["text"].encode())
            return {"path": p, "modified": self.ver[p]}
        if path == "/api/v1/files/upload":
            text = raw.decode()
            folder = text.split('name="path"\r\n\r\n', 1)[1].split("\r\n", 1)[0]
            name = text.split('filename="', 1)[1].split('"', 1)[0]
            data = raw.split(b"Content-Type: text/markdown\r\n\r\n", 1)[1].rsplit(b"\r\n--", 1)[0]
            if folder not in self.folders:
                raise ApiError(404, "not_found", "No such folder")
            p = f"{folder}/{name}"
            if p in self.files:
                p = f"{folder}/{name[:-3]} (2).md"
            self.bump(p, data)
            return {"path": p, "modified": self.ver[p], "name": p.rsplit("/", 1)[1]}
        if path == "/api/v1/files/folder":
            self.folders.add(f"{body['path']}/{body['name']}".strip("/"))
            return {}
        if path == "/api/v1/files" and method == "DELETE":
            p = q["path"]
            if (headers or {}).get("If-Match", "").strip('"') != self.ver.get(p):
                raise ApiError(409, "changed", "changed")
            del self.files[p]
            return {"trash_id": "t"}
        raise AssertionError((method, path))


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop.curodemic import remote

    s = Server()
    return remote, s, remote.Remote(s), tmp_path / "notes"


def touch_later(p, text):
    p.write_text(text)
    t = time.time() + 5
    os.utime(p, (t, t))


def test_the_first_round_brings_every_note_of_the_picked_volumes(env):
    remote, s, r, base = env
    did = remote.sync(r, ["vol", "work"], base)
    assert (base / "Ideas.md").read_text() == "# Ideas\n"  # the default volume at the top
    assert (base / "Thesis" / "Ch1.md").read_text() == "one"
    assert (base / "Work" / "Plan.md").read_text() == "plan"  # another volume: a folder of its name
    assert not (base / "Work" / "photo.jpg").exists() and did["fetched"] == 3
    assert remote.sync(r, ["vol", "work"], base)["fetched"] == 0  # nothing new: nothing fetched again
    touch_later(base / "Ideas.md", "edited before the switch")
    remote.sync(r, ["work"], base)  # Work alone: it lies at the top now, α's notes leave, their edits sent first
    assert s.files["Vol/Ideas.md"] == b"edited before the switch" and not (base / "Ideas.md").exists()
    assert (base / "Plan.md").read_text() == "plan"


def test_edits_go_both_ways_and_a_clash_keeps_both(env):
    remote, s, r, base = env
    remote.sync(r, ["vol"], base)
    touch_later(base / "Ideas.md", "# Ideas\nmine")
    assert remote.sync(r, ["vol"], base)["sent"] == 1 and s.files["Vol/Ideas.md"] == b"# Ideas\nmine"
    s.bump("Vol/Thesis/Ch1.md", b"from the web")
    assert remote.sync(r, ["vol"], base)["fetched"] == 1 and (base / "Thesis" / "Ch1.md").read_text() == "from the web"
    s.bump("Vol/Ideas.md", b"theirs")
    touch_later(base / "Ideas.md", "mine again")
    did = remote.sync(r, ["vol"], base)
    assert did["kept_both"] == 1 and (base / "Ideas.md").read_text() == "theirs"
    beside = [p for p in base.glob("Ideas (this PC, *).md")]
    assert beside and beside[0].read_text() == "mine again"
    remote.sync(r, ["vol"], base)  # the kept copy goes up as a note of its own
    assert any("this PC" in p for p in s.files)


def test_the_same_note_on_both_sides_is_never_kept_twice(env):
    remote, s, r, base = env
    remote.sync(r, ["vol"], base)
    from curo_desktop.curodemic.remote import _save_index
    _save_index({})  # the index forgotten (a reset, a new layout): every note is "new here" and "there" at once
    did = remote.sync(r, ["vol"], base)
    assert did["kept_both"] == 0 and not list(base.rglob("*this PC*")), "identical notes made clash copies (25 on 27 Dec)"
    touch_later(base / "Ideas.md", "mine")
    _save_index({})
    did = remote.sync(r, ["vol"], base)
    assert did["kept_both"] == 1 and (base / "Ideas.md").read_bytes() == s.files["Vol/Ideas.md"], "different words still keep both"


def test_new_notes_go_up_and_removals_follow(env):
    remote, s, r, base = env
    remote.sync(r, ["vol"], base)
    (base / "Quick Notes").mkdir()
    (base / "Quick Notes" / "Call.md").write_text("call back")
    assert remote.sync(r, ["vol"], base)["new"] == 1
    assert s.files["Vol/Quick Notes/Call.md"] == b"call back"  # its folder made on the server first
    (base / "Thesis" / "Ch1.md").unlink()
    assert remote.sync(r, ["vol"], base)["removed"] == 1 and "Vol/Thesis/Ch1.md" not in s.files
    del s.files["Vol/Ideas.md"]
    assert remote.sync(r, ["vol"], base)["removed"] == 1 and not (base / "Ideas.md").exists()


def test_a_note_removed_on_the_server_but_changed_here_goes_back(env):
    remote, s, r, base = env
    remote.sync(r, ["vol"], base)
    touch_later(base / "Ideas.md", "keep me")
    del s.files["Vol/Ideas.md"]
    remote.sync(r, ["vol"], base)
    assert s.files["Vol/Ideas.md"] == b"keep me"
