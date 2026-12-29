"""A book's own contents (book_toc.py): titles and nesting from the EPUB's nav.xhtml or toc.ncx and the PDF's outline, in place of
Calibre's split file names ("index_split_002") and one entry per page."""

from __future__ import annotations

import shutil
import zipfile

import pytest

from src.plugins.curotrack import book_search, book_toc
from src import db

FILLER = "<p>" + "Words of a long chapter go on here. " * 20 + "</p>"
SPLIT1 = f"<html><body>{FILLER}<h2 id='s1'>The Second Part</h2>{FILLER}</body></html>"
SPLIT2 = f"<html><body>{FILLER}</body></html>"
NAV = """<html xmlns:epub="http://www.idpf.org/2007/ops"><body>
<nav epub:type="landmarks"><ol><li><a href="text/index_split_001.html">Start</a></li></ol></nav>
<nav epub:type="toc"><ol>
 <li><a href="text/index_split_001.html">Chapter One</a>
  <ol><li><a href="text/index_split_001.html#s1">The &amp; Second Part</a></li></ol></li>
 <li><a href="text/index_split_002.html">Chapter Two</a></li>
</ol></nav></body></html>"""
NCX = """<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/"><navMap>
<navPoint><navLabel><text>Chapter One</text></navLabel><content src="text/index_split_001.html"/>
  <navPoint><navLabel><text>Inside</text></navLabel><content src="text/index_split_001.html#s1"/></navPoint></navPoint>
<navPoint><navLabel><text>Chapter Two</text></navLabel><content src="text/index_split_002.html"/></navPoint>
</navMap></ncx>"""


def make_epub(path, nav=True):
    manifest = '<item id="a" href="text/index_split_000.html"/><item id="b" href="text/index_split_001.html"/><item id="c" href="text/index_split_002.html"/>'
    manifest += '<item id="nav" href="nav.xhtml" properties="nav"/>' if nav else '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf", f'<package xmlns="http://www.idpf.org/2007/opf"><manifest>{manifest}</manifest>'
                                        f'<spine{"" if nav else " toc=\"ncx\""}><itemref idref="a"/><itemref idref="b"/><itemref idref="c"/></spine></package>')
        z.writestr("OEBPS/text/index_split_000.html", "<html><body><p>Cover</p></body></html>")  # too short: not a section
        z.writestr("OEBPS/text/index_split_001.html", SPLIT1)
        z.writestr("OEBPS/text/index_split_002.html", SPLIT2)
        z.writestr("OEBPS/nav.xhtml" if nav else "OEBPS/toc.ncx", NAV if nav else NCX)


@pytest.fixture()
def conn(tmp_path):
    with db.connect(tmp_path / "c.sqlite") as c:
        yield c


@pytest.mark.parametrize("nav", [True, False], ids=["nav.xhtml", "toc.ncx"])
def test_an_epub_gets_its_own_titles_nesting_and_where_inside_a_section_an_entry_starts(conn, tmp_path, monkeypatch, nav):
    path = tmp_path / "book.epub"
    make_epub(path, nav)
    monkeypatch.setattr(book_search, "locate", lambda c, u, e="", f="": ("ed1:epub", path, "epub"))
    uid = db.upsert_citation(conn, {"type": "book", "title": "Split Book", "authors": []})
    got = book_search.contents(conn, uid)
    assert [(i["title"], i["level"]) for i in got["items"]] == [("Chapter One", 1), ("Chapter Two", 1)]  # not index_split_001
    inner = got["toc"][1]
    assert got["toc"][0] == {"title": "Chapter One", "level": 1, "section": 0, "fraction_in_section": 0.0}
    assert inner["level"] == 2 and inner["section"] == 0 and 0.4 < inner["fraction_in_section"] < 0.6
    assert inner["title"] == ("The & Second Part" if nav else "Inside")
    assert got["toc"][2] == {"title": "Chapter Two", "level": 1, "section": 1, "fraction_in_section": 0.0}


def test_a_book_without_contents_keeps_its_section_names(conn, tmp_path):
    path = tmp_path / "plain.epub"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", "not xml")
    assert book_toc.toc(path, "epub") == [] and book_toc.toc(path, "fb2") == []


def _pdf_with_outline(path):
    """Three pages and an outline: Part I (page 1) with Chapter 1 (page 2) under it, Part II (page 3)."""
    pages = 3
    objs = {1: "<< /Type /Catalog /Pages 2 0 R /Outlines 20 0 R >>",
            2: f"<< /Type /Pages /Kids [{' '.join(f'{3 + 2 * i} 0 R' for i in range(pages))}] /Count {pages} >>"}
    for i in range(pages):
        stream = f"BT /F1 12 Tf 50 700 Td (Page {i + 1} has words enough to be read by pdftotext here) Tj ET"
        objs[3 + 2 * i] = f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>"
        objs[4 + 2 * i] = f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"
    objs[20] = "<< /Type /Outlines /First 21 0 R /Last 23 0 R /Count 3 >>"
    objs[21] = "<< /Title (Part I) /Parent 20 0 R /Next 23 0 R /First 22 0 R /Last 22 0 R /Count 1 /Dest [3 0 R /XYZ 0 792 0] >>"
    objs[22] = "<< /Title (Chapter 1) /Parent 21 0 R /Dest [5 0 R /XYZ 0 792 0] >>"
    objs[23] = "<< /Title (Part II) /Parent 20 0 R /Prev 21 0 R /Dest [7 0 R /XYZ 0 792 0] >>"
    out, offsets = b"%PDF-1.4\n", {}
    for n in sorted(objs):
        offsets[n] = len(out)
        out += f"{n} 0 obj\n{objs[n]}\nendobj\n".encode()
    xref, size = len(out), max(objs) + 1
    out += f"xref\n0 {size}\n".encode() + b"".join((f"{offsets[n]:010d} 00000 n \n" if n in offsets else "0000000000 65535 f \n").encode() for n in range(size))
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(out)


@pytest.mark.skipif(not (shutil.which("pdftohtml") and shutil.which("pdftotext")), reason="poppler-utils is not installed")
def test_a_pdf_gets_its_outline_instead_of_one_entry_a_page(conn, tmp_path, monkeypatch):
    path = tmp_path / "outlined.pdf"
    _pdf_with_outline(path)
    monkeypatch.setattr(book_search, "locate", lambda c, u, e="", f="": ("ed1:pdf", path, "pdf"))
    uid = db.upsert_citation(conn, {"type": "book", "title": "Outlined", "authors": []})
    got = book_search.contents(conn, uid)
    assert got["kind"] == "pages" and "outline" in got["note"]
    assert [(e["title"], e["level"], e["section"]) for e in got["toc"]] == [("Part I", 1, 0), ("Chapter 1", 2, 1), ("Part II", 1, 2)]
