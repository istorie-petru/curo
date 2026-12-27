"""Search that survives Back (István 2026-12-27): cd.searchKeep (static/ui/kit/search_keep.js) keeps a live search's words in the
page's address, and the pages that search as you type use it.

The helper runs in node against a small stand-in for the browser (location, history, sessionStorage); the pages that use it
(Curoread and the other players, Curotrack, Curosound, Curocast, Pineart) are checked in a real browser (Playwright): search,
open a result, Back, and the words and results are there."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "src" / "static"
HELPER = STATIC / "ui" / "kit" / "search_keep.js"

HARNESS = r"""
const fs = require("fs");
function page(href) {
  const loc = new URL(href);
  const replaced = [];
  const listeners = {};
  const store = {};
  const window = {
    addEventListener: (t, f) => { (listeners[t] = listeners[t] || []).push(f); },
    get location() { return loc; },
  };
  const g = {
    window, location: loc,
    history: { state: null, replaceState: (s, _, to) => { replaced.push(to); const u = new URL(to, loc.href); loc.href = u.href; } },
    document: { readyState: "complete", scrollingElement: { scrollTop: 0 }, addEventListener() {}, querySelectorAll: () => [], activeElement: null },
    sessionStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } },
    performance: { getEntriesByType: () => [] },
    setTimeout, clearTimeout, setInterval, clearInterval,
  };
  const run = new Function(...Object.keys(g), fs.readFileSync(process.argv[2], "utf8"));
  run(...Object.values(g));
  return { keep: window.cd.searchKeep, loc, replaced };
}
const out = {};
// in the hash's own query
let p = page("http://x/curoread#/search");
out.hashEmpty = p.keep.read();
p.keep.write("dune  ");
out.hashWritten = p.loc.hash;
out.hashRead = p.keep.read();
p.keep.write("dune");
out.noRepeat = p.replaced.length;
p.keep.write("");
out.hashCleared = p.loc.hash;
// other hash parameters stay
p = page("http://x/curoread#/search?kind=book");
p.keep.write("a b");
out.hashKeepsOthers = p.loc.hash;
// no route in the hash: the page's own ?q=
p = page("http://x/pineart?pin=3");
p.keep.write("harbor");
out.searchWritten = p.loc.search;
out.searchRead = p.keep.read();
// a plain load is not Back or Forward
out.traverse = p.keep.traverse();
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path_factory.mktemp("keep") / "harness.js"
    script.write_text(HARNESS)
    done = subprocess.run([node, str(script), str(HELPER)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_words_live_in_the_hash_query(results):
    assert results["hashEmpty"] == ""
    assert results["hashWritten"] == "#/search?q=dune"
    assert results["hashRead"] == "dune"


def test_writing_the_same_words_adds_nothing_and_empty_takes_them_away(results):
    assert results["noRepeat"] == 1
    assert results["hashCleared"] == "#/search"


def test_other_parameters_stay(results):
    assert results["hashKeepsOthers"] == "#/search?kind=book&q=a+b"


def test_without_a_hash_route_the_page_query_is_used(results):
    assert results["searchWritten"] == "?pin=3&q=harbor"
    assert results["searchRead"] == "harbor"


def test_a_plain_load_is_not_a_traverse(results):
    assert results["traverse"] is False
