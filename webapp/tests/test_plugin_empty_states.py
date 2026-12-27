"""The plugin pages' empty states are Curo's one empty state (István 2026-12-27): <cd-empty> with an icon, a title, a line and
the buttons right under it, as on Tasks and Notes, never a page of their own with a big heading.

An empty player's Home (Curoread, Curofinn, Curogame) is drawn in node with stand-ins for the kit; the other pages (Curotrack,
Curocast, Pineart's empty grid) were checked in a real browser."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

PLAYERS = Path(__file__).resolve().parent.parent / "src" / "static" / "plack" / "players.js"

HARNESS = r"""
const fs = require("fs");
const node = (tag, props, ...kids) => ({ tag, props: props || {}, kids: kids.flat(Infinity).filter((x) => x != null && x !== false) });
const cd = (name, props, ...kids) => node("cd-" + name, props, ...kids);
cd.h = node;
const t = (s, v) => s.replace(/%\((\w+)\)s/g, (all, n) => (v && n in v ? v[n] : all));
const base = { h: node, icon: (n) => node("icon", { name: n }), t, tn: (a) => a, cd, lib: () => ({ items: [], collections: [] }), byUid: () => new Map() };
const window = {};
const doc = { querySelector: () => null, querySelectorAll: () => [], body: { dataset: {} }, addEventListener() {} };
new Function("window", "document", fs.readFileSync(process.argv[2], "utf8"))(window, doc);
const out = {};
for (const key of ["read", "finn", "game"]) {
  const k = new Proxy({ ...base, PART_KEY: key }, { get: (o, p) => (p in o ? o[p] : () => []) });
  out[key] = window.ccPlackPlayer(k).pages.home().map((n) => ({ tag: n.tag, title: n.props.title, icon: n.props.icon,
    text: n.props.text || "", kids: n.kids.map((c) => ({ tag: c.tag, cls: c.props.class || "" })) }));
}
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def homes(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path_factory.mktemp("empty") / "harness.js"
    script.write_text(HARNESS)
    done = subprocess.run([node, str(script), str(PLAYERS)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.parametrize("key, title, glyph", [("read", "Nothing to read here yet", "book-open"), ("finn", "Nothing to watch here yet", "tv"),
                                                ("game", "No games here yet", "gamepad-2")])
def test_an_empty_player_shows_the_one_empty_state(homes, key, title, glyph):
    [shown] = homes[key]
    assert shown["tag"] == "cd-empty"
    assert shown["title"] == title
    assert shown["icon"] == glyph
    assert shown["text"]


def test_its_buttons_sit_inside_it_add_first(homes):
    for shown in (h[0] for h in homes.values()):
        assert [k["tag"] for k in shown["kids"]] == ["button", "a"]
        assert "primary" in shown["kids"][0]["cls"]
