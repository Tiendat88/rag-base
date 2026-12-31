"""Words for keyword search: accents removed, plus every pair of neighbouring words.

The pairs matter most in languages that write one word as two syllables (Vietnamese «báo giá» → "bao_gia"), but they
also make "sick leave" rarer, and so stronger, than "sick" and "leave" apart.
"""

from __future__ import annotations

import re
import unicodedata

LONGEST = 40


def fold(s: str) -> str:
    """Lower case, no accents, only letters and digits of any script, single spaces."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[\W_]+", " ", s).strip()


def terms(text: str) -> list[str]:
    w = fold(text).split()
    single = [x for x in w if (len(x) > 1 or not x.isascii()) and len(x) < LONGEST]
    pairs = [f"{a}_{b}" for a, b in zip(w, w[1:], strict=False) if len(a) + len(b) < 60]
    return single + pairs


def spellings(term: str) -> list[str]:
    """The same word written together or apart: "popup" and "pop up". Most splits are nonsense; the caller keeps only
    those that really occur in the store."""
    if "_" in term:
        return [term.replace("_", "")]
    if len(term) >= 5 and term.isalpha():
        return [f"{term[:i]}_{term[i:]}" for i in range(2, len(term) - 1)]
    return []
