"""The one-way mirrors (D33, István 2026-12-27): Music, Books and Films by rsync over SSH, at home. The app keeps the computers'
keys and the mirrors' folders; root-owned mirror-keys and mirror-serve (deploy/mirror/) turn them into a door that only reads."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from src import mirror, sync_computers
from tests.test_api_access import _conn, app_client  # noqa: F401
from tests.test_sync_pairing import _key, _signed, fake, home  # noqa: F401
from tests.test_sync_pairing import DESKTOP

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "mirror"


def _ssh_key(kind="ed25519"):
    private = Ed25519PrivateKey.generate() if kind == "ed25519" else generate_private_key(public_exponent=65537, key_size=2048)
    return private.public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode() + " laptop"


def _db(client) -> Path:
    return Path(client.app.state.settings.db_path)


def _pair(client, public, rsync_key=""):
    with _conn(client) as conn:
        code = sync_computers.new_code(conn)
    body = {"code": code, "password": "s3cret-pass", "name": "Laptop", "public_key": public, "syncthing_id": DESKTOP, "folders": ["music"]}
    if rsync_key:
        body["rsync_key"] = rsync_key
    return client.post("/api/v1/sync/pair", json=body)


def _script(tmp_path, name, **places) -> Path:
    text = (DEPLOY / name).read_text(encoding="utf-8")
    for key, value in places.items():
        text = text.replace(f"@{key}@", str(value))
    out = tmp_path / name
    out.write_text(text, encoding="utf-8")
    return out


def test_pairing_with_a_key_answers_where_to_read_and_the_door_writes_the_line_itself(app_client, fake, home, tmp_path):
    private, public = _key()
    key = _ssh_key()
    (_db(app_client).parent / "mirror").mkdir(exist_ok=True)
    (_db(app_client).parent / "mirror" / "host_key.pub").write_text(_ssh_key().replace(" laptop", " curo-mirror@host") + "\n")
    paired = _pair(app_client, public, key)
    assert paired.status_code == 200, paired.text
    rsync = paired.json()["rsync"]
    assert (rsync["port"], rsync["user"], rsync["modules"]) == (2222, "curo-mirror", ["music", "books", "films"])
    assert rsync["host_key_fingerprint"].startswith("SHA256:") and len(rsync["host_key_fingerprint"]) == 50
    computer = paired.json()["computer_id"]
    stored = mirror.keys(_db(app_client))
    assert stored == {computer: " ".join(key.split()[:2])}
    keys_script = _script(tmp_path, "mirror-keys", DATA_DIR=_db(app_client).parent, LIB_DIR="/usr/local/lib/curo")
    out = subprocess.run([sys.executable, "-I", str(keys_script), "curo-mirror"], capture_output=True, text=True).stdout.strip()
    assert out == (f'from="10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,100.64.0.0/10,fc00::/7",restrict,'
                   f'command="/usr/local/lib/curo/mirror-serve {computer}" {stored[computer]} curo:{computer}')
    assert subprocess.run([sys.executable, "-I", str(keys_script), "root"], capture_output=True, text=True).stdout == ""
    modules = json.loads((_db(app_client).parent / "mirror" / "modules.json").read_text())["modules"]
    assert modules["music"].endswith("plugins/curosound/files") and set(modules) == {"music", "books", "films"}
    assert not _pair(app_client, public, _ssh_key("rsa")).status_code == 200  # a key that is not ed25519 refuses the pairing


def test_a_computer_replaces_its_key_and_a_removed_one_cannot(app_client, fake, home):
    private, public = _key()
    computer = _pair(app_client, public).json()["computer_id"]
    first, second = _ssh_key(), _ssh_key()
    r, *_ = _signed(app_client, private, computer, "POST", "/api/v1/sync/rsync/key", {"public_key": first})
    assert r.status_code == 200 and r.json()["rsync"]["port"] == 2222
    r, *_ = _signed(app_client, private, computer, "POST", "/api/v1/sync/rsync/key", {"public_key": second})
    assert r.status_code == 200 and mirror.keys(_db(app_client)) == {computer: " ".join(second.split()[:2])}
    for bad in (_ssh_key("rsa"), "ssh-ed25519 AAAA", "ssh-ed25519 " + "A" * 68, ""):
        r, *_ = _signed(app_client, private, computer, "POST", "/api/v1/sync/rsync/key", {"public_key": bad})
        assert r.status_code == 422, bad
    assert mirror.keys(_db(app_client)) == {computer: " ".join(second.split()[:2])}
    assert app_client.post("/api/v1/sync/rsync/key", json={"public_key": first}).status_code == 401  # unsigned: like every API address
    with _conn(app_client) as conn:
        sync_computers.remove(conn, computer)
    assert mirror.keys(_db(app_client)) == {}
    # a removed computer is not even given a challenge to sign
    assert app_client.get("/api/v1/sync/challenge", headers={"X-Curodav-Computer": computer}).status_code in (401, 404)
    assert mirror.keys(_db(app_client)) == {}


def test_the_mirrors_say_how_much_they_hold(app_client, fake, home):
    private, public = _key()
    computer = _pair(app_client, public).json()["computer_id"]
    music = _db(app_client).parent / "plugins" / "curosound" / "files" / "Artist"
    music.mkdir(parents=True)
    (music / "01 - Song.flac").write_bytes(b"x" * 1000)
    (music / "02 - Song.flac").write_bytes(b"y" * 500)
    (music.parent / ".stfolder").mkdir()
    mirror._sizes.clear()
    r, *_ = _signed(app_client, private, computer, "GET", "/api/v1/sync/rsync")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reachable_port"] == 2222 and body["modules"]["music"]["files"] == 2 and body["modules"]["music"]["bytes"] == 1500
    assert body["modules"]["music"]["updated_at"].endswith("Z") and body["modules"]["films"]["files"] == 0


def _serve(tmp_path, command, modules, roots, key_command="mirror-serve pc-0123456789ab", shell=False):
    data = tmp_path / "data"
    (data / "mirror").mkdir(parents=True, exist_ok=True)
    (data / "mirror" / "modules.json").write_text(json.dumps({"modules": modules}))
    fake = tmp_path / "rrsync"
    fake.write_text(f"#!{sys.executable}\nimport os, sys\nprint(sys.argv[1:], os.environ['SSH_ORIGINAL_COMMAND'])\n")
    fake.chmod(0o755)
    script = _script(tmp_path, "mirror-serve", DATA_DIR=data, ROOTS=":".join(map(str, roots)), RRSYNC=fake)
    args = ["-c", f"/usr/local/lib/curo/{key_command}"] if shell else key_command.split()[1:]
    return subprocess.run([sys.executable, "-I", str(script), *args], capture_output=True, text=True,
                          env={**os.environ, "SSH_ORIGINAL_COMMAND": command})


def test_mirror_serve_only_reads_a_named_mirror_inside_curos_folders(tmp_path):
    data = tmp_path / "data"
    music = data / "plugins" / "curosound" / "files"
    (music / "Artist").mkdir(parents=True)
    (music / "Artist" / "song.flac").write_bytes(b"x")
    empty = data / "plugins" / "curofinn" / "files"
    empty.mkdir(parents=True)
    outside = tmp_path / "etc"
    outside.mkdir()
    (outside / "secret").write_text("x")
    modules = {"music": str(music), "films": str(empty), "books": str(outside)}
    read = "rsync --server --sender -vlogDtpre.iLsfxCIvu . music/"
    ok = _serve(tmp_path, read, modules, [data], shell=True)  # through the login shell, as sshd runs it
    assert ok.returncode == 0, ok.stderr
    assert ok.stdout.strip() == f"['-ro', '{music}'] rsync --server --sender -vlogDtpre.iLsfxCIvu . ."
    deeper = _serve(tmp_path, "rsync --server --sender -logDtpre.iLsfxCIvu . music/Artist/", modules, [data])
    assert deeper.stdout.strip().endswith(". Artist")
    for command, said in (("rsync --server -logDtpre.iLsfxCIvu . music/", "only reading"),  # a write
                          ("rsync --server --sender -logDtpre.iLsfxCIvu . photos/", "no such mirror"),
                          ("rsync --server --sender -logDtpre.iLsfxCIvu . music/../../etc", "no such mirror"),
                          ("rsync --server --sender -logDtpre.iLsfxCIvu . music/ films/", "one mirror"),
                          ("sh -c id", "only reading"), ("", "only reading")):
        refused = _serve(tmp_path, command, modules, [data])
        assert refused.returncode == 1 and said in refused.stderr and refused.stdout == "", command
    for name in ("films", "books"):  # an empty folder, and one outside Curo's folders
        gone = _serve(tmp_path, f"rsync --server --sender -logDtpre.iLsfxCIvu . {name}/", modules, [data])
        assert gone.returncode == 77 and gone.stderr.strip() == "curo: module unavailable" and gone.stdout == ""
    nobody = _serve(tmp_path, read, modules, [data], key_command="mirror-serve")
    assert nobody.returncode == 1 and "no computer" in nobody.stderr


def test_mirror_keys_writes_only_well_formed_ed25519_lines(tmp_path):
    data = tmp_path / "data"
    (data / "mirror").mkdir(parents=True)
    good = " ".join(_ssh_key().split()[:2])
    (data / "mirror" / "keys.json").write_text(json.dumps({
        "pc-0123456789ab": good,
        "pc-bad id": good,  # not a computer id
        "pc-aaaaaaaaaaaa": " ".join(_ssh_key("rsa").split()[:2]),
        "pc-bbbbbbbbbbbb": good + '\ncommand="sh"',
        "pc-cccccccccccc": 'ssh-ed25519 AAAA",command="sh',
    }))
    script = _script(tmp_path, "mirror-keys", DATA_DIR=data, LIB_DIR="/usr/local/lib/curo")
    out = subprocess.run([sys.executable, "-I", str(script), "curo-mirror"], capture_output=True, text=True).stdout.strip().splitlines()
    assert len(out) == 2 and all(line.startswith('from="') and ",restrict," in line for line in out)
    assert [line.rsplit(" ", 1)[1] for line in out] == ["curo:pc-0123456789ab", "curo:pc-bbbbbbbbbbbb"]
    assert all('command="sh' not in line for line in out)


def test_a_computer_with_a_key_leaves_the_one_way_syncthing_folders_and_others_keep_them(app_client, fake, home):
    from src import syncthing_service as st

    private, public = _key()
    computer = _pair(app_client, public).json()["computer_id"]
    music = str(st.target(_db(app_client), "music"))
    fake.folders = [{"id": "music", "path": music, "devices": [{"deviceID": DESKTOP}, {"deviceID": "OTHER"}]},
                    {"id": "vol", "path": str(_db(app_client).parent / "libraries" / "Volumes" / "vol"), "devices": [{"deviceID": DESKTOP}]}]
    seen = []
    real = st._call

    def call(conn, method, path, body=None):
        if method == "GET" and path == "/rest/config/folders":
            return fake.folders
        if method == "PATCH":
            seen.append((path, body))
            return None
        return real(conn, method, path, body)

    st._call = call
    try:
        r, *_ = _signed(app_client, private, computer, "POST", "/api/v1/sync/rsync/key", {"public_key": _ssh_key()})
    finally:
        st._call = real
    assert r.status_code == 200
    assert seen == [("/rest/config/folders/music", {"devices": [{"deviceID": "OTHER"}]})]  # the volume stays shared


def test_rrsync_lets_a_pull_with_delete_and_partial_dir_through_and_nothing_else(tmp_path):
    """The desktop's exact run, `rsync -a --delete --partial-dir=.curo-partial curo-mirror@host:music/ here/`, through the real
    mirror-serve and rrsync -ro (ssh stood in by a script that runs mirror-serve as sshd would)."""
    import shutil

    import pytest

    rrsync = shutil.which("rrsync") or next((p for p in ("/usr/bin/rrsync", "/usr/share/rsync/scripts/rrsync") if Path(p).is_file()), "")
    if not (rrsync and shutil.which("rsync")):
        pytest.skip("rsync is not installed here")
    data = tmp_path / "data"
    music = data / "plugins" / "curosound" / "files"
    (music / "Artist").mkdir(parents=True)
    (music / "Artist" / "01 - Song.flac").write_bytes(b"x" * 100)
    (data / "mirror").mkdir()
    (data / "mirror" / "modules.json").write_text(json.dumps({"modules": {"music": str(music)}}))
    serve = _script(tmp_path, "mirror-serve", DATA_DIR=data, ROOTS=data, RRSYNC=rrsync)
    ssh = tmp_path / "ssh"
    ssh.write_text(f'#!/bin/bash\n[ "$1" = -l ] && shift 2\nshift\nexport SSH_ORIGINAL_COMMAND="$*"\nexec {sys.executable} -I {serve} pc-0123456789ab\n')
    ssh.chmod(0o755)
    here = tmp_path / "here"
    (here / "gone").mkdir(parents=True)
    (here / "gone" / "old.flac").write_bytes(b"y")
    run = ["rsync", "-a", "--delete", "--partial-dir=.curo-partial", "-e", str(ssh)]
    dry = subprocess.run([*run, "-n", "-i", "curo-mirror@host:music/", f"{here}/"], capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    assert "*deleting   gone/old.flac" in dry.stdout and (here / "gone" / "old.flac").exists()
    done = subprocess.run([*run, "curo-mirror@host:music/", f"{here}/"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (here / "Artist" / "01 - Song.flac").read_bytes() == b"x" * 100 and not (here / "gone").exists()
    push = subprocess.run([*run, f"{here}/", "curo-mirror@host:music/"], capture_output=True, text=True)
    assert push.returncode != 0 and "only reading" in push.stderr
    films = subprocess.run([*run, "curo-mirror@host:films/", f"{tmp_path}/f/"], capture_output=True, text=True)
    # The server's words always reach the PC (its stderr comes through ssh); the code is 77 unless rsync notices the closed stream
    # first and answers its own 12, which CI's busy runners showed. The desktop reads either (files/mirror.py, _refused).
    assert films.returncode in (77, 12) and "curo: module unavailable" in films.stderr
