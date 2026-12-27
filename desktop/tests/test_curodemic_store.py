"""Curodemic's notes: files in the server's own format, links that follow renames, quick notes, the journal, import, the
Bin, and books you write."""

import pytest


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("CURO_HOME", str(tmp_path / "home"))
    from curo_desktop.curodemic.store import Store

    root = tmp_path / "Notes"
    root.mkdir()
    s = Store(root)
    s.load()
    return s


def test_the_header_is_written_as_the_server_writes_it():
    from curo_desktop.curodemic import markdown as md

    text = md.join({"type": "Reading note", "tags": ["method", "a b"], "created": "2026-12-25T10:00:00+02:00", "page": "42"}, "Text\n")
    assert text == '---\ntype: Reading note\ntags: [method, a b]\ncreated: "2026-12-25T10:00:00+02:00"\npage: 42\n---\n\nText\n'
    meta, body = md.split(text)
    assert meta["tags"] == ["method", "a b"] and meta["page"] == "42" and body == "Text\n"
    assert md.join(meta, body) == text, "reading and writing a file changes nothing"


def test_title_is_the_file_name_unless_the_name_cannot_hold_it():
    from curo_desktop.curodemic import markdown as md

    assert md.title_of({}, "Plain") == "Plain"
    assert md.title_of({"title": "What: why?"}, "What- why-") == "What: why?"
    assert md.title_of({"title": "Something else"}, "Plain") == "Plain", "a header title the name does not match is ignored"


def test_create_link_rename_and_backlinks(store):
    a = store.create("Lorem ipsum", "Thesis", "Note", body="See [[Tempor]] and [[Tempor|this one]].\n")
    t = store.create("Tempor", "Thesis")
    assert (store.root / "Thesis" / "Lorem ipsum.md").exists()
    assert store.backlinks(t) == [a]
    moved = store.rename(t, "Tempor incididunt")
    assert moved.path.name == "Tempor incididunt.md" and not (store.root / "Thesis" / "Tempor.md").exists()
    again = store.get(a.rel)
    assert again.body == "See [[Tempor incididunt]] and [[Tempor incididunt|this one]].\n"


def test_a_title_with_a_colon_keeps_its_name_in_the_header(store):
    n = store.create("Why: a question", "")
    assert n.path.name == "Why- a question.md" and n.title == "Why: a question"


def test_quick_note_and_journal(store):
    q = store.quick("Buy ink\nfor the pen")
    assert q.rel == "Quick Notes/Buy ink.md" and q.body == "for the pen\n"
    assert store.quick("   \n") is None
    from datetime import date

    j = store.journal(date(2026, 12, 25))
    assert j.rel == "Journal/2026/2026-52.md" and j.meta["journal"] == "2026-52"
    assert store.journal(date(2026, 12, 24)) is j, "one entry a week"


def test_an_outside_edit_is_never_lost(store, tmp_path):
    from curo_desktop.curodemic import store as S

    n = store.create("Open note", "", body="mine\n")
    n.path.write_text("---\ntype: Note\n---\n\nfrom GNOME Text Editor\n")
    assert store.changed_outside(n)
    store.save(n, body="mine, changed\n")
    kept = list(S.bin_root().rglob("*.md"))
    assert kept and "from GNOME Text Editor" in kept[0].read_text()
    assert "mine, changed" in n.path.read_text()


def test_remove_goes_to_the_bin(store):
    from curo_desktop.curodemic import store as S

    n = store.create("Old", "Drafts", body="x\n")
    store.remove(n)
    assert not n.path.exists() and any(p.name.startswith("Old (removed") for p in S.bin_root().rglob("*.md"))


def test_search_tags_and_places(store):
    store.create("Alpha", "Thesis/Chapter 1", body="method here\n", meta={"tags": ["method"]})
    store.create("Beta", "Courses", body="nothing\n")
    store.load()
    assert [n.title for n in store.search("METHOD")] == ["Alpha"]
    assert store.tags() == {"method": 1}
    assert store.folders() == ["Courses", "Thesis"]
    assert store.folders("Thesis") == ["Chapter 1"]
    assert [n.title for n in store.in_folder("Thesis")] == ["Alpha"]


def test_import_keeps_folders_skips_copies_and_brings_pictures(store, tmp_path):
    src = tmp_path / "vault"
    (src / "sub").mkdir(parents=True)
    (src / "a.md").write_text("# A\n![pic](pic.png)\n")
    (src / "pic.png").write_bytes(b"\x89PNG")
    (src / "sub" / "b.md").write_text("---\ntags: [x]\n---\n\nB\n")
    (src / ".obsidian").mkdir()
    (src / ".obsidian" / "hidden.md").write_text("no")
    done = store.import_paths([src])
    assert done == {"added": 2, "same": 0, "pictures": 1}
    a = store.get("vault/a.md")
    assert "![pic](<.attachments/pic.png>)" in a.body and (store.root / "vault" / ".attachments" / "pic.png").exists()
    assert store.get("vault/sub/b.md").tags == ["x"]
    assert store.import_paths([src])["same"] == 2, "importing twice adds nothing"


def test_a_big_import_asks_first(store, tmp_path, monkeypatch):
    from curo_desktop.curodemic import store as S

    src = tmp_path / "many"
    src.mkdir()
    for i in range(30):
        (src / f"n{i}.md").write_text(f"note {i}\n")
    monkeypatch.setattr(S, "too_many", lambda count, total: count >= 25)
    with pytest.raises(S.TooMany):
        store.import_paths([src])
    assert store.import_paths([src], sure=True)["added"] == 30


def test_a_book_you_write(store):
    from curo_desktop.curodemic import bookmaker as B

    book = B.make(store, "My Book")
    assert book.kind == "Book" and [c.title for c in B.chapters(store, book)] == ["Chapter 1"]
    two = B.add_chapter(store, store.get(book.rel), "Second")
    book = store.get(book.rel)
    assert [c.title for c in B.chapters(store, book)] == ["Chapter 1", "Second"]
    book = B.move_chapter(store, book, two, -1)
    assert [c.title for c in B.chapters(store, book)] == ["Second", "Chapter 1"]
    store.rename(store.get(two.rel), "The Start")
    book = store.get(book.rel)
    assert book.meta["chapters"] == ["The Start", "Chapter 1"], "the order follows a rename"
    store.save(store.by_title("The Start"), body="# Part one\nWords\n")
    out = B.export_markdown(store, book)
    assert out.startswith("# My Book\n") and "## The Start\n\n## Part one\nWords" in out
    assert B.build_spec(store, book) == {"doc_class": "book", "title": "My Book", "sources": [{"note": "The Start"}, {"note": "Chapter 1"}]}


def test_no_typed_folder_leaves_the_notes_folder(store):
    for folder in ("../../out", "/etc", "a/../../b", "..", ".hidden/x"):
        n = store.create("Out", folder)
        assert n.path.resolve().is_relative_to(store.root.resolve()), folder
        assert ".." not in n.rel and not n.rel.startswith(".")
    assert store.make_folder("../escape").resolve().is_relative_to(store.root.resolve())
    m = store.move(store.create("Mv", "A"), "../../x")
    assert m.path.resolve().is_relative_to(store.root.resolve())


def test_the_citation_picker_finds_sources_then_library_entries(tmp_path):
    from curo_desktop.curodemic import sources

    (tmp_path / "sources.bib").write_text(
        '@book{eliade1957,\n  title = {Le sacré et le profane},\n  author = {Eliade, Mircea},\n  year = {1957},\n  plackid = {p1}\n}\n',
        encoding="utf-8")
    known = sources.load(tmp_path)
    items = [{"uid": "p1", "title": "Le sacré et le profane", "authors": ["Mircea Eliade"], "year": "1957"},
             {"uid": "p2", "title": "Mythe et réalité", "authors": ["Mircea Eliade"], "year": "1963"},
             {"uid": "p3", "title": "Solenoid", "authors": ["Mircea Cărtărescu"], "year": "2015"}]
    got = sources.find(known, items, "eliade")
    assert [(k, v if k == "source" else v["uid"]) for k, v, _ in got] == [("source", "eliade1957"), ("item", "p2")], "p1 is cited already"
    assert sources.find(known, items, "sacre 1957")[0][2] == "Le sacré et le profane · Eliade · 1957 · @eliade1957"
    assert [v["uid"] for k, v, _ in sources.find(known, items, "cartarescu")] == ["p3"], "accents do not matter"
    by_hand = {"h": {"handle": "h", "title": "Mythe et réalité", "year": "1963", "authors": []}}
    assert [k for k, _v, _ in sources.find(by_hand, items, "mythe")] == ["source"], "written by hand without its id: still the same book"
    handle, _ = sources.for_item(tmp_path, items[2])
    assert sources.citation(handle, "12") == f"[@{handle}, 12]" and handle in sources.load(tmp_path)
