"""Music, Books and Films by rsync at home (István, 2026-12-27): the fuse, the hard stop, the progress, no prompts."""

import subprocess

import pytest

from curo_desktop.files import mirror

RS = {"host": "192.168.1.50", "port": 2222, "user": "curo-mirror", "host_key_fingerprint": "SHA256:x", "modules": ["music", "books", "films"]}


def answer(stdout="", code=0, stderr=b""):
    return lambda cmd, data=None, timeout=30: subprocess.CompletedProcess(cmd, code, stdout.encode(), stderr)


def stats(files, size, moving):
    return f"Number of files: {files + 5} (reg: {files}, dir: 5)\nTotal file size: {size:,} bytes\nTotal transferred file size: {moving:,} bytes\n"


@pytest.fixture
def music(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CURO_NO_TPM", "1")
    root = tmp_path / "Music"
    root.mkdir()
    for i in range(100):
        (root / f"{i:03}.flac").write_bytes(b"x" * 100)
    mirror._keep(b"private")  # a plain 0600 file here, so no systemd-creds
    return root


def test_a_run_copies_with_bytes_done_and_never_asks_anything(music):
    seen, streamed = [], []
    out = mirror.pull(RS, "music", music, progress=lambda d, t, w: seen.append((d, t)),
                      run=answer(">f+++++++++ new.flac\n" + stats(101, 10100, 4000)),
                      stream=lambda cmd, total, progress: (streamed.append(cmd), progress(4000, total, "")))
    assert out == {"kind": "music", "copied": 1, "removed": 0, "bytes": 4000} and seen == [(4000, 4000)]
    ssh = streamed[0][streamed[0].index("-e") + 1]
    assert "BatchMode=yes" in ssh and "StrictHostKeyChecking=yes" in ssh and "HostKeyAlias=curo" in ssh
    assert streamed[0][-2] == "curo-mirror@192.168.1.50:music/" and streamed[0][-1] == str(music) + "/"


def test_the_fuse_holds_a_run_that_would_remove_too_much(music):
    few = "".join(f"*deleting {i:03}.flac\n" for i in range(5))
    assert mirror.pull(RS, "music", music, run=answer(few + stats(95, 9500, 0)), stream=lambda *a: None)["removed"] == 5
    many = "".join(f"*deleting {i:03}.flac\n" for i in range(25))
    with pytest.raises(mirror.Held) as held:
        mirror.pull(RS, "music", music, run=answer(many + stats(75, 7500, 0)), stream=lambda *a: None)
    assert "25 of" in str(held.value) and len(held.value.gone) == 25
    assert mirror.pull(RS, "music", music, run=answer(many + stats(75, 7500, 0)), stream=lambda *a: None, allow_removals=True)["removed"] == 25


def test_an_empty_or_missing_server_folder_is_a_hard_stop(music):
    with pytest.raises(mirror.Held):
        mirror.pull(RS, "music", music, run=answer(code=77, stderr=b"curo: module unavailable\n"))
    with pytest.raises(mirror.Held) as held:
        mirror.pull(RS, "music", music, run=answer(stats(0, 0, 0)), stream=lambda *a: None)
    assert "empty" in str(held.value)
    assert len(list(music.iterdir())) == 100  # nothing removed here


def test_two_way_volumes_never_take_audio_or_video(tmp_path):
    from curo_desktop.files.syncthing import MEDIA_LINES, MARKER_LINE, Syncthing

    st = Syncthing.__new__(Syncthing)
    kept = {"ignore": ["/own"]}
    st.rest = lambda method, path, body=None, timeout=15: (kept.update(body) if method == "POST" and "ignores" in path else
                                                            (kept if "ignores" in path else None))
    st.put_folder("vol-1", "Writing", tmp_path / "w", ["S"], no_media=True)
    assert kept["ignore"][0] == MARKER_LINE and "/own" in kept["ignore"] and "(?i)*.mp3" in kept["ignore"] and "(?i)*.mp4" in kept["ignore"]
    st.put_folder("vol-1", "Writing", tmp_path / "w", ["S"], no_media=True)
    assert kept["ignore"].count("(?i)*.mp3") == 1 and len(kept["ignore"]) == 2 + len(MEDIA_LINES)


def test_the_round_registers_once_and_pulls_only_at_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CURO_NO_TPM", "1")
    from curo_desktop import config
    from curo_desktop.files import folders, mirrors_run, pipe

    folders._save_state({"computer_id": "c1", "folders": {"music": "curodav-music"}, "paths": {"music": str(tmp_path / "M")}})
    asked = []

    class Server:
        def call(self, method, path, body=None):
            asked.append((method, path, body["public_key"].split()[0]))
            return {"rsync": {**RS, "modules": {"music": "music"}}}

    monkeypatch.setattr(folders, "sealed_or_none", lambda cfg: Server())
    monkeypatch.setattr(mirror, "new_key", lambda: (mirror._keep(b"k"), "ssh-ed25519 AAAA curo-mirror")[1])
    cfg = config.load()
    cfg.folders = {"music": "keep"}
    assert mirrors_run.register(cfg) and mirrors_run.register(cfg) and len(asked) == 1
    assert asked[0][:2] == ("POST", "/rsync/key")
    st = type("St", (), {"running": lambda self: True, "remove_folder": lambda self, f: asked.append(("removed", f)), "start": lambda self: None})()
    folders.apply(None, st, cfg)
    assert ("removed", "curodav-music") in asked and "music" not in folders.state()["folders"]  # Syncthing lets go, files stay
    monkeypatch.setattr(pipe, "at_home", lambda host, port, timeout=2.0: False)
    assert mirrors_run.run(cfg) == [] and folders.state()["mirrors"]["music"]["state"] == "Streams while away"
    pulled = []
    monkeypatch.setattr(pipe, "at_home", lambda host, port, timeout=2.0: True)
    mirror.known_hosts().write_text("curo ssh-ed25519 AAAA\n")
    monkeypatch.setattr(mirror, "pull", lambda rs, kind, local, progress, allow_removals=False: (pulled.append(kind), progress(5, 10, ""),
                                                                                               {"copied": 3, "removed": 0})[2])
    assert mirrors_run.run(cfg) and pulled == ["music"] and folders.state()["mirrors"]["music"]["state"] == "Up to date"
    row = folders.status(type("St", (), {"running": lambda self: False})())[0]
    assert row["kind"] == "music" and row["by"] == "rsync" and row["state"] == "Up to date"


def test_a_refused_key_makes_a_new_one_once_and_tries_again(tmp_path, monkeypatch):
    """A pre-release config: the server no longer takes the kept key, so rsync says "code 255" (István, 2026-12-29)."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CURO_NO_TPM", "1")
    from curo_desktop import config
    from curo_desktop.files import folders, mirrors_run, pipe

    with pytest.raises(mirror.NoEntry):
        mirror._refused(subprocess.CompletedProcess([], 255, b"", b"rsync: unexplained error (code 255) at io.c(232)"))
    folders._save_state({"computer_id": "c1", "rsync": RS, "paths": {"music": str(tmp_path / "M")}})
    mirror._keep(b"old")
    mirror.known_hosts().write_text("curo ssh-ed25519 OLD\n")
    asked, tries = [], []

    class Server:
        def call(self, method, path, body=None):
            asked.append(path)
            return {"rsync": {**RS, "host_key_fingerprint": "SHA256:new"}}

    monkeypatch.setattr(folders, "sealed_or_none", lambda cfg: Server())
    monkeypatch.setattr(mirror, "new_key", lambda: (mirror._keep(b"new"), "ssh-ed25519 BBBB curo-mirror")[1])
    monkeypatch.setattr(mirror, "pin_host", lambda host, port, fp: tries.append(("pinned", fp)))
    monkeypatch.setattr(pipe, "at_home", lambda host, port, timeout=2.0: True)

    def pull(rs, kind, local, progress, allow_removals=False):
        tries.append(rs["host_key_fingerprint"])
        if len(asked) == 0:
            raise mirror.NoEntry("refused")
        return {"copied": 0, "removed": 0}

    monkeypatch.setattr(mirror, "pull", pull)
    cfg = config.load()
    cfg.folders = {"music": "keep"}
    mirrors_run.run(cfg)
    assert asked == ["/rsync/key"] and tries == ["SHA256:x", ("pinned", "SHA256:new"), "SHA256:new"]
    assert folders.state()["mirrors"]["music"]["state"] == "Up to date" and mirror._key_plain().read_bytes() == b"new"
    # a server that keeps refusing: one new key an hour, not one a round
    monkeypatch.setattr(mirror, "pull", lambda *a, **k: (_ for _ in ()).throw(mirror.NoEntry("refused")))
    mirrors_run.run(cfg)
    assert len(asked) == 1 and folders.state()["mirrors"]["music"]["state"].startswith("Problem: refused")


def test_a_volume_by_rsync_can_be_paused_moved_and_stopped(tmp_path, monkeypatch):
    """Music by rsync has no Syncthing folder: Paused, the folder's place and Stop Syncing must still work on it."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CURO_NO_TPM", "1")
    from curo_desktop import config
    from curo_desktop.files import folders, mirrors_run, pipe

    old = tmp_path / "M"
    old.mkdir()
    (old / "a.flac").write_bytes(b"x")
    folders._save_state({"computer_id": "c1", "rsync": RS, "paths": {"music": str(old)},
                         "mirrors": {"music": {"state": "Problem: rsync: unexplained error (code 255)"}}})
    assert folders.by_rsync("music") and not folders.by_rsync("notes")

    class St:  # any call to Syncthing would be a fault: there is no folder for it there
        def __getattr__(self, name):
            raise AssertionError("Syncthing was asked: " + name)

    folders.pause_folder(St(), "music", True)
    monkeypatch.setattr(pipe, "at_home", lambda host, port, timeout=2.0: True)
    mirror.known_hosts().write_text("curo ssh-ed25519 AAAA\n")
    monkeypatch.setattr(mirror, "pull", lambda *a, **k: pytest.fail("a paused volume was pulled"))
    cfg = config.load()
    cfg.folders = {"music": "keep"}
    mirrors_run.run(cfg)
    assert folders.state()["mirrors"]["music"]["state"] == "Paused"
    folders.pause_folder(St(), "music", False)

    new = tmp_path / "SSD" / "Music"
    folders.move_folder(St(), "music", new)
    assert folders.local_path("music") == new and (new / "a.flac").exists()

    class Running:
        def running(self):
            return True

    cfg.folders = {"music": "off"}
    said = folders.apply(None, Running(), cfg)
    assert any("no longer syncs" in line for line in said)
    s = folders.state()
    assert "music" not in (s.get("mirrors") or {}) and "music" not in (s.get("paths") or {}) and (new / "a.flac").exists()


def test_an_old_rsync_row_without_its_answer_can_still_be_paused_and_stopped(tmp_path, monkeypatch):
    """A pre-release folders.json: Music's rsync row with a problem, but no rsync answer kept (István, 2026-12-29)."""
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop import config
    from curo_desktop.files import folders

    folders._save_state({"computer_id": "c1", "mirrors": {"music": {"state": "Problem: rsync: unexplained error (code 255)"}}})
    assert folders.by_rsync("music")
    folders.pause_folder(None, "music", True)
    cfg = config.load()
    cfg.folders = {"music": "off"}
    said = folders.apply(None, type("St", (), {"running": lambda self: True})(), cfg)
    assert any("no longer syncs" in line for line in said) and "music" not in folders.state()["mirrors"]


def test_syncthing_leftovers_on_the_server_are_never_asked_for_nor_removed_here(music):
    """The server's Syncthing keeps .stignore readable only by itself: asking for it ended every Books run in code 23."""
    cmd = mirror._base(RS, "calibre", music, music / "k")
    for x in (".stignore", ".stfolder", ".stversions", ".curo-partial"):
        assert f"--exclude={x}" in cmd
    assert "--delete-excluded" not in cmd  # an excluded file here is left alone by --delete


def test_a_failed_file_is_said_plainly_with_its_name_and_side():
    server = (b'rsync: [sender] send_files failed to open "/srv/books/.stignore": Permission denied (13)\n'
              b"rsync error: some files/attrs were not transferred (see previous errors) (code 23) at main.c(2200)\n")
    with pytest.raises(mirror.MirrorError) as got:
        mirror._refused(subprocess.CompletedProcess([], 23, b"", server))
    said = str(got.value)
    assert "1 file on the server can't be read" in said and ".stignore" in said and "code 23" not in said
    here = b'rsync: [receiver] mkstemp "/b/A/.Book.epub.a1B2c3" failed: Permission denied (13)\n'
    assert "can't be written (Book.epub)" in mirror.plain(23, here.decode())
    assert "disk is full" in mirror.plain(11, 'rsync: [receiver] write failed on "/b/x": No space left on device (28)')
    bare = "rsync error: some files/attrs were not transferred (see previous errors) (code 23) at main.c(2200)"
    assert mirror.plain(23, bare) == "Some files could not be copied; the rest came. The next round tries again"


def test_the_same_fault_every_round_is_said_once(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CURO_NO_TPM", "1")
    from curo_desktop import config
    from curo_desktop.files import folders, mirrors_run, pipe

    folders._save_state({"computer_id": "c1", "rsync": RS, "paths": {"calibre": str(tmp_path / "B")}})
    monkeypatch.setattr(pipe, "at_home", lambda host, port, timeout=2.0: True)
    mirror.known_hosts().parent.mkdir(parents=True, exist_ok=True)
    mirror.known_hosts().write_text("curo ssh-ed25519 AAAA\n")
    fault = ["1 file on the server can't be read"]

    def pull(*_a, **_k):
        raise mirror.MirrorError(fault[0])

    monkeypatch.setattr(mirror, "pull", pull)
    cfg = config.load()
    cfg.folders = {"calibre": "keep"}
    assert mirrors_run.run(cfg) == ["Books: 1 file on the server can't be read"]
    assert mirrors_run.run(cfg) == [] and folders.state()["mirrors"]["calibre"]["state"].startswith("Problem: 1 file")
    fault[0] = "The connection to the server dropped"
    assert mirrors_run.run(cfg) == ["Books: The connection to the server dropped"]
