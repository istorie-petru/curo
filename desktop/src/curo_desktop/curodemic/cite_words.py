"""The few words citations print (no., ed., edited by, months), in English or Romanian: a small stand-in for the server's i18n
that citation_formats.py (shared with the server) asks. The Romanian words are the server's own (citations-ro.json)."""

from __future__ import annotations

import json
from pathlib import Path

MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
    "ro": ("ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie"),
}
LANG = {"value": "en"}
_RO: dict | None = None


def output(_feature: str) -> str:
    return LANG["value"]


def translate(text: str, lang: str | None = None) -> str:
    global _RO
    if (lang or LANG["value"]) != "ro" or not text:
        return text
    if _RO is None:
        try:
            _RO = json.loads((Path(__file__).with_name("citations-ro.json")).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _RO = {}
    value = _RO.get(text)
    if isinstance(value, list):
        value = value[0]
    return value or text
