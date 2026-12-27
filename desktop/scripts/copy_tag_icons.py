"""Copy the icons a tag (or a habit) can have on the web into the GNOME app, so tags look the same in both.

The web draws an icon from its own sprite (templates/_icons_sprite.html) and fills in the rest from the Lucide library
(static/icons/lucide-library.svg); this does the same, for the names the web's icon picker offers (routers/labels.py
ICON_GROUPS and habit_view.py HABIT_ICONS). Each becomes gui/tag_icons/<name>.svg, drawn in `currentColor`, which the
window swaps for the tag's colour. Run it again after the web's icon lists change:

    python scripts/copy_tag_icons.py ../curodav-webapp/webapp/src
"""
import ast
import re
import shutil
import sys
from pathlib import Path

web = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "curodav-webapp/webapp/src")
out = Path(__file__).resolve().parents[1] / "src/curo_desktop/gui/tag_icons"


def literal(path: Path, name: str):
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        target = node.target if isinstance(node, ast.AnnAssign) else node.targets[0] if isinstance(node, ast.Assign) else None
        if getattr(target, "id", "") == name:
            return ast.literal_eval(node.value)
    raise SystemExit(f"{name} not found in {path}")


groups = literal(web / "routers/labels.py", "ICON_GROUPS")
habit = literal(web / "habit_view.py", "HABIT_ICONS")
names = list(dict.fromkeys([n for g in groups.values() for n in g] + list(habit) + ["tag"]))


def symbols(text: str, prefix: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in re.finditer(r'<symbol id="' + prefix + r'([a-z0-9-]+)"[^>]*>(.*?)</symbol>', text, re.S)}


sprite = symbols((web / "templates/_icons_sprite.html").read_text(encoding="utf-8"), "icon-")
library = symbols((web / "static/icons/lucide-library.svg").read_text(encoding="utf-8"), "")
if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True)
missing = []
for name in names:
    body = sprite.get(name) or library.get(name)
    if body is None:
        missing.append(name)
        continue
    body = " ".join(body.split())
    (out / f"{name}.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{body}</svg>\n', encoding="utf-8")
shutil.copy(web / "static/icons/LICENSE-lucide.txt", out / "LICENSE-lucide.txt")
print(f"{len(names) - len(missing)} icons copied to {out}" + (f"; not found: {', '.join(missing)}" if missing else ""))
