"""The shared music player (static/ui/kit/media.js, cd.player) loads the next song ahead (Curo 7 gaps, pick 7): a silent second
element fetches it once the current song has played a few seconds or nears its end, so the next one starts without a wait. It
loads nothing while paused, for a song that repeats itself or after "stop after this song", and lets the copy go once it plays.
The songs' streams answer "no-cache" with their ETag, so a switch only asks whether the file is still the same.

The part runs in node against a small stand-in for the browser."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MEDIA = Path(__file__).resolve().parent.parent / "src" / "static" / "ui" / "kit" / "media.js"

HARNESS = r"""
const fs = require("fs");
const made = [];
class FakeAudio {
  constructor() { this.attrs = {}; this.paused = true; this.duration = 0; this.currentTime = 0; this.on = {}; made.push(this); }
  set src(v) { this.attrs.src = v; } get src() { return this.attrs.src || ""; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  load() { this.loads = (this.loads || 0) + 1; }
  play() { this.paused = false; return Promise.resolve(); }
  pause() { this.paused = true; }
  addEventListener(name, fn) { (this.on[name] = this.on[name] || []).push(fn); }
  fire(name) { (this.on[name] || []).forEach((fn) => fn()); }
}
const window = { addEventListener() {}, localStorage: null, sessionStorage: null };
const g = { window, document: { body: { appendChild() {} }, addEventListener() {}, querySelector: () => null }, navigator: {},
  Audio: FakeAudio, EventTarget, CustomEvent: class { constructor(n, o) { this.type = n; this.detail = (o || {}).detail; } },
  location: { href: "http://x/" }, fetch: () => Promise.resolve({ status: 200, headers: { get: () => "" } }),
  cd: { define() {}, Element: class {} } };
g.EventTarget = class { constructor() { this.l = {}; } addEventListener(n, f) { (this.l[n] = this.l[n] || []).push(f); } dispatchEvent(e) { (this.l[e.type] || []).forEach((f) => f(e)); } };
new Function(...Object.keys(g), fs.readFileSync(process.argv[2], "utf8"))(...Object.values(g));
let stop = false;
const p = g.cd.player({ stream: (t) => "/s/" + t.id, stopAfter: () => stop });
const audio = made[0], ahead = made[1];
const tick = (at, dur) => { audio.currentTime = at; audio.duration = dur; audio.fire("timeupdate"); };
const out = {};
p.play([{ id: 1 }, { id: 2 }, { id: 3 }], 0);
tick(1, 200); out.early = p.ahead();
tick(6, 200); out.after5s = p.ahead(); out.aheadSrc = ahead.getAttribute("src");
p.next(true); out.playing = audio.getAttribute("src"); audio.fire("playing"); out.droppedAfterSwitch = p.ahead();
audio.pause(); tick(10, 200); out.paused = p.ahead();
audio.play(); p.repeat = "one"; tick(10, 200); out.repeatOne = p.ahead();
p.repeat = "off"; p.jump(2, 0, true); tick(10, 200); out.lastSong = p.ahead();
p.repeat = "all"; tick(11, 200); out.wrapsToFirst = p.ahead();
stop = true; tick(12, 200); out.stopAfter = p.ahead();
stop = false; p.repeat = "off"; p.jump(0, 0, true); tick(190, 200); out.nearEnd = p.ahead();
p.clear(); out.cleared = p.ahead();
console.log(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path_factory.mktemp("player") / "harness.js"
    script.write_text(HARNESS)
    done = subprocess.run([node, str(script), str(MEDIA)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_the_next_song_loads_once_the_current_one_has_played_a_few_seconds(result):
    assert result["early"] == ""
    assert result["after5s"] == "/s/2" == result["aheadSrc"]


def test_the_copy_goes_once_the_song_loaded_ahead_plays(result):
    assert result["playing"] == "/s/2"
    assert result["droppedAfterSwitch"] == ""


def test_nothing_loads_ahead_while_paused_repeating_one_or_stopping(result):
    assert result["paused"] == ""
    assert result["repeatOne"] == ""
    assert result["stopAfter"] == ""


def test_the_end_of_the_queue_loads_nothing_unless_it_repeats(result):
    assert result["lastSong"] == ""
    assert result["wrapsToFirst"] == "/s/1"


def test_a_song_near_its_end_loads_the_next_and_clearing_lets_it_go(result):
    assert result["nearEnd"] == "/s/2"
    assert result["cleared"] == ""


def test_song_streams_are_checked_with_the_server_before_a_kept_copy_is_used():
    from src.plugins.curosound import music

    assert music.STREAM_HEADERS == {"Cache-Control": "private, no-cache"}
    for name in ("music_router.py", "api.py"):
        text = (MEDIA.parents[3] / "plugins" / "curosound" / name).read_text()
        assert "headers=music.STREAM_HEADERS" in text, name
