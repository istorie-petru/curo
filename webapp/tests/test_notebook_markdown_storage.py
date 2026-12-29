"""A note is stored as Markdown only: every save writes the Markdown with the current names of what the note points at."""

from __future__ import annotations


from src import db


def _note(conn, uid, title, text):
    db.upsert_notebook_document(conn, {"uid": uid, "title": title, "blocks": [{"type": "paragraph", "data": {"text": text}}],
                                       "document_type": "full", "note_type": "", "is_template": 0})


def _markdown(conn, uid):
    return conn.execute("SELECT content_md FROM notebook_documents WHERE uid = ?", (uid,)).fetchone()[0]


def test_a_renamed_target_is_written_with_its_new_name_later(tmp_path):
    with db.connect(tmp_path / "a.sqlite") as conn:
        _note(conn, "n2", "Old title", "x")
        link = '<span class="cdx-wikilink" data-target-uid="n2" data-target-title="Old title">Old title</span>'
        _note(conn, "n1", "Essay", "See " + link)
        db.set_notebook_title(conn, "n2", "New title")
        assert _markdown(conn, "n1") == "See [[Old title]]\n"
        assert db.refresh_renamed_references(conn) == 1
        assert _markdown(conn, "n1") == "See [[New title]]\n"
        assert db.refresh_renamed_references(conn) == 0


def test_each_save_writes_the_markdown_with_current_names(tmp_path):
    with db.connect(tmp_path / "a.sqlite") as conn:
        _note(conn, "n2", "Old title", "x")
        link = '<span class="cdx-wikilink" data-target-uid="n2" data-target-title="Old title">Old title</span>'
        _note(conn, "n1", "Essay", "See " + link)
        assert _markdown(conn, "n1") == "See [[Old title]]\n"
        _note(conn, "n2", "New title", "x")
        db.set_notebook_document_content(conn, "n1", {"blocks": [{"type": "paragraph", "data": {"text": "See " + link}}]})
        assert _markdown(conn, "n1") == "See [[New title]]\n"


