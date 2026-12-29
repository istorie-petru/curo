"""The paper preview matches the PDF (gap 8 before Curo 6, 2026-12-26): a book's Text part without a heading of its own prints its
top headings as chapters, its pages have inner and outer margins, its words break where TeX may break them, and the last page
speaks texign's own words."""

from src import db
from src.plugins.documents.texign import designer, hyphens, pages
from tests.test_documents_designer import docs  # noqa: F401
from tests.test_notebook_export import client  # noqa: F401

SHY = "\u00ad"
BODY = "# Unu\n\nPrimul capitol, cu text.\n\n## O secțiune\n\nMai mult text.\n\n# Doi\n\nAl doilea capitol."


def _book(conn, body=BODY, heading="", extra=()):
    modules = [{"id": "m1", "type": "text", "heading": heading, "body": body}, *extra]
    return designer.normalize(conn, {"title": "Carte", "kind": "book", "design": {"lang": "ro"}, "modules": modules})


def test_a_books_text_without_a_heading_prints_its_top_headings_as_chapters(docs):
    with db.connect(docs.app.state.settings.db_path) as conn:
        tex, _ = designer.latex(conn, _book(conn))
        assert r"\chapter{Unu}" in tex and r"\chapter{Doi}" in tex and r"\section{O secțiune}" in tex
        view = designer.preview(conn, _book(conn))
        chapters = view["parts"][0]["chapters"]
        assert [c["heading"] for c in chapters] == ["Unu", "Doi"]
        assert "Primul capitol" in chapters[0]["html"] and "Al doilea" in chapters[1]["html"]
        # with a heading of its own the part is the chapter and its headings stay sections
        tex, _ = designer.latex(conn, _book(conn, heading="Capitol"))
        assert r"\chapter{Unu}" not in tex
        assert "chapters" not in designer.preview(conn, _book(conn, heading="Capitol"))["parts"][0]


def test_the_preview_draws_each_chapter_on_a_page_of_its_own(docs):
    with db.connect(docs.app.state.settings.db_path) as conn:
        doc = _book(conn)
    html = docs.post("/documents/doc/preview", json={"doc": doc}).text
    assert html.count('class="dp-chapter-word"') == 2 and "Unu</h2>" in html and "Doi</h2>" in html


def test_two_sided_pages_have_an_inner_and_an_outer_margin():
    a4 = {"paper": "a4", "orientation": "portrait", "margins": "normal"}
    book = pages.page_box(a4, "book", "foot", "two")
    assert (book["inner"], book["outer"]) == (round(26 * pages.PX_PER_MM, 1), round(34 * pages.PX_PER_MM, 1))
    margin = pages.page_box(a4, "article", "margin", "one")
    assert margin["inner"] == round(22 * pages.PX_PER_MM, 1) and margin["outer"] > margin["inner"]
    plain = pages.page_box(a4)
    assert plain["inner"] == plain["outer"] == plain["side"]


def test_words_break_where_tex_may_break_them_and_nothing_else_is_touched():
    out = hyphens.soften('<p class="conceptul">Legitimitatea reprezintă conceptul &hellip; 1848</p>', "ro")
    assert 'class="conceptul"' in out and "&hellip;" in out and "1848" in out
    assert out.count(SHY) >= 5 and out.replace(SHY, "") == '<p class="conceptul">Legitimitatea reprezintă conceptul &hellip; 1848</p>'
    word = out.split(">")[1].split()[0]
    assert not word.startswith("L" + SHY) and not word.endswith(SHY + "a")  # two letters at least before a break, three after
    kept = "<h3>Continuitatea</h3><header>Planificare</header><code>conceptul</code><script>var legitimitatea</script>"
    assert hyphens.soften(kept, "ro") == kept
    assert hyphens.soften("<p>Legitimitatea</p>", "xx") == "<p>Legitimitatea</p>"  # a language without patterns: words stay whole


def test_only_the_editors_paper_asks_for_soft_hyphens(docs):
    with db.connect(docs.app.state.settings.db_path) as conn:
        doc = _book(conn, body="Legitimitatea reprezintă conceptul central al articolului.")
    assert SHY not in docs.post("/documents/doc/preview", json={"doc": doc}).text
    assert SHY in docs.post("/documents/doc/preview", json={"doc": doc, "hyphens": True}).text


def test_the_last_page_speaks_texigns_own_words(docs):
    with db.connect(docs.app.state.settings.db_path) as conn:
        doc = _book(conn, extra=[{"id": "m2", "type": "colophon"}])
        doc["details"] = {**doc["details"], "organization": "Colegiul Național"}
    html = docs.post("/documents/doc/preview", json={"doc": doc}).text
    assert "<b>Instituție</b>" in html and "Colegiul Național" in html
