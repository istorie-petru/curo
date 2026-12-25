"""Static checks of the plugin contract, by reading the source (no import needed).

- A plugin imports no other plugin, except `curo.plugins.<need>.interface` for a plugin it names in `needs`.
- The shell (everything in `curo` outside `curo.plugins`) imports no plugin and never names an installed plugin's key in a
  string, so it can never grow code for one plugin.

Used by tests/test_plugin_contract.py and `scripts/check.py`.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Iterable

PLUGINS_PACKAGE = "curo.plugins"


def _imports(tree: ast.AST, module: str) -> Iterable[tuple[int, str]]:
    package_parts = module.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package_parts[: len(package_parts) - node.level + 1]
                target = ".".join(base + ([node.module] if node.module else []))
            else:
                target = node.module or ""
            for alias in node.names:
                yield node.lineno, f"{target}.{alias.name}"


def _module_name(root: Path, path: Path) -> str:
    rel = path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1] + ["__init__"]
    return ".".join(parts)


def check(server_root: Path, needs: dict[str, tuple[str, ...]]) -> list[str]:
    """Returns every breach of the contract under `server_root` (the folder holding the `curo` package).
    `needs` maps each installed plugin key to what it declares it needs."""
    problems: list[str] = []
    curo_dir = server_root / "curo"
    plugins_dir = curo_dir / "plugins"
    for path in sorted(curo_dir.rglob("*.py")):
        module = _module_name(server_root, path)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        rel = path.relative_to(server_root)
        in_plugin = plugins_dir in path.parents and path.parent != plugins_dir
        own = path.relative_to(plugins_dir).parts[0] if in_plugin else None
        seen: set[tuple[int, str]] = set()
        for line, target in _imports(tree, module):
            if not target.startswith(PLUGINS_PACKAGE + ".") or (line, target.split(".")[2]) in seen:
                continue
            other = target.split(".")[2]
            if other not in needs:
                continue  # an attribute of curo.plugins itself, not a plugin
            seen.add((line, other))
            if own is None:
                problems.append(f"{rel}:{line}: the shell imports plugin {other}")
            elif other != own:
                allowed = other in needs.get(own, ()) and target.split(".")[3:4] == ["interface"]
                if not allowed:
                    problems.append(f"{rel}:{line}: plugin {own} imports {target}; only curo.plugins.<need>.interface of a declared need is allowed")
        if own is None and path.name != "contract_check.py":
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in needs:
                    problems.append(f"{rel}:{node.lineno}: the shell names plugin {node.value!r}")
    return problems
