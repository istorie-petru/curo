"""The plugin contract (CLAUDE.md, laws L1): a plugin never imports another plugin, except `plugins.<need>.interface` of a
plugin in its `needs`. Found missing at the 6.26.1231 audit, when Feeds reached into Tracker's media_metadata for a picture."""

from __future__ import annotations

import ast
from pathlib import Path

from src import plugins

ROOT = Path(__file__).resolve().parents[1] / "src" / "plugins"


def _reached(path: Path, own: str) -> list[tuple[str, str, int]]:
    """(other plugin, module reached in it, line) for every import of another plugin in this file."""
    keys = {p.key for p in plugins.PLUGINS}
    depth = len(path.relative_to(ROOT).parts)  # plugins/<key>/x.py -> 2: "..<other>" is a sibling plugin
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            if node.level == depth and node.module:  # from ..<other>[.mod] import names
                parts = node.module.split(".")
                if parts[0] in keys and parts[0] != own:
                    mods = parts[1:] or [a.name for a in node.names]
                    out += [(parts[0], m, node.lineno) for m in mods]
            elif node.level == 0 and node.module and node.module.startswith(("plugins.", "src.plugins.")):
                parts = node.module.split(".")[1 if node.module.startswith("plugins.") else 2:]
                if parts and parts[0] in keys and parts[0] != own:
                    out += [(parts[0], ".".join(parts[1:]) or "?", node.lineno)]
    return out


def test_a_plugin_reaches_another_only_through_the_interface_of_one_it_needs():
    needs = {p.key: set(p.needs) for p in plugins.PLUGINS}
    known = {line.strip() for line in (Path(__file__).parent / "plugin_imports_known.txt").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")}
    wrong, seen = [], set()
    for path in sorted(ROOT.glob("*/**/*.py")):
        own = path.relative_to(ROOT).parts[0]
        if own not in needs:
            continue
        for other, mod, line in _reached(path, own):
            if mod != "interface" or other not in needs[own]:
                key = f"{path.relative_to(ROOT)} {other}.{mod}"
                seen.add(key)
                if key not in known:
                    wrong.append(f"{path.relative_to(ROOT)}:{line} imports {other}.{mod}")
    assert not wrong, "A plugin reaches into another (use plugins.<need>.interface or the shell):\n" + "\n".join(wrong)
    gone = known - seen
    assert not gone, "Gone from the code, take out of plugin_imports_known.txt:\n" + "\n".join(sorted(gone))
