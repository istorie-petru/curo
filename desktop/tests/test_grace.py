"""The grace window: edits made outside Curo are sent only once the folder is quiet and no program holds a file open."""

from curo_desktop.files.watch import MAX_WAIT, Watcher, editing


def _w(grace=30):
    w = Watcher.__new__(Watcher)  # no inotify thread: the test drives the changes
    import threading

    w.lock, w.dirty, w.since, w.open, w.grace, w.roots = threading.Lock(), {}, {}, {}, grace, {}
    return w


def test_quiet_for_the_grace_window_then_sent_once():
    w = _w(30)
    w.touch("notes", "plan.md", now=0)
    w.touch("notes", "plan.md", now=20)  # still typing and saving
    assert w.take(now=45) == [] and w.busy() == {"notes"}
    assert w.take(now=51) == ["notes"] and w.take(now=52) == []


def test_an_open_editor_holds_it_until_it_closes():
    w = _w(10)
    w.touch("docs", ".~lock.Thesis.odt#", now=0)  # LibreOffice opened the file
    w.touch("docs", "Thesis.odt", now=5)  # saved
    assert w.take(now=100) == [], "still open in LibreOffice"
    w.touch("docs", ".~lock.Thesis.odt#", gone=True, now=120)  # closed
    assert w.take(now=129) == [] and w.take(now=131) == ["docs"]


def test_a_folder_busy_all_day_is_looked_at_anyway():
    w = _w(30)
    w.touch("notes", "draft.md.swp", now=0)
    for t in range(10, int(MAX_WAIT), 10):
        w.touch("notes", "draft.md", now=t)
    assert w.take(now=MAX_WAIT + 1) == ["notes"]


def test_what_counts_as_still_editing():
    assert all(editing(n) for n in (".~lock.a.odt#", "~$Report.docx", ".notes.md.swp", ".#plan.md", ".goutputstream-AB12",
                                    "film.mkv.part", "x.crdownload", "a.kate-swp"))
    assert not any(editing(n) for n in ("plan.md", "Thesis.odt", "photo.jpg", "notes~"))
