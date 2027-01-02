"""Q7 Light pages (QA-8): every Lucide icon a template, script or route names is in the inline sprite, so no page has to fetch
the 512 KB library (static/icons/lucide-library.svg) for it. The library stays for icons a person picks (a space's icon)."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src"
NAMED = [re.compile(p) for p in (r'icon\(\s*["\']([a-z0-9-]+)["\']', r'\bicon=["\']([a-z0-9-]+)["\']', r'#icon-([a-z0-9-]+)',
                                 r'\bicon:\s*["\']([a-z0-9-]+)["\']', r'data-icon=["\']([a-z0-9-]+)["\']')]


def _symbols(path: Path, prefix: str) -> set[str]:
    return set(re.findall(rf'<symbol id="{prefix}([a-z0-9-]+)"', path.read_text(encoding="utf-8")))


def _files():
    static = SRC / "static"
    for path in SRC.rglob("*"):
        if path.suffix in (".html", ".py") or (path.suffix == ".js" and path.is_relative_to(static)):
            if any(part in path.parts for part in ("foliate", "api", "vendor")) or path.name.startswith("bundle_") or path.name == "kit.js":
                continue  # vendored code, generated clients and the joined bundles (their parts are read)
            yield path


def test_every_named_lucide_icon_is_in_the_sprite():
    sprite = _symbols(SRC / "templates" / "_icons_sprite.html", "icon-")
    library = _symbols(SRC / "static" / "icons" / "lucide-library.svg", "")
    missing = {}
    for path in _files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern in NAMED:
            for name in pattern.findall(text):
                if name in library and name not in sprite:  # a name outside Lucide is an app's own sprite (Art's)
                    missing.setdefault(name, path.relative_to(SRC).as_posix())
    assert missing == {}, "add these to templates/_icons_sprite.html (from static/icons/lucide-library.svg)"
