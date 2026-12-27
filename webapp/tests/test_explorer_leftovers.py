"""Folders that nothing in Curo fills any more are the person's (István 2026-12-27: "some old Map folder and other protected
folders i can not delete"). C: > Maps, which Atlas left, is an ordinary folder shown inside α: deleted, moved and filled like
any folder of theirs, and gone on its own once empty. A link that leads outside Curo's folders or to nothing (Curodav's or
Home's move left some) is listed and goes to the Bin as a link; what it points at is never touched."""

import os

from src import db, explorer_files, files_tree
from tests.test_map_figures import _maps
from tests.test_notebook_export import client  # noqa: F401

ALPHA = explorer_files.volumes.ROOT


def _conn(c):
    return db.connect(c.app.state.settings.db_path)


def test_maps_is_an_ordinary_folder_that_goes_to_the_bin_and_back(client, tmp_path):
    root = _maps(client)
    with _conn(client) as conn:
        row = next(r for r in explorer_files.subfolders(conn, "files:" + ALPHA) if r["path"] == explorer_files.MAPS)
        assert row["draggable"] and "Atlas" in row["sub"] and row["icon"] == "map"
        assert files_tree.kind_of(explorer_files.MAPS) == files_tree.OWN
        assert explorer_files.changeable(conn, "Collections/Maps/dacia/build/svg/map.png")  # what is inside is theirs too
        assert explorer_files.accepts(explorer_files.MAPS)
        try:
            explorer_files.rename(conn, explorer_files.MAPS, "Old maps")
            raise AssertionError("renamed in place, it would leave α's view")
        except PermissionError as e:
            assert "into α" in str(e)
        assert explorer_files.to_bin(conn, explorer_files.MAPS)
        assert not (root / "Collections/Maps").exists()
        assert any(p.name == "Maps" for p in explorer_files.bin_dir(conn).rglob("Maps"))  # in the Bin, not gone
        assert explorer_files.MAPS not in [r["path"] for r in explorer_files.subfolders(conn, "files:" + ALPHA)]


def test_an_empty_maps_folder_goes_on_its_own_and_one_with_maps_stays(client):
    root = _maps(client)
    with _conn(client) as conn:
        files_tree.sync(conn)
        assert (root / "Collections/Maps/dacia/build/svg/map.pdf").is_file()
        import shutil

        shutil.rmtree(root / "Collections/Maps/dacia")
        files_tree.sync(conn)
        assert not (root / "Collections/Maps").exists()


def test_a_link_out_of_curo_or_to_nothing_can_be_deleted_and_its_target_stays(client, tmp_path):
    outside = tmp_path / "elsewhere"
    (outside / "Map").mkdir(parents=True)
    (outside / "Map" / "keep.svg").write_text("<svg/>")
    with _conn(client) as conn:
        alpha = files_tree.root_for(conn) / ALPHA
        alpha.mkdir(parents=True, exist_ok=True)
        (alpha / "Map").symlink_to(outside / "Map")  # an old link, absolute, out of the tree
        (alpha / "Captures").symlink_to("../../apps/captures")  # relative, moved a level deeper: leads nowhere
        files = explorer_files.items(conn, "files:" + ALPHA)
        gone = next(i for i in files if i["uid"] == f"{ALPHA}/Captures")
        assert gone["icon"] == "link" and "gone" in gone["sub"]
        assert f"{ALPHA}/Map" in [r["path"] for r in explorer_files.subfolders(conn, "files:" + ALPHA)]
        for name in ("Map", "Captures"):
            assert explorer_files.to_bin(conn, f"{ALPHA}/{name}")
            assert not os.path.lexists(alpha / name)
        assert (outside / "Map" / "keep.svg").read_text() == "<svg/>"  # the link went, never what it led to


def test_a_link_curo_keeps_is_not_a_dead_link(client, tmp_path):
    with _conn(client) as conn:
        files_tree._schema(conn)
        root = files_tree.root_for(conn)
        (root / "System").mkdir(parents=True, exist_ok=True)
        (root / "System/Backups").symlink_to(tmp_path)
        assert explorer_files.dead_link(conn, "System/Backups") is None and not explorer_files.to_bin(conn, "System/Backups")
