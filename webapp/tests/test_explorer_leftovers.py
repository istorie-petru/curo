"""Folders that nothing in Curo fills any more are the person's (István 2026-12-27: "some old Map folder and other protected
folders i can not delete"). The maps Atlas left are an ordinary folder in α (2026-12-29). A link that leads outside Curo's folders or to nothing (Curodav's or
Home's move left some) is listed and goes to the Bin as a link; what it points at is never touched."""

import os

from src import db, explorer_files, files_tree
from tests.test_notebook_export import client  # noqa: F401

ALPHA = explorer_files.volumes.ROOT


def _conn(c):
    return db.connect(c.app.state.settings.db_path)


def test_the_maps_atlas_left_move_into_alpha_once(client, tmp_path, monkeypatch):
    """The old Collections/Maps (beside α) becomes α/Maps at the first start, an ordinary folder (István 2026-12-29)."""
    from src import media_places

    with _conn(client) as conn:
        root = files_tree.root_for(conn)
    old = root / "Collections" / "Maps" / "dacia" / "build"
    old.mkdir(parents=True)
    (old / "map.pdf").write_bytes(b"%PDF-1.4")
    media_places.fold_into_alpha(client.app.state.settings.db_path)
    assert (root / ALPHA / "Maps" / "dacia" / "build" / "map.pdf").is_file() and not (root / "Collections" / "Maps").exists()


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
