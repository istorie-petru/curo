"""Volumes across computers (FS-14, FS-15): a rename goes to the server (or waits), a name given elsewhere comes back, and a
volume made on another computer can be joined into an empty folder."""

import pytest

from curo_desktop import config
from curo_desktop.api import ApiError, Unreachable
from curo_desktop.files import folders


class Server:
    def __init__(self):
        self.names = {"abcde-fghij": "Thesis", "zzzzz-yyyyy": "Photos 2026"}
        self.here = {"abcde-fghij"}
        self.down = False
        self.joined = []

    def volumes(self):
        if self.down:
            raise Unreachable("offline")
        return [{"folder_id": f, "name": n, "here": f in self.here} for f, n in self.names.items()]

    def rename_volume(self, folder_id, name):
        if self.down:
            raise Unreachable("offline")
        self.names[folder_id] = name
        return {"folder_id": folder_id, "name": name, "here": True}

    def join_volume(self, folder_id, device):
        if folder_id not in self.names:
            raise ApiError(404, "error", "Not Found")
        self.here.add(folder_id)
        self.joined.append((folder_id, device))
        return {"folder_id": folder_id, "name": self.names[folder_id], "here": True}


class Sync:
    def __init__(self):
        self.put = []

    def running(self):
        return True

    def rest(self, *a, **k):
        return None

    def put_folder(self, folder_id, label, path, devices, kind="", bin_dir=None, no_media=False):
        self.put.append((folder_id, label, str(path), kind))


@pytest.fixture
def paired():
    folders._save_state({"computer_id": "pc-1", "my_device": "ME", "server_device": "SRV",
                         "folders": {"vol-abcde-fghij": "abcde-fghij"},
                         "volumes": {"vol-abcde-fghij": {"name": "Thesis", "path": "/x"}}})


def test_a_rename_reaches_the_server_or_waits_for_it(paired):
    server = Server()
    server.down = True
    folders.rename_volume(Sync(), "vol-abcde-fghij", "PhD", server)
    assert folders.label("vol-abcde-fghij") == "PhD" and server.names["abcde-fghij"] == "Thesis"
    assert folders.state()["renames"] == {"abcde-fghij": "PhD"}
    folders.server_volumes(Server())  # the server still says Thesis: a rename waiting here wins
    assert folders.label("vol-abcde-fghij") == "PhD"
    server.down = False
    folders.send_renames(server)
    assert server.names["abcde-fghij"] == "PhD" and not folders.state()["renames"]


def test_a_name_given_on_another_computer_comes_here(paired):
    server = Server()
    server.names["abcde-fghij"] = "Doctorate"
    folders.server_volumes(server)
    assert folders.label("vol-abcde-fghij") == "Doctorate"


def test_joining_a_volume_made_elsewhere(paired, home, monkeypatch, tmp_path):
    server = Server()
    monkeypatch.setattr(folders, "sealed", lambda cfg: server)
    st = Sync()
    with pytest.raises(folders.SyncthingError):  # no fixed place: it asks where
        folders.join_volume(st, config.load(), "zzzzz-yyyyy")
    assert server.joined == [], "nothing is shared before a place is picked"
    kind = folders.join_volume(st, config.load(), "zzzzz-yyyyy", tmp_path / "Pictures" / "Photos 2026")
    assert kind == "vol-zzzzz-yyyyy" and folders.label(kind) == "Photos 2026"
    assert st.put[0][0] == "zzzzz-yyyyy" and str(st.put[0][2]).endswith("Pictures/Photos 2026") and st.put[0][3] == "sendreceive"
    assert server.joined == [("zzzzz-yyyyy", "ME")]


def test_joining_into_a_folder_with_files_is_refused(paired, home, monkeypatch, tmp_path):
    monkeypatch.setattr(folders, "sealed", lambda cfg: Server())
    full = tmp_path / "full"
    full.mkdir()
    (full / "a.txt").write_text("x")
    with pytest.raises(folders.SyncthingError):
        folders.join_volume(Sync(), config.load(), "zzzzz-yyyyy", full)
