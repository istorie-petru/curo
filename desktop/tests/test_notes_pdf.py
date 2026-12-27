"""Notes' Export PDF: the server builds the note, the PDF is saved beside it; a failed build or a non-PDF answer says so."""

import os

import pytest

from curo_desktop.curodemic import pdf
from curo_desktop.curodemic.store import Store


class Api:
    def __init__(self, states, file_bytes=b"%PDF-1.7 fake", error=""):
        self.states, self.file_bytes, self.error = list(states), file_bytes, error
        self.built, self.asked = None, []

    def build(self, body):
        self.built = body
        state = self.states.pop(0)
        return {"id": "j1", "state": state, "file": "Documents/Alpha.pdf" if state == "done" else "", "error": ""}

    def job(self, job_id):
        self.asked.append(job_id)
        state = self.states.pop(0)
        return {"id": job_id, "state": state, "file": "Documents/Alpha.pdf" if state == "done" else "", "error": self.error}

    def file_content(self, path):
        assert path == "Documents/Alpha.pdf"
        return self.file_bytes


@pytest.fixture()
def note(tmp_path):
    n = Store(tmp_path).create("Alpha", "Thesis", body="Words [@doe, 3].\n")
    old = n.path.stat().st_mtime - 60
    os.utime(n.path, (old, old))
    return n


def test_the_pdf_lands_beside_the_note(note):
    api, slept = Api(["queued", "running", "done"]), []
    out = pdf.build(api, note, sleep=slept.append)
    assert out == note.path.with_suffix(".pdf") and out.read_bytes().startswith(b"%PDF-")
    assert api.built == {"doc_class": "article", "title": "Alpha", "sources": [{"note": "Alpha"}]}
    assert api.asked == ["j1", "j1"] and slept == [pdf.POLL_S, pdf.POLL_S]
    assert not list(out.parent.glob(".*.part"))


def test_a_note_with_a_uid_is_found_by_it(note):
    note.meta["uid"] = "n123"
    assert pdf.spec(note)["sources"] == [{"note": "n123"}]


def test_a_note_saved_just_now_waits_for_sync_first(note):
    api, slept = Api(["done"]), []
    pdf.build(api, note, sleep=slept.append, now=lambda: note.path.stat().st_mtime + 5)
    assert slept == [pytest.approx(pdf.SETTLE_S - 5)]


def test_a_failed_build_says_why_and_writes_nothing(note):
    with pytest.raises(pdf.BuildFailed, match="Unknown source"):
        pdf.build(Api(["running", "failed"], error="Unknown source doe"), note, sleep=lambda _s: None)
    assert not note.path.with_suffix(".pdf").exists()


def test_an_answer_that_is_not_a_pdf_is_not_saved(note):
    with pytest.raises(pdf.BuildFailed):
        pdf.build(Api(["done"], file_bytes={"error": "x"}), note, sleep=lambda _s: None)
    assert not note.path.with_suffix(".pdf").exists()


def test_a_build_that_runs_too_long_is_left_on_the_server(note):
    ticks = iter(range(0, 1000, 100))
    with pytest.raises(pdf.BuildFailed, match="Still building"):
        pdf.build(Api(["running"] * 20), note, sleep=lambda _s: None, clock=lambda: next(ticks), wait_s=250)
