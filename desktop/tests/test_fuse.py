"""The delete fuse against the case studies of the 2026-12-23 sync plan (canon 5.1)."""

import os

from curo_desktop.files.fuse import MARKER, Fuse


def make(root, n, prefix="f", size=10):
    root.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (root / f"{prefix}{i:05}.flac").write_bytes(os.urandom(size))


def setup(tmp_path, n=1000):
    root = tmp_path / "Music"
    make(root, n)
    f = Fuse(tmp_path / "fuse.sqlite")
    f.mark("m", root)
    assert f.check("m", root).first_look
    f.accept("m", root)
    return f, root


def test_case1_and_7_folder_emptied_trips(tmp_path):
    f, root = setup(tmp_path, 100)
    for p in root.glob("*.flac"):
        p.unlink()
    v = f.check("m", root)
    assert not v.ok and "empty" in v.reason


def test_case2_disk_not_mounted_trips_before_any_scan(tmp_path):
    f, root = setup(tmp_path, 30)
    (root / MARKER).unlink()
    assert not f.check("m", root).ok
    root.rename(tmp_path / "elsewhere")
    v = f.check("m", root)
    assert not v.ok and "missing" in v.reason


def test_case3_deleting_three_albums_passes(tmp_path):
    f, root = setup(tmp_path, 1000)
    for p in sorted(root.glob("*.flac"))[:15]:
        p.unlink()
    v = f.check("m", root)
    assert v.ok and len(v.gone) == 15


def test_big_real_loss_trips(tmp_path):
    f, root = setup(tmp_path, 1000)
    for p in sorted(root.glob("*.flac"))[:30]:
        p.unlink()
    v = f.check("m", root)
    assert not v.ok and len(v.gone) == 30


def test_case4_removing_duplicates_passes(tmp_path):
    f, root = setup(tmp_path, 900)
    for p in sorted(root.glob("*.flac"))[:100]:  # 100 doubles made, accepted, then removed again
        (root / ("copy of " + p.name)).write_bytes(p.read_bytes())
    f.accept("m", root)
    for p in root.glob("copy of *"):
        p.unlink()
    v = f.check("m", root)
    assert v.ok and not v.gone and v.moved == 100


def test_case5_renaming_an_artist_folder_loses_nothing(tmp_path):
    root = tmp_path / "Music"
    make(root / "Enescu", 300)
    make(root / "Other", 700)
    f = Fuse(tmp_path / "fuse.sqlite")
    f.mark("m", root)
    f.accept("m", root)
    (root / "Enescu").rename(root / "George Enescu")
    v = f.check("m", root)
    assert v.ok and v.moved == 300 and not v.gone and v.added == 0


def test_case6_small_folder_tidy_passes(tmp_path):
    f, root = setup(tmp_path, 50)
    for p in sorted(root.glob("*.flac"))[:2]:
        p.unlink()
    assert f.check("m", root).ok


def test_case8_mass_rewrite_by_another_program_trips_but_curodav_writes_pass(tmp_path):
    f, root = setup(tmp_path, 1000)
    files = sorted(root.glob("*.flac"))
    f.expect("m", [p.name for p in files[:500]])  # case 9: Curo's own cover edits
    for p in files[:500]:
        p.write_bytes(os.urandom(12))
    assert f.check("m", root).ok
    f.accept("m", root)
    for p in files[500:650]:  # case 8: 15% rewritten by someone else
        p.write_bytes(os.urandom(12))
    v = f.check("m", root)
    assert not v.ok and "rewritten" in v.reason


def test_changes_syncthing_applied_are_not_counted(tmp_path):
    f, root = setup(tmp_path, 1000)
    gone = sorted(root.glob("*.flac"))[:300]
    for p in gone:
        p.unlink()
    names = {p.name for p in gone}
    assert f.check("m", root, by_sync=lambda p, e: p in names).ok


def test_server_only_parts_are_not_a_loss(tmp_path):
    root = tmp_path / "Music"
    make(root / "Big", 400)
    make(root / "Rest", 600)
    f = Fuse(tmp_path / "fuse.sqlite")
    f.mark("m", root)
    f.accept("m", root)
    for p in (root / "Big").iterdir():
        p.unlink()
    assert f.check("m", root, ignored=["/Big"]).ok


def test_sizes(tmp_path):
    root = tmp_path / "Music"
    make(root / "A", 3, size=1000)
    make(root / "B", 1, size=500)
    f = Fuse(tmp_path / "fuse.sqlite")
    f.accept("m", root)
    files, total, parts = f.sizes("m")
    assert (files, total) == (4, 3500) and parts == {"A": 3000, "B": 500}
