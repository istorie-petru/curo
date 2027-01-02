"""Plugins are listed once (law L1.4): code outside a plugin's own folder asks `plugins.is_on`, `plugins.page_visible` or
`modules.is_enabled`, never compares a plugin's key itself. The comparisons that are left are in plugin_names_known.txt, which may only
shrink: a line whose comparison is gone fails too, so the list is kept true."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[2]
KNOWN = Path(__file__).with_name("plugin_names_known.txt")


def _keys() -> list[str]:
    text = (WEBAPP / "src" / "plugins" / "__init__.py").read_text(encoding="utf-8")
    return sorted(set(re.findall(r'Plugin\(\s*"([a-z]+)"', text)))


def _found() -> set[str]:
    keys = "|".join(_keys())
    compared = re.compile(rf'(==|!=|\bin\b)\s*[(\[{{]?\s*"({keys})"|"({keys})"\s*(==|!=)')
    listed = subprocess.run(["git", "ls-files", "src"], cwd=WEBAPP, capture_output=True, text=True, check=True).stdout.split()
    out = set()
    for name in listed:
        if not name.endswith(".py") or name.startswith("src/plugins/"):
            continue
        for line in (WEBAPP / name).read_text(encoding="utf-8").splitlines():
            if compared.search(line):
                out.add(f"{name}: {line.strip()}")
    return out


def test_the_plugin_keys_are_read():
    assert {"curotrack", "curonotes", "purse"} <= set(_keys())


def test_no_new_comparison_with_a_plugin_key_outside_the_plugins():
    known = {line for line in KNOWN.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")}
    found = _found()
    assert not found - known, "Ask plugins.is_on / page_visible / modules.is_enabled instead: " + "; ".join(sorted(found - known))
    assert not known - found, "Gone, take the line out of plugin_names_known.txt: " + "; ".join(sorted(known - found))
