"""Where you were, kept (István 2027-01-01: "a standardized and easy way so this bug disappears"): cd.keep
(static/ui/kit/keep.js) keeps each address's scroll and the length of its growing lists, and puts them back after Done
(hold), a reload and Back (restore); a click to another address starts at the top.

The part runs in node against a small stand-in for the browser; the apps that use it are checked in a preview with Playwright."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "src" / "static"
KEEP = STATIC / "ui" / "kit" / "keep.js"
APPS = [STATIC / "curocast" / "curocast.js", STATIC / "sound" / "sound.js", STATIC / "explorer.js", STATIC / "tasks_table.js",
        STATIC / "pineart" / "js" / "2-grid-and-items.js", STATIC / "plack" / "js" / "2-authors-genres-and-care.js",
        STATIC / "contacts_list.js", STATIC / "notebook_page.js", STATIC / "notebook_browse_more.js"]

HARNESS = r"""
const fs = require("fs");
async function page(href, how, stored) {
  const loc = new URL(href);
  const store = Object.assign({}, stored || {});
  const scroller = { scrollTop: 0, scrollHeight: 100000, clientHeight: 800 };
  const window = { addEventListener() {}, removeEventListener() {}, get location() { return loc; } };
  const g = {
    window, location: loc, URL, CSS: { escape: (s) => s },
    history: { state: null },
    document: { readyState: "complete", scrollingElement: scroller, addEventListener() {}, querySelectorAll: () => [], querySelector: () => null },
    sessionStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: (k) => { delete store[k]; } },
    performance: { getEntriesByType: () => [{ type: how }] },
    setTimeout, clearTimeout, setInterval, clearInterval,
  };
  new Function(...Object.keys(g), fs.readFileSync(process.argv[2], "utf8"))(...Object.values(g));
  let rows = 0;
  const list = { count: () => rows, more: () => { if (rows >= 90) return false; rows += 30; return true; } };
  return { keep: window.cd.keep, scroller, store, set rows(n) { rows = n; }, get rows() { return rows; }, list };
}
(async () => {
  const out = {};
  const kept = { "cd-kept-places": JSON.stringify({ "/tasks": { y: 0, boxes: {}, lists: {} }, "/curocast#/all": { y: 4200, boxes: {}, lists: { articles: 80 } } }) };
  // a reload: the list grows back to 80 rows (three parts of 30) and the place comes back
  let p = await page("http://x/curocast#/all", "reload", kept);
  p.keep.list("articles", p.list);
  p.rows = 30;
  await p.keep.restore();
  out.reloadRows = p.rows;
  out.reloadY = p.scroller.scrollTop;
  // a click to the address: the top, the list as drawn
  p = await page("http://x/curocast#/all", "navigate", kept);
  p.keep.list("articles", p.list);
  p.rows = 30;
  p.scroller.scrollTop = 500;
  await p.keep.restore();
  out.clickRows = p.rows;
  out.clickY = p.scroller.scrollTop;
  // drawn again in place (after Done): the list and the place stay
  p = await page("http://x/curocast#/all", "navigate", {});
  p.keep.list("articles", p.list);
  p.rows = 60;
  p.scroller.scrollTop = 3000;
  await p.keep.hold(() => { p.rows = 30; p.scroller.scrollTop = 0; });
  out.holdRows = p.rows;
  out.holdY = p.scroller.scrollTop;
  // mark: something covered the list, then it comes back
  p.scroller.scrollTop = 1234;
  const back = p.keep.mark();
  p.scroller.scrollTop = 0;
  await back();
  out.markY = p.scroller.scrollTop;
  // a list that has no more stops growing
  p = await page("http://x/curocast#/all", "reload", { "cd-kept-places": JSON.stringify({ "/curocast#/all": { y: 10, lists: { articles: 500 } } }) });
  p.keep.list("articles", p.list);
  p.rows = 30;
  await p.keep.restore();
  out.cappedRows = p.rows;
  // an open window's ?open= is the page's own address
  p = await page("http://x/tasks?open=%2Ftasks%2F1", "reload", { "cd-kept-places": JSON.stringify({ "/tasks": { y: 700, lists: {} } }) });
  await p.keep.restore();
  out.openY = p.scroller.scrollTop;
  out.traverse = p.keep.traverse();
  console.log(JSON.stringify(out));
})();
"""


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path_factory.mktemp("keep") / "harness.js"
    script.write_text(HARNESS)
    done = subprocess.run([node, str(script), str(KEEP)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_a_reload_grows_the_list_back_and_scrolls_to_the_place(results):
    assert results["reloadRows"] == 90  # parts of 30 until it shows at least the 80 it showed
    assert results["reloadY"] == 4200


def test_a_click_to_an_address_starts_at_the_top(results):
    assert results["clickRows"] == 30 and results["clickY"] == 0


def test_drawing_again_in_place_keeps_the_rows_and_the_place(results):
    assert results["holdRows"] == 60 and results["holdY"] == 3000


def test_a_mark_puts_the_place_back(results):
    assert results["markY"] == 1234


def test_a_list_with_no_more_stops_growing(results):
    assert results["cappedRows"] == 90


def test_an_open_window_keeps_the_page_address(results):
    assert results["openY"] == 700
    assert results["traverse"] is False


def test_the_apps_keep_their_place_with_cd_keep_and_no_copy_of_their_own():
    """One way for every app: each growing list is a cd.keep list; nobody keeps scroll or row counts by hand any more."""
    for app in APPS:
        text = app.read_text()
        assert "cd.keep." in text, app.name
        assert "keptRows" not in text and "cd-scroll-kept" not in text, app.name
