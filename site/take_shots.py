#!/usr/bin/env python3
"""Take every screenshot the website and the README use, from a running preview, in light and dark mode.

The preview's data is made up (seed_preview*.py), so no real person's data can end up in a picture. Start one, then run this:

    cd webapp && ./run.sh preview                                  # prints its address, usually http://127.0.0.1:8310
    uv run --with playwright python ../site/take_shots.py http://127.0.0.1:8310

The first run may need `uv run --with playwright playwright install chromium`; CHROMIUM=/path/to/chrome uses a browser you
already have. Shots are written as WebP into site/static/shots (all of them) and docs/images (the ones the README shows):
desktop shots at 1440×900 taken at scale 2 and saved 1440 wide, phone shots saved 780 wide. Dark copies are `<name>-dark.webp`.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SITE_SHOTS = ROOT / "site" / "static" / "shots"
README_SHOTS = ROOT / "docs" / "images"


# name, address, phone?, in the README?, what to do before the picture
SHOTS = [
    ("home", "/", False, True, None),
    ("calendar", "/calendar/week", False, True, None),
    ("tasks", "/tasks", False, True, None),
    ("academic", "/academic", False, True, None),
    ("tracker", "/curotrack", False, True, None),
    ("feeds", "/curocast", False, False, None),
    ("money-insights", "/finance/insights", False, False, None),
    ("phone-home", "/", True, True, None),
    ("phone-tasks", "/tasks", True, True, None),
]


def save(png: bytes, width: int, *targets: Path) -> None:
    picture = Image.open(io.BytesIO(png)).convert("RGB")
    picture = picture.resize((width, round(picture.height * width / picture.width)), Image.LANCZOS)
    for target in targets:
        picture.save(target, "WEBP", quality=88, method=6)


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    base = sys.argv[1].rstrip("/")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        for scheme in ("light", "dark"):
            suffix = "" if scheme == "light" else "-dark"
            for name, address, phone, readme, before in SHOTS:
                size = {"width": 390, "height": 844} if phone else {"width": 1440, "height": 900}
                context = browser.new_context(viewport=size, device_scale_factor=2, color_scheme=scheme, is_mobile=phone, has_touch=phone)
                page = context.new_page()
                page.goto(base + address, wait_until="networkidle")
                if before:
                    try:
                        before(page)
                        page.wait_for_load_state("networkidle")
                    except Exception as error:  # the picture is still worth having without the extra step
                        print(f"  {name}: could not prepare ({error.__class__.__name__})")
                page.wait_for_timeout(700)
                targets = [SITE_SHOTS / f"{name}{suffix}.webp"] + ([README_SHOTS / f"{name}{suffix}.webp"] if readme else [])
                save(page.screenshot(), 780 if phone else 1440, *targets)
                context.close()
                print(f"{name}{suffix}: {', '.join(str(t.relative_to(ROOT)) for t in targets)}")
        browser.close()


if __name__ == "__main__":
    main()
