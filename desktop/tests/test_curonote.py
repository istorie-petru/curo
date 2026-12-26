"""Curonote: quick notes and the journal in a folder the person picks, the same files Curodemic writes, and the size guard."""

from datetime import date

import pytest


@pytest.fixture()
def notes(tmp_path):
    from curo_desktop.curonote.notes import Notes

    root = tmp_path / "Notes"
    root.mkdir()
    n = Notes(root)
    n.load()
    return n


def test_no_folder_until_one_is_picked(tmp_path):
    from curo_desktop import config
    from curo_desktop.curonote import notes as cn

    assert cn.folder() is None and cn.state(None) == "none", "Curonote never picks a place by itself"
    cfg = config.load()
    cfg.curonote_folder = str(tmp_path / "gone")
    config.save(cfg)
    assert cn.state(cn.folder()) == "missing"
    assert not (tmp_path / "gone").exists(), "a missing folder is never made again"


def test_quick_notes_are_curodemics_files(notes):
    q = notes.new("Ink for the pen\nBlue-black")
    assert q.rel == "Quick Notes/Ink for the pen.md" and q.body == "Blue-black\n"
    assert [n.title for n in notes.quick_notes()] == ["Ink for the pen"]
    assert notes.new("  \n ") is None


def test_saving_keeps_the_name_and_renames_on_a_new_title(notes):
    from curo_desktop.curonote import notes as cn

    q = notes.new("Shopping\nbread")
    q = notes.save(q, "Shopping\n\nbread and tea")
    assert q.path.name == "Shopping.md" and q.body == "bread and tea\n"
    q = notes.save(q, "Groceries\n\nbread and tea")
    assert q.path.name == "Groceries.md" and not (notes.root / "Quick Notes" / "Shopping.md").exists()
    assert cn.editor_text(q) == "Groceries\n\nbread and tea\n"


def test_journal_is_the_weeks_file_with_day_headings(notes):
    from curo_desktop.curonote import notes as cn

    day = date(2026, 12, 26)
    assert notes.week(day) is None, "looking makes no file"
    shown = cn.with_today("", day)
    assert shown == "## Saturday 26 December\n\n"
    assert not cn.worth_saving(shown, "", day), "today's empty heading alone is not written"
    assert cn.worth_saving(shown + "Snow.", "", day)
    j = notes.write_week(day, shown + "Snow.\n")
    assert j.rel == "Journal/2026/2026-52.md" and j.meta["journal"] == "2026-52"
    assert cn.with_today(j.body, day) == j.body, "the heading is not added twice"
    later = cn.with_today(j.body, date(2026, 12, 27))
    assert later.endswith("## Sunday 27 December\n\n") and "Snow." in later
    assert notes.weeks_with_entries() == ["2026-52"] and cn.monday_of("2026-52") == date(2026, 12, 21)


def test_week_labels():
    from curo_desktop.curonote import notes as cn

    today = date(2026, 12, 26)
    assert cn.week_label(date(2026, 12, 22), today) == "This Week"
    assert cn.week_label(date(2026, 12, 15), today) == "Last Week"
    assert cn.week_label(date(2026, 11, 4), today) == "2 November"
    assert cn.week_label(date(2025, 11, 4), today) == "3 November 2025"


def test_snippet_drops_markdown(notes):
    from curo_desktop.curonote import notes as cn

    q = notes.new("Gift\n\n- a used copy of *Solenoid*\n- tea")
    assert cn.snippet(q) == "a used copy of Solenoid"


def test_search_covers_notes_and_journal(notes):
    notes.new("Archive call\nabout the 1938 letters")
    notes.write_week(date(2026, 12, 26), "Read the letters at the archive.\n")
    assert len(notes.search("archive")) == 2 and notes.search("1938")[0].title == "Archive call"


def test_a_folder_that_lost_many_notes_at_once_is_held(notes):
    for k in range(60):
        notes.new(f"Note {k}\ntext")
    notes.load()
    for p in list((notes.root / "Quick Notes").glob("*.md"))[:2]:
        p.unlink()
    assert notes.load() is True and notes.held == 0, "a few gone is normal"
    for p in list((notes.root / "Quick Notes").glob("*.md"))[:50]:
        p.unlink()
    assert notes.load() is False and notes.held == 50
    assert len(notes.quick_notes()) == 58, "what was there is still shown, never read as deleted"
    notes.accept()
    assert notes.held == 0 and len(notes.quick_notes()) == 8


def test_a_folder_gone_keeps_what_was_read(notes, tmp_path):
    import shutil

    notes.new("Kept\ntext")
    shutil.rmtree(notes.root)
    assert notes.load() is False and notes.held == 1 and notes.quick_notes()[0].title == "Kept"


def test_every_part_can_be_switched_off():
    from curo_desktop import config
    from curo_desktop.curonote import notes as cn

    assert all(cn.on(p) for p in cn.PARTS)
    cfg = config.load()
    cfg.curonote["journal"] = False
    config.save(cfg)
    assert not cn.on("journal") and cn.on("search")
