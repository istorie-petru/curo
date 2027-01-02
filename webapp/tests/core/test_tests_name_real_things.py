"""A test that names a plugin checks that it exists (law L7.6, R11): every plugin, option or module a test switches, asks about or
forces through CC_MODULES is one Curo still has, so no test goes on testing a name that is gone."""

from __future__ import annotations

import re
from pathlib import Path

from src import modules, plugins

TESTS = Path(__file__).resolve().parents[1]
CALLED = re.compile(r'\b(?:plugins\.(?:is_on|switch|page_visible)|modules\.is_enabled)\(\s*(?:\w+,\s*)?"([a-z_]+)"')
FORCED = re.compile(r'"CC_MODULES"\s*(?:,|\]\s*=|:)\s*"([a-z_,]*)"')
# Names CC_MODULES takes that are not a module: "demo" fills a preview, an empty value forces none.
NOT_A_MODULE = {"demo", ""}


def _real() -> set[str]:
    names = set(modules.MODULES) | set(modules.LEGACY_KEYS) | set(plugins.BY_KEY) | set(plugins.OPTIONS)
    for plugin in plugins.PLUGINS:
        names |= set(plugin.modules)
    return names


def named() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for path in TESTS.rglob("test_*.py"):
        text = path.read_text(encoding="utf-8")
        found = set(CALLED.findall(text))
        for value in FORCED.findall(text):
            found |= set(value.split(","))
        for name in found - NOT_A_MODULE:
            out.setdefault(name, set()).add(path.name)
    return out


def test_the_scan_finds_the_names_tests_use():
    assert {"curotrack", "library", "academic"} <= set(named())


def test_every_plugin_or_module_a_test_names_exists():
    real = _real()
    gone = {name: sorted(files) for name, files in named().items() if name not in real}
    assert not gone, gone
