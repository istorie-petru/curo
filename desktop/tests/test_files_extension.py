"""The GNOME Files extension's right-click menus (packaging/nautilus/curo-files.py), against a stand-in for the service."""

import importlib.util
import os
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
try:
    gi.require_version("Nautilus", "4.1")
    from gi.repository import Nautilus  # noqa: F401
except (ValueError, ImportError):
    pytest.skip("no Nautilus 4.1 bindings", allow_module_level=True)

EXT = Path(__file__).parent.parent / "packaging" / "nautilus" / "curodav-files.py"


class Info:
    def __init__(self, path):
        self.path = path

    def get_uri(self):
        return "file://" + self.path

    def is_directory(self):
        return True


class Proxy:
    def __init__(self):
        self.calls = []

    def get_name_owner(self):
        return ":1.5"

    def call(self, method, args, *rest):
        self.calls.append((method, args.unpack() if args else None))


def _ext(folders):
    spec = importlib.util.spec_from_file_location("curodav_files", EXT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    x = m.Curodav.__new__(m.Curodav)
    m.GObject.GObject.__init__(x)
    x.seen, x.proxy, x.folders = {}, Proxy(), folders
    return x


def labels(items):
    return [i.props.label for i in items]


def test_a_folder_the_fuse_paused_offers_the_answer():
    home = os.path.expanduser("~")
    notes = {"kind": "notes", "path": f"{home}/Curo/Notes", "state": "problem", "tripped": True, "mirror": False}
    x = _ext([notes])
    items = x.get_file_items([Info(notes["path"])])
    assert labels(items) == ["Restore the Files", "Keep the Changes", "Open in Curo"]
    items[0].activate()
    assert x.proxy.calls[-1] == ("Resolve", ("notes", "restore"))


def test_hidden_folders_are_never_offered_as_a_volume():
    home = os.path.expanduser("~")
    x = _ext([])
    assert labels(x.get_file_items([Info(f"{home}/Thesis")])) == ["Make This a Volume"]
    assert x.get_file_items([Info(f"{home}/.config")]) == []
    assert x.get_file_items([Info(f"{home}/Projects/.git")]) == []
