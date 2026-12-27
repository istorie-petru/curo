"""SM-2 (audit 2): a page fetched to swap in place (a switch on Settings, Plugins) brings its own <style nonce>; parsed as it came,
it broke this page's Content Security Policy and logged an error. It is parsed with this page's nonce. Runs static/smart_region.js
under node with a minimal fake DOM (the repo has no JS harness)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "static" / "smart_region.js"

HARNESS = r"""
let parsed = null;
global.window = { addEventListener() {}, location: { href: "http://x/", pathname: "/" } };
global.document = { addEventListener() {}, querySelector: (sel) => (sel.includes("nonce") ? { nonce: "OWN" } : null) };
global.DOMParser = class { parseFromString(html) { parsed = html; return {}; } };
require(process.argv[1]);
window.ccParsePage('<head><style nonce="THEIRS">:root{--accent:#1b8849}</style></head><body><p style="x">a</p></body>');
console.log(JSON.stringify(parsed));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_fetched_page_is_parsed_with_this_pages_nonce():
    out = subprocess.run(["node", "-e", HARNESS, str(SCRIPT)], capture_output=True, text=True, check=True).stdout
    html = json.loads(out)
    assert '<style nonce="OWN">' in html and "THEIRS" not in html and ":root{--accent:#1b8849}" in html
