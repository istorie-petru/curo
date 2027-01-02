"""Q8 No leftovers (QA-9): no Python function or class that nothing uses, and no script or style sheet in static/ that nothing
loads. What is left today is in no_leftovers_known.txt; that list may only shrink: a new leftover fails, and so does a line
whose leftover is gone."""

import re
from pathlib import Path

import vulture

WEBAPP = Path(__file__).resolve().parents[2]
KNOWN = Path(__file__).with_name("no_leftovers_known.txt")
# FastAPI, pytest and the MCP server call these by their decorator, never by name.
CALLED_BY_DECORATOR = ["@*router.*", "@app.*", "@*.get", "@*.post", "@*.put", "@*.delete", "@*.patch", "@pytest.*", "@mcp.*", "@*tool*"]
STATIC = WEBAPP / "src" / "static"
# Files the browser asks for by a fixed name, or that the bundle builder joins (scripts/build_static_bundle.py).
LOADED_BY_NAME = {"sw.js", "manifest.webmanifest"}


def _known() -> set[str]:
    return {line.strip() for line in KNOWN.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}


def _unused_python() -> set[str]:
    v = vulture.Vulture(ignore_decorators=CALLED_BY_DECORATOR, ignore_names=["pytest_*"])  # pytest calls its hooks by name
    v.scavenge([str(WEBAPP / "src"), str(WEBAPP / "tests"), str(WEBAPP / "scripts")], exclude=[str(STATIC)])
    found = set()
    for item in v.get_unused_code(min_confidence=60):
        if item.typ in ("function", "class"):
            found.add(f"{Path(item.filename).relative_to(WEBAPP).as_posix()} {item.name}")
    return found


def _unused_static() -> set[str]:
    names = [p for p in STATIC.glob("*") if p.is_file() and p.suffix in (".js", ".css") and p.name not in LOADED_BY_NAME]
    text = []
    for folder, globs in ((WEBAPP / "src", ("*.py", "*.html", "*.js", "*.css")), (WEBAPP / "scripts", ("*.py",))):
        for glob in globs:
            for path in folder.rglob(glob):
                if path.parent != STATIC or path.suffix == ".js":
                    text.append(path.read_text(encoding="utf-8", errors="ignore"))
    joined = "\n".join(text)
    return {f"src/static/{p.name}" for p in names
            if not re.search(rf"(?<![\w-]){re.escape(p.name)}|['\"/]{re.escape(p.stem)}['\"]", joined.replace(p.read_text(encoding="utf-8", errors="ignore"), ""))}


def test_no_new_leftovers():
    new = (_unused_python() | _unused_static()) - _known()
    assert not new, "Nothing uses these: remove them (or, when something does, say what in a comment and tell vulture):\n" + "\n".join(sorted(new))


def test_the_known_list_only_shrinks():
    gone = _known() - (_unused_python() | _unused_static())
    assert not gone, "Gone from the code, take out of no_leftovers_known.txt:\n" + "\n".join(sorted(gone))
