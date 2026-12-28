"""Books live in plain Author/Title folders of Collections/Books, Curo's own store: the reader, OPDS, the explorer and uploads
read it, and it follows a book moved or renamed on the disk."""

import pytest

from src.plugins.curotrack import book_store, media_books
from src import db, files_tree
from src.plugins.curotrack import opds_router as opds

PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"


@pytest.fixture(params=["local", "production"])
def setup(tmp_path, monkeypatch, request):
    monkeypatch.setenv("CC_FILES_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("CC_DEPLOY_MODE", request.param)  # the tree links the books locally and copies them on a server
    with db.connect(tmp_path / "c.sqlite") as conn:
        db.set_app_meta(conn, "books_store", "own")  # Collections/Books, as on a server since the books left Calibre
        assert book_store.in_use(conn)
        uid = db.upsert_citation(conn, {"title": "The Dispossessed", "type": "book", "authors": [{"family": "Le Guin", "given": "Ursula K."}]})
        media_books.push(conn, uid)
        edition = db.get_edition(conn, db.save_edition(conn, uid, {}))
        media_books.store_file(conn, edition["uid"], PDF, "book.pdf")
        media_books.store_file(conn, edition["uid"], b"PK\x03\x04", "book.epub")
        files_tree.sync(conn)
        yield conn, tmp_path, uid, edition


def test_after_the_move_uploads_opds_and_the_explorer_use_the_store(setup):
    conn, tmp_path, uid, edition = setup
    other = db.upsert_citation(conn, {"title": "Lathe of Heaven", "type": "book", "authors": [{"family": "Le Guin", "given": "Ursula K."}]})
    media_books.push(conn, other)
    assert not (tmp_path / "files" / "Collections" / "Books" / "Ursula K. Le Guin" / "Lathe of Heaven").exists()  # no folder without a file
    ed = db.save_edition(conn, other, {})
    assert media_books.store_file(conn, ed, PDF, "x.pdf") is None
    assert (tmp_path / "files" / "Collections" / "Books" / "Ursula K. Le Guin" / "Lathe of Heaven" / "Lathe of Heaven.pdf").read_bytes() == PDF
    assert "Lathe of Heaven" in opds.recent(conn=conn).body.decode()
    assert book_store.files_by_path(conn, "Collections/Books/Ursula K. Le Guin")["Collections/Books/Ursula K. Le Guin/Lathe of Heaven/Lathe of Heaven.pdf"] == other


def test_a_book_folder_moved_in_the_explorer_is_followed(setup):
    conn, tmp_path, uid, edition = setup
    books = tmp_path / "files" / "Collections" / "Books"
    (books / "Classics").mkdir()
    (books / "Ursula K. Le Guin" / "The Dispossessed").rename(books / "Classics" / "The Dispossessed")
    files_tree.follow(conn, "Collections/Books/Ursula K. Le Guin/The Dispossessed", "Collections/Books/Classics/The Dispossessed")
    assert media_books.file_for(conn, edition["uid"], "PDF")[0] == books / "Classics" / "The Dispossessed" / "The Dispossessed.pdf"


def test_a_book_moved_or_renamed_outside_curodav_is_found_again(setup):
    conn, tmp_path, uid, edition = setup
    books = tmp_path / "files" / "Collections" / "Books"
    (books / "Shelf").mkdir()
    (books / "Ursula K. Le Guin" / "The Dispossessed").rename(books / "Shelf" / "Dispossessed")  # as Syncthing or a file manager would
    assert media_books.file_for(conn, edition["uid"], "PDF")[0] == books / "Shelf" / "Dispossessed" / "The Dispossessed.pdf"
    (books / "Shelf" / "Dispossessed" / "The Dispossessed.epub").rename(books / "Shelf" / "Dispossessed" / "Le Guin.epub")
    assert media_books.file_for(conn, edition["uid"], "EPUB")[0].name == "Le Guin.epub"


def test_plack_sees_the_files_on_the_disk_not_a_stale_format_list(setup):
    """The phone's Read button follows the format list: a list naming a file that is gone made Read fail, and a list missing a
    file that is there hid Read. Both now follow the disk, and the stored list is written back."""
    from src.plugins.curotrack import media_service as api_media

    conn, tmp_path, uid, edition = setup
    conn.execute("UPDATE citation_editions SET calibre_formats = 'AZW3,MOBI' WHERE uid = ?", (edition["uid"],))  # as left by Calibre
    conn.commit()
    item = next(i for i in api_media.catalogue(conn)["items"] if i["uid"] == uid)
    assert sorted(f["format"] for f in item["files"]) == ["EPUB", "PDF"]
    assert db.get_edition(conn, edition["uid"])["calibre_formats"] == "EPUB,PDF"
    assert api_media.book_file(conn, uid, edition["uid"], "EPUB")[0].name == "The Dispossessed.epub"
    with pytest.raises(api_media.EditError):
        api_media.book_file(conn, uid, edition["uid"], "AZW3")


def test_a_book_moved_outside_curodav_keeps_its_read_button(setup):
    from src.plugins.curotrack import media_service as api_media

    conn, tmp_path, uid, edition = setup
    books = tmp_path / "files" / "Collections" / "Books"
    (books / "Ursula K. Le Guin" / "The Dispossessed").rename(books / "Dispossessed")
    item = next(i for i in api_media.catalogue(conn)["items"] if i["uid"] == uid)
    assert sorted(f["format"] for f in item["files"]) == ["EPUB", "PDF"]
    assert api_media.book_file(conn, uid, edition["uid"], "PDF")[0] == books / "Dispossessed" / "The Dispossessed.pdf"


def test_a_file_that_arrives_in_a_books_folder_joins_the_book(setup):
    from src.plugins.curotrack import media_service as api_media

    conn, tmp_path, uid, edition = setup
    folder = tmp_path / "files" / "Collections" / "Books" / "Ursula K. Le Guin" / "The Dispossessed"
    (folder / "From my computer.azw3").write_bytes(b"azw3")  # as Syncthing would bring it
    (folder / "notes.txt").write_text("not a book")
    item = next(i for i in api_media.catalogue(conn)["items"] if i["uid"] == uid)
    assert sorted(f["format"] for f in item["files"]) == ["AZW3", "EPUB", "PDF"]
    assert api_media.book_file(conn, uid, edition["uid"], "AZW3")[0].name == "From my computer.azw3"


def test_plack_delete_puts_the_book_folder_in_the_bin(setup):
    """Deleting in Plack (István 2026-12-17): the entry goes, its Author/Title folder goes to the bin, where it can be put back."""
    from src import explorer_files
    from src.plugins.curotrack import plack_web

    conn, tmp_path, uid, edition = setup
    folder = media_books.file_for(conn, edition["uid"], "PDF")[0].parent
    assert folder.is_dir()
    assert plack_web.delete(conn, uid)["binned"] == 1
    assert db.get_citation_raw(conn, uid) is None and not folder.exists()
    binned = [p for p in explorer_files.bin_dir(conn).rglob("*.pdf")]
    assert [p.name for p in binned] == ["The Dispossessed.pdf"]
