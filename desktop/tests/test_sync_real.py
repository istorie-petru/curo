"""Two real Syncthings on this machine, one standing in for the server, to check what the fuse does end to end:
a local mass delete is held and restored, a delete that came from the server is not mistaken for one made here, a
mirror puts back local changes, and "server only" never deletes on the server. Slow (~1 min); needs the syncthing binary."""

import time

import pytest

from curo_desktop.files import folders, syncthing
from curo_desktop.files.fuse import Fuse
from curo_desktop.files.syncthing import Syncthing

pytestmark = [pytest.mark.syncthing, pytest.mark.skipif(not syncthing.binary(), reason="syncthing not installed")]


def wait(cond, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(1)
    return False


@pytest.fixture
def pair(tmp_path, home, monkeypatch):
    monkeypatch.setenv("CURO_SYNC_ROOT", str(tmp_path / "Curo"))
    me = Syncthing(home=tmp_path / "me-st", gui_port=18484, sync_port=22110)
    srv = Syncthing(home=tmp_path / "srv-st", gui_port=18485, sync_port=22111)
    me.start(), srv.start()
    try:
        a, b = me.device_id(), srv.device_id()
        me.add_device(b, "server", ["tcp://127.0.0.1:22111"])
        srv.add_device(a, "desktop", ["tcp://127.0.0.1:22110"])
        yield me, srv, a, b, tmp_path
    finally:
        me.stop(), srv.stop()


def share(me, srv, a, b, tmp_path, kind, files):
    server_dir = tmp_path / "server" / kind
    server_dir.mkdir(parents=True)
    for i in range(files):
        (server_dir / f"{i:04}.txt").write_text(f"file {i}\n" * 20)
    fid = f"curodav-{kind}"
    srv.put_folder(fid, kind, server_dir, [a], kind="sendreceive")
    srv.scan(fid)
    me.put_folder(fid, kind, folders.local_path(kind), [b], kind=folders.folder_type(kind), bin_dir=folders.bin_dir(kind))
    s = folders.state()
    s.setdefault("folders", {})[kind] = fid
    folders._save_state(s)
    folders.check(me)  # first look
    assert wait(lambda: len(list(folders.local_path(kind).glob("*.txt"))) == files), "first sync"
    assert wait(lambda: me.folder_status(fid).get("state") == "idle")
    folders.check(me)
    return fid, server_dir


def test_two_way_mass_delete_held_then_restored_and_server_deletes_pass(pair):
    me, srv, a, b, tmp_path = pair
    fid, server_dir = share(me, srv, a, b, tmp_path, "notes", 200)
    here = folders.local_path("notes")
    # a delete made on the server arrives here and is not mistaken for a local loss
    for p in sorted(server_dir.glob("*.txt"))[:60]:
        p.unlink()
    srv.scan(fid)
    assert wait(lambda: len(list(here.glob("*.txt"))) == 140)
    assert wait(lambda: me.folder_status(fid).get("state") == "idle")
    assert folders.check(me) == []
    # 100 of 140 deleted here: held, the server keeps them
    for p in sorted(here.glob("*.txt"))[:100]:
        p.unlink()
    tripped = folders.check(me)
    assert [k for k, _ in tripped] == ["notes"]
    time.sleep(3)
    assert len(list(server_dir.glob("*.txt"))) == 140
    print(folders.resolve(me, "notes", "restore", wait=60))
    assert len(list(here.glob("*.txt"))) == 140
    assert me.folders()[0]["type"] == "sendreceive" and not me.folders()[0]["paused"]
    # a small tidy goes through
    (here / "0100.txt").unlink()
    assert folders.check(me) == []
    assert wait(lambda: not (server_dir / "0100.txt").exists())


def test_mirror_puts_back_and_server_only_never_deletes_on_server(pair):
    me, srv, a, b, tmp_path = pair
    fid, server_dir = share(me, srv, a, b, tmp_path, "music", 30)
    here = folders.local_path("music")
    (here / "0001.txt").unlink()
    (here / "0002.txt").write_text("changed here")
    folders.check(me)
    assert wait(lambda: (here / "0001.txt").exists() and (here / "0002.txt").read_text().startswith("file 2"))
    assert (server_dir / "0002.txt").read_text().startswith("file 2")
    # a sub-folder kept on the server only
    sub = server_dir / "Enescu"
    sub.mkdir()
    for i in range(5):
        (sub / f"{i}.txt").write_text("x" * 100)
    srv.scan(fid)
    assert wait(lambda: len(list((here / "Enescu").glob("*.txt"))) == 5)
    folders.check(me)
    print(folders.server_only(me, "music", "Enescu"))
    assert not (here / "Enescu").exists()
    folders.check(me)
    time.sleep(3)
    assert len(list(sub.glob("*.txt"))) == 5
    assert folders.storage(me)["folders"][0]["server_only"] == ["Enescu"]
