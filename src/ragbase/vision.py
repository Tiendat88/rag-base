"""Multimodal loading: photos, diagrams and scanned pages become text, once, while loading.

With VISION=on, a model writes down what it sees. From then on an image is an ordinary passage: searchable by meaning,
countable if it holds a table, under the same permissions.

Unlike everything else, the image leaves the machine before anything in it can be masked. Keep identity papers out.
"""

from __future__ import annotations

import io
from pathlib import PurePath

from ragbase import llm, parse
from ragbase.config import settings

IMAGES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
AT_ONCE = 4  # pages in one request
MAX_PAGES = 300
IMAGE_MAX = 7_000_000  # bytes


def enabled() -> bool:
    return settings().vision == "on"


def is_image(name: str) -> bool:
    return PurePath(name).suffix.lower() in IMAGES


def read(name: str, data: bytes) -> list[parse.Section]:
    """Like parse.parse, but also images and the pages of a PDF that hold no text."""
    if enabled() and is_image(name):
        return _image(name, data)
    if enabled() and name.lower().endswith(".pdf"):
        return _pdf(name, data)
    return parse.parse(name, data)


def _image(name: str, data: bytes) -> list[parse.Section]:
    if len(data) > IMAGE_MAX:
        raise parse.Unreadable(
            f"image of {len(data) // 1_000_000} MB: make it smaller than {IMAGE_MAX // 1_000_000} MB"
        )
    text = "\n".join(p.text for p in llm.look(data, IMAGES[PurePath(name).suffix.lower()], 1)).strip()
    if not text:
        raise parse.Unreadable("nothing recognised in this image")
    return [parse.Section("image", text, "page")]


def _pdf(name: str, data: bytes) -> list[parse.Section]:
    from pypdf import PdfReader, PdfWriter

    pages = PdfReader(io.BytesIO(data)).pages
    try:
        have = {s.title: s for s in parse.parse(name, data)}
    except parse.Unreadable:
        have = {}
    blank = [n for n in range(1, len(pages) + 1) if f"page {n}" not in have]
    if len(blank) > MAX_PAGES:
        raise parse.Unreadable(f"{len(blank)} scanned pages, more than {MAX_PAGES}: split the file")
    for i in range(0, len(blank), AT_ONCE):
        some = blank[i : i + AT_ONCE]
        part, out = PdfWriter(), io.BytesIO()
        for n in some:
            part.add_page(pages[n - 1])
        part.write(out)
        for p in llm.look(out.getvalue(), "application/pdf", len(some)):
            if 1 <= p.number <= len(some) and p.text.strip():
                n = some[p.number - 1]
                have[f"page {n}"] = parse.Section(f"page {n}", p.text.replace("\x00", ""), "page")
    if not have:
        raise parse.Unreadable(f"PDF with {len(pages)} pages, nothing recognised on them")
    return sorted(have.values(), key=lambda s: int(s.title.split()[1]))
