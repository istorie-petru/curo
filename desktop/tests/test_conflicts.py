"""The same file changed on two computers: the later change keeps the name, the other goes to the Bin, and the fuse doesn't
count the settled copy as a loss."""

import os
import time

from curo_desktop.files import conflicts
from curo_desktop.files.fuse import Fuse


def _write(p, text, age=0):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    t = time.time() - age
    os.utime(p, (t, t))


def test_the_later_change_keeps_the_name_and_the_other_goes_to_the_bin(tmp_path):
    root, bin_root = tmp_path / "Notes", tmp_path / "bin"
    _write(root / "Ideas" / "plan.md", "older here", age=600)
    _write(root / "Ideas" / "plan.sync-conflict-20261225-101500-ABCDEF1.md", "newer there", age=10)
    _write(root / "todo.md", "newer here", age=5)
    _write(root / "todo.sync-conflict-20261225-090000-ZZZZZZ9.md", "older there", age=900)
    done = dict(conflicts.settle(root, bin_root))
    assert (root / "Ideas" / "plan.md").read_text() == "newer there"
    assert (bin_root / done["Ideas/plan.md"]).read_text() == "older here"
    assert (root / "todo.md").read_text() == "newer here"
    assert (bin_root / done["todo.md"]).read_text() == "older there"
    assert not [p for p in root.rglob("*") if conflicts.is_conflict(p.name)]


def test_a_copy_whose_name_was_deleted_takes_it_back(tmp_path):
    root = tmp_path / "Notes"
    _write(root / "a.sync-conflict-20261225-101500-ABCDEF1.md", "kept")
    assert conflicts.settle(root, tmp_path / "bin") == [("a.md", "")]
    assert (root / "a.md").read_text() == "kept"


def test_settling_many_conflicts_never_trips_the_fuse(tmp_path):
    root = tmp_path / "Notes"
    for i in range(60):
        _write(root / f"n{i}.md", "here", age=100)
        _write(root / f"n{i}.sync-conflict-20261225-101500-ABCDEF1.md", "there", age=10)
    fuse = Fuse(tmp_path / "fuse.sqlite")
    fuse.mark("notes", root)
    fuse.accept("notes", root)
    settled = conflicts.settle(root, tmp_path / "bin")
    fuse.expect("notes", [k for k, _ in settled])
    v = fuse.check("notes", root)
    assert v.ok and not v.gone and not v.rewritten, v.reason
