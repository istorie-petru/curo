"""QA-8 (Q7 Light pages): the service worker keeps one version of each static file and never keeps an error answer. Run in
node with stand-ins for the worker's caches and fetch."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SW = Path(__file__).resolve().parent.parent / "src" / "static" / "sw.js"

HARNESS = r"""
const fs = require("fs");
const store = new Map(); // url -> status
const cache = { keys: async () => [...store.keys()].map((url) => ({ url })), delete: async (r) => store.delete(r.url),
                put: async (r, resp) => { store.set(r.url, resp.status); }, addAll: async () => {} };
const caches = { open: async () => cache, match: async (r) => (store.has(r.url) ? { status: store.get(r.url) } : undefined), keys: async () => [] };
const listeners = {};
const self = { addEventListener: (name, fn) => { listeners[name] = fn; }, location: { origin: "http://x" }, skipWaiting() {}, clients: { claim() {} } };
let answer = 200;
const fetch = async () => ({ status: answer, type: "basic", clone() { return this; } });
new Function("self", "caches", "fetch", "URL", fs.readFileSync(process.argv[2], "utf8"))(self, caches, fetch, URL);
async function get(url) {
  const waits = [];
  let reply;
  listeners.fetch({ request: { method: "GET", url }, respondWith: (p) => { reply = p; }, waitUntil: (p) => waits.push(p) });
  await reply; await Promise.all(waits);
}
(async () => {
  await get("http://x/static/style.css?v=1");
  await get("http://x/static/style.css?v=2");
  await get("http://x/static/kit.js?v=1");
  answer = 500;
  await get("http://x/static/app.js?v=1");
  console.log(JSON.stringify([...store.keys()].sort()));
})();
"""


@pytest.fixture(scope="module")
def kept(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    script = tmp_path_factory.mktemp("sw") / "harness.js"
    script.write_text(HARNESS)
    done = subprocess.run([node, str(script), str(SW)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_a_new_version_replaces_the_old_one(kept):
    assert "http://x/static/style.css?v=2" in kept and "http://x/static/style.css?v=1" not in kept
    assert "http://x/static/kit.js?v=1" in kept


def test_an_error_answer_is_not_kept(kept):
    assert "http://x/static/app.js?v=1" not in kept
