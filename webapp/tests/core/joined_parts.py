"""The folders whose parts scripts/build_static_bundle.py joins into one file (JOINED). Rules that read the static files check the
joined file, which holds every part as it is (test_script_bundles_are_current keeps it current), so they skip the parts."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "build_static_bundle.py"
_spec = importlib.util.spec_from_file_location("build_static_bundle_joined", _SCRIPT)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

FOLDERS = tuple(folder + "/" for folder in _module.JOINED.values())


def is_part(rel: str) -> bool:
    """True for a part of a joined file, `rel` relative to src/static."""
    return rel.startswith(FOLDERS)
