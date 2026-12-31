"""What code can check in an answer without another model call: that the sources exist, and that the numbers do."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable

NUMBER = re.compile(r"\d[\d.,/:-]*\d|\d")
# [D3], [D3 page 4], [D1, D2], also with brackets in the note: [D1 tab [2026] Prices]
CITATION = re.compile(r"\[(D\d+)((?:[^\]\[\n]|\[[^\]\[\n]*\])*)\]")


def _same(n: str) -> str:
    """1.200.000, 1,200,000 and 1200000 are one number; so are 3,5 and 3.5."""
    n = re.sub(r"[.,](?=\d{3}(?:\D|$))", "", n).replace(",", ".").strip("./:-")
    return n.rstrip("0").rstrip(".") if "." in n and n.count(".") == 1 else n


def _parts(n: str) -> list[str]:
    return [x for x in re.split(r"[/:-]", n) if x]


def unsupported_numbers(answer: str, read: Iterable[str]) -> list[str]:
    """Numbers of two or more digits in the answer that occur nowhere in what the model has read."""
    body = CITATION.sub(" ", answer)
    body = re.sub(r"(?m)^\s*(?:#+\s*)?\d+[.)]\s", " ", body)  # list numbering
    known: set[str] = set()
    for text in read:
        for n in NUMBER.findall(text):
            known.add(_same(n))
            known.update(_same(x) for x in _parts(n))
    out = []
    for n in dict.fromkeys(NUMBER.findall(body)):
        if len(re.sub(r"\D", "", n)) < 2 or _same(n) in known:
            continue
        # A date written another way: 31/05/2026 against 2026-05-31
        if len(_parts(n)) > 1 and all(_same(x) in known or _same(x.lstrip("0") or "0") in known for x in _parts(n)):
            continue
        out.append(n)
    return out


def cited(answer: str, known: Collection[str]) -> tuple[list[str], list[str]]:
    """→ source IDs in order of appearance, and IDs that were never given to the model."""
    ids = list(dict.fromkeys(i for m in CITATION.finditer(answer) for i in re.findall(r"\bD\d+", m[0])))
    return [i for i in ids if i in known], [i for i in ids if i not in known]
