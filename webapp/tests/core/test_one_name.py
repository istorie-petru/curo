"""One name everywhere (laws L5.2, L5.3): the phone apps open `curo://` links, and no text a person reads says Curodav except where
L5.3 keeps it."""

from __future__ import annotations

import json
import re
from pathlib import Path

WEBAPP = Path(__file__).resolve().parents[2]
ROOT = WEBAPP.parent
# L5.3: the only texts that may still say Curodav. The import reads Curodav's data; the phone apps' token names mark which app a
# token is for (a token made before Curo keeps its name).
KEPT = {
    "Curodav Mini",
    "Curodav Captures",
    "Waiting: they were left off by the import from Curodav, whose own backups keep the files the two share. A first snapshot reads and writes every file",
}


def test_every_phone_app_opens_curo_links_and_the_server_writes_them():
    manifests = sorted((ROOT / "android").glob("apps/*/src/main/AndroidManifest.xml"))
    if not manifests:  # a checkout of the server alone
        return
    for path in manifests:
        schemes = set(re.findall(r'android:scheme="([^"]+)"', path.read_text(encoding="utf-8")))
        assert schemes and all(s == "curo" or s.startswith("curo-") for s in schemes), (path, schemes)
    pairing = (WEBAPP / "src" / "routers" / "settings_api_access.py").read_text(encoding="utf-8")
    assert set(re.findall(r'(\w+)://pair', pairing)) == {"curo"}


def test_no_text_a_person_reads_says_curodav_but_the_kept_ones():
    said = set()
    for path in (WEBAPP / "src" / "i18n" / "ro").glob("*.json"):  # every English text of the interface is a key here
        said |= {k for k in json.loads(path.read_text(encoding="utf-8")) if "curodav" in k.casefold()}
    assert said <= KEPT, sorted(said - KEPT)
