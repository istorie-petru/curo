"""The table (.csv) and bibliography (.bib) editors' parsers (static/explorer_tables.js), run in node: what they read
and write back. István 2026-12-26: easy visual editors for bib and csv files."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "src" / "static" / "explorer_tables.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")


def run(code: str):
    out = subprocess.run(["node", "-e", f"const T = require({json.dumps(str(SCRIPT))});\nconsole.log(JSON.stringify((() => {{ {code} }})()));"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_csv_reads_quotes_commas_and_line_breaks_and_writes_them_back():
    text = 'Name,Note\r\n"Ionescu, Mihai","said ""hi""\r\nthen left"\r\nAna,\r\n'
    got = run(f"const t = T.parseCsv({json.dumps(text)}); return [t.rows, T.writeCsv(t)];")
    assert got[0] == [["Name", "Note"], ["Ionescu, Mihai", 'said "hi"\r\nthen left'], ["Ana", ""]]
    assert got[1] == text


def test_csv_finds_semicolons_and_tabs_and_evens_out_short_rows():
    assert run('return T.parseCsv("a;b;c\\n1;2\\n").rows') == [["a", "b", "c"], ["1", "2", ""]]
    assert run('return T.parseCsv("a\\tb\\n1\\t2").delimiter') == "\t"
    assert run('const t = T.parseCsv("a;b\\n"); t.rows.push(["x;y", "z"]); return T.writeCsv(t)') == 'a;b\n"x;y";z\n'


BIB = """% kept as it is
@string{ cup = "Cambridge University Press" }

@book{hitchins1996,
  author = {Hitchins, Keith},
  title  = {The {Romanians}, 1774--1866},
  year   = 1996,
}

@article{boia2001,
  author       = "Boia, Lucian",
  journaltitle = cup # " Review",
  month        = jan,
  title        = {History and Myth}
}
"""


def test_an_untouched_bibliography_is_written_back_exactly():
    assert run(f"return T.writeBib(T.parseBib({json.dumps(BIB)}))") == BIB


def test_bib_reads_the_fields_and_keeps_macros_when_a_source_changes():
    got = run(f"""const b = T.parseBib({json.dumps(BIB)}); const e = b.filter((x) => x.entry)[1].entry;
        e.fields.find((f) => f.name === "title").value = "History and Myth in Romanian Consciousness"; e.changed = true;
        e.fields.push({{ name: "note", value: "for the exam", raw: "", bare: false, was: "" }});
        return [b.filter((x) => x.entry).map((x) => [x.entry.type, x.entry.key, x.entry.fields.map((f) => [f.name, f.value])]), T.writeBib(b)];""")
    assert got[0][0] == ["book", "hitchins1996", [["author", "Hitchins, Keith"], ["title", "The {Romanians}, 1774--1866"], ["year", "1996"]]]
    written = got[1]
    assert "@book{hitchins1996,\n  author = {Hitchins, Keith}," in written  # untouched: as it was
    assert "  journaltitle = cup # \" Review\",\n  month        = jan," in written  # joined parts and a month macro stay bare
    assert "  title        = {History and Myth in Romanian Consciousness}," in written and "  note         = {for the exam}\n}" in written
    assert written.startswith("% kept as it is\n@string{ cup = \"Cambridge University Press\" }")


def test_a_new_source_and_a_removed_one():
    got = run("""const b = T.parseBib("@misc{a, title={A}}\\n"); b.splice(0, 1);
        b.push({ entry: { type: "book", key: "new1", fields: [{ name: "title", value: "New", was: "" }, { name: "year", value: "", was: "" }], changed: true, was: {} } });
        return T.writeBib(b);""")
    assert got == "\n@book{new1,\n  title = {New}\n}\n" or got == "@book{new1,\n  title = {New}\n}\n"


def test_a_broken_bibliography_says_so_instead_of_losing_text():
    with pytest.raises(subprocess.CalledProcessError) as caught:
        run('return T.parseBib("@book{a, title = {never closed")')
    assert "never closed" in caught.value.stderr
