"""Curonote's window: no folder until one is picked, a new note becomes a file only once typed and keeps its name while
typing, the journal writes only what was typed under today's heading, parts switch off, and the quick note never loses text."""

import itertools
import time
from datetime import date

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib  # noqa: E402

_ids = itertools.count()


def settle(seconds=0.05):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)


def app():
    Adw.init()
    a = Adw.Application(application_id=f"org.curo.TestCuronote{next(_ids)}")
    a.register(None)
    return a


@pytest.fixture()
def win(tmp_path):
    from curo_desktop import config
    from curo_desktop.gui import curonote as C

    root = tmp_path / "Notes"
    root.mkdir()
    cfg = config.load()
    cfg.curonote_folder = str(root)
    config.save(cfg)
    w = C.Win(app())
    yield w
    w.destroy()


def test_no_folder_shows_the_choice(tmp_path):
    from curo_desktop.gui import curonote as C

    w = C.Win(app())
    assert w.notes is None and w.body.get_visible_child_name() == "none" and not w.add_button.get_sensitive()
    w.destroy()


def test_a_new_note_is_a_file_once_typed(win):
    from curo_desktop.gui import curonote as C

    page = C.NotePage(win, None)
    page.save_now(final=True)
    assert not list(win.notes.root.rglob("*.md")), "an empty new note writes nothing"
    page.editor.buffer.set_text("Ink\n\nBlue-black")
    page.save_now()
    assert (win.notes.root / "Quick Notes" / "Ink.md").read_text().endswith("Blue-black\n")
    page.editor.buffer.set_text("Ink for the pen\n\nBlue-black")
    page.save_now()
    assert (win.notes.root / "Quick Notes" / "Ink.md").exists(), "the name stays while typing"
    page.save_now(final=True)
    assert (win.notes.root / "Quick Notes" / "Ink for the pen.md").exists() and not (win.notes.root / "Quick Notes" / "Ink.md").exists()
    win.refresh()
    assert [r.note.title for r in win.list] == ["Ink for the pen"]


def test_the_journal_writes_only_what_was_typed(win):
    j = win.journal
    j.show_week()
    assert j.editor.text().startswith("## " + date.today().strftime("%A"))
    j.dirty = True
    j.save_now()
    assert not list(win.notes.root.rglob("*.md")), "today's heading alone is not written"
    j.editor.buffer.insert(j.editor.buffer.get_end_iter(), "Snow in the morning.")
    j.save_now()
    files = list((win.notes.root / "Journal").rglob("*.md"))
    assert len(files) == 1 and "Snow in the morning." in files[0].read_text()


def test_parts_switch_off(win):
    from curo_desktop import config

    cfg = config.load()
    cfg.curonote.update(journal=False, search=False)
    config.save(cfg)
    win.apply_parts()
    assert not win.journal_page.get_visible() and not win.search_button.get_visible()
    assert win.stack.get_visible_child_name() == "notes"


def test_the_quick_note_without_a_folder_waits_and_comes_in(tmp_path):
    from curo_desktop import config, paths
    from curo_desktop.gui import curonote as C

    a = app()
    q = C.QuickWindow(a)
    q.editor.buffer.set_text("Call the archive\nbefore four")
    q.keep()
    waiting = list((paths.data_dir() / "curonote-waiting").glob("*.md"))
    assert len(waiting) == 1
    root = tmp_path / "Picked"
    root.mkdir()
    cfg = config.load()
    cfg.curonote_folder = str(root)
    config.save(cfg)
    w = C.Win(a)
    assert (root / "Quick Notes" / "Call the archive.md").exists() and not waiting[0].exists()
    w.destroy()
