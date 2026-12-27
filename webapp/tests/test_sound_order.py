"""A hand-made playlist put in order (sound/order.js, run with node): by a column, with keys that break its ties, and with
similar songs together from seeds picked at random."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "src" / "static" / "sound"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs node")

SONGS = """
const T = [
 {id:1, path:"a", title:"Beta", artist:"Queen", album:"Opera", genre:"Rock", date:"1975", track:2, added_at:"2026-01-02", duration:200},
 {id:2, path:"b", title:"alpha", artist:"Queen", album:"Opera", genre:"Rock", date:"1975", track:1, added_at:"2026-01-03", duration:300},
 {id:3, path:"c", title:"Gamma", artist:"a-ha", album:"Hunting", genre:"Synth Pop", date:"1985", track:1, added_at:"2026-01-01"},
 {id:4, path:"d", title:"Delta", artist:"Abba", album:"Gold", genre:"Pop", date:"1979", track:1, added_at:"2026-01-04", duration:100},
];
"""


def run(body: str):
    script = "global.window = {}; require(process.argv[1]); require(process.argv[2]); const O = window.ccOrder;" + SONGS + body
    done = subprocess.run(["node", "-e", script, str(STATIC / "picks.js"), str(STATIC / "order.js")], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def test_a_column_sorts_both_ways_with_empty_values_last():
    got = run("""
const ids = (l) => l.map((t) => t.id);
console.log(JSON.stringify({
  title: ids(O.sortBy(T, O.headKeys("title", false))),
  titleDown: ids(O.sortBy(T, O.headKeys("title", true))),
  time: ids(O.sortBy(T, O.headKeys("duration", false))),
  timeDown: ids(O.sortBy(T, O.headKeys("duration", true))),
  album: ids(O.sortBy(T, O.headKeys("album", false))),
}));""")
    assert got["title"] == [2, 1, 4, 3] and got["titleDown"] == [3, 4, 1, 2]
    assert got["time"] == [4, 1, 2, 3] and got["timeDown"] == [2, 1, 4, 3]  # no length: last both ways
    assert got["album"] == [4, 3, 2, 1]  # Opera plays as the album does: track 1, then 2


def test_secondary_keys_break_ties_and_the_way_a_list_runs_is_read_back():
    got = run("""
const ids = (l) => l.map((t) => t.id);
const byArtist = O.sortBy(T, [{key:"artist", desc:true}, {key:"added", desc:true}]);
console.log(JSON.stringify({
  artist: ids(byArtist),
  runs: [O.runs(byArtist, "artist"), O.runs(O.sortBy(T, [{key:"title"}]), "title"), O.runs(T, "title"), O.runs(O.sortBy(T, [{key:"duration", desc:true}]), "duration")],
}));""")
    assert got["artist"] == [2, 1, 4, 3]
    assert got["runs"] == ["desc", "asc", "", "desc"]


def test_similar_songs_come_together_and_the_same_seeds_give_the_same_order():
    got = run("""
const seeded = (seed) => () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
const many = [];
for (let i = 0; i < 40; i++) { const band = ["Queen", "a-ha", "Abba", "Muse"][i % 4];
  many.push({id:i, path:"p" + i, title:"S" + i, artist:band, album:band + " LP", genre:band === "Muse" ? "Rock" : "Pop", date:"19" + (70 + i % 4 * 10), track:i}); }
const one = O.similar(many, seeded(7)).map((t) => t.id), two = O.similar(many, seeded(7)).map((t) => t.id);
const bands = O.similar(many, seeded(11)).map((t) => t.artist);
let changes = 0; for (let i = 1; i < bands.length; i++) if (bands[i] !== bands[i - 1]) changes++;
const p = {tracks: ["p1", "gone", "p0"]}, byPath = new Map(many.map((t) => [t.path, t]));
console.log(JSON.stringify({same: JSON.stringify(one) === JSON.stringify(two), all: new Set(one).size, changes,
  arranged: O.arrange(p, byPath, (l) => O.sortBy(l, [{key:"title"}]))}));""")
    assert got["same"] and got["all"] == 40
    assert got["changes"] == 3  # four bands, each in one run: seeds are never two songs of one artist
    assert got["arranged"] == ["p0", "p1", "gone"]  # a song no longer in the music keeps to the end
