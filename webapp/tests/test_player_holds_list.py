"""A list's big Play is its Pause while the queue holds that list (sweep 2026-12-31): pressing it then pauses or goes on, and never
starts the list again from its first song. The kit's player (cd.player in ui/kit/media.js) says whether the queue holds a list,
in any order, so a shuffled queue counts too. Drawn in node with stand-ins for the browser."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MEDIA = Path(__file__).resolve().parent.parent / "src" / "static" / "ui" / "kit" / "media.js"

HARNESS = r"""
const fs = require("fs");
class Audio { constructor() { this.paused = true; this.currentTime = 0; } addEventListener() {} play() { this.paused = false; return Promise.resolve(); } pause() { this.paused = true; } }
const cd = { define() {}, Element: class {}, h: () => ({}), tr: (s) => s, icon: () => ({}) };
const document = { body: null, addEventListener() {}, querySelector: () => null };
const window = { addEventListener() {}, localStorage: null, sessionStorage: null };
const navigator = {};
new Function("cd", "document", "window", "navigator", "Audio", fs.readFileSync(process.argv[2], "utf8"))(cd, document, window, navigator, Audio);
const p = cd.player({ stream: (t) => "/s/" + t.path });
const a = { path: "a" }, b = { path: "b" }, c = { path: "c" };
const out = { empty: p.holds([a, b]) };
p.play([a, b, c], 0, false);
out.same = p.holds([a, b, c]);
out.otherOrder = p.holds([c, a, b]);
out.fewer = p.holds([a, b]);
out.other = p.holds([a, b, { path: "d" }]);
p.play([a, b, c], 1, true);
out.shuffled = p.holds([a, b, c]);
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def answers(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path_factory.mktemp("holds") / "harness.js"
    script.write_text(HARNESS)
    done = subprocess.run([node, str(script), str(MEDIA)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_an_empty_queue_holds_no_list(answers):
    assert answers["empty"] is False


def test_the_queue_holds_the_list_it_was_started_from_in_any_order(answers):
    assert answers["same"] is True
    assert answers["otherOrder"] is True
    assert answers["shuffled"] is True


def test_another_list_is_not_held(answers):
    assert answers["fewer"] is False
    assert answers["other"] is False
