"""Music, Books and Films by rsync at home (István, 2026-12-27): the fuse, the hard stop, the progress, no prompts."""

import subprocess

import pytest

from curo_desktop.files import mirror

RS = {"host": "192.168.1.113", "port": 2222, "user": "curo-mirror", "host_key_fingerprint": "SHA256:x", "modules": ["music", "books", "films"]}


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
    assert streamed[0][-2] == "curo-mirror@192.168.1.113:music/" and streamed[0][-1] == str(music) + "/"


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
