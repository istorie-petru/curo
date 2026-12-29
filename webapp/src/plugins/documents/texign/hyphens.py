"""Soft hyphens for the paper preview, at the places TeX may hyphenate a word, so that its lines break where the printed lines do.

TeX hyphenates readily (\\hyphenpenalty 30 in texign-layout) with babel's patterns, two letters at least before a break and three after
(babel's ro, en and fr). A browser hyphenates Romanian not at all and English with patterns of its own, so its lines ran longer than
the PDF's: the preview (page.document_preview) marks the breaks itself and the paper shows them with `hyphens: manual`. Pyphen carries
the same patterns (LibreOffice's, made from TeX's); without it the preview simply does not hyphenate."""

from __future__ import annotations

import functools
import re

try:
    import pyphen
except ImportError:  # pragma: no cover - the preview then breaks lines between words only
    pyphen = None

DICTIONARIES = {"ro": "ro_RO", "en": "en_US", "fr": "fr"}
SHY = "\u00ad"
WORD = re.compile(r"(?<![&#\w])[^\W\d_]{5,}")  # not an entity's name (&hellip;), words of five letters or more (2 + 3)
TAG = re.compile(r"(<[^>]*>)")
QUIET = re.compile(r"<(/?)(script|style|pre|code|textarea|svg|h[1-6]|header)\b", re.I)  # nothing inside these is text to hyphenate (headings: \raggedsection; the title block)


@functools.lru_cache(maxsize=4)
def _dictionary(lang: str):
    name = DICTIONARIES.get(lang)
    if pyphen is None or not name:
        return None
    return pyphen.Pyphen(lang=name, left=2, right=3)


@functools.lru_cache(maxsize=20000)
def _word(lang: str, word: str) -> str:
    return _dictionary(lang).inserted(word, hyphen=SHY)


def soften(text: str, lang: str) -> str:
    """The HTML `text` with a soft hyphen at each place TeX may break its words (in `lang`), its tags and code left as they are."""
    if _dictionary(lang) is None:
        return text
    out, quiet = [], 0
    for piece in TAG.split(text):
        if piece.startswith("<"):
            m = QUIET.match(piece)
            if m and not piece.endswith("/>"):
                quiet = max(0, quiet + (-1 if m.group(1) else 1))
            out.append(piece)
        elif quiet or not piece.strip():
            out.append(piece)
        else:
            out.append(WORD.sub(lambda w: _word(lang, w.group(0)), piece))
    return "".join(out)
