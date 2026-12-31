"""Turn a file into sections, then into passages.

A section is a natural part of the file: a heading, a tab, a page, a slide, five minutes of talk. Cutting along these
lines beats cutting every N characters: a passage keeps one subject, and a citation can say "page 4" or "tab Prices".
Nothing is shortened or dropped: what a parser leaves out can never be found, and nobody notices.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import PurePath

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
SMALL_SECTION = 600  # shorter text sections join the one before them
ROW_MAX = 50_000
TALK_MINUTES = 5
PASSAGE = 1400  # characters
SEARCHED = 80  # passages of one tab that go into search; the rest of the tab stays readable and countable


class Unreadable(ValueError):
    """The file has nothing this parser can read. The message is shown in `ragbase status`."""


@dataclass
class Section:
    title: str
    text: str
    kind: str  # text | sheet | page | slide | talk
    header: str = ""  # column names, for sheets


@dataclass
class Passage:
    section: str
    body: str
    header: str
    kind: str
    tail: bool = False  # far end of a very long tab: kept, but not searched


# ---------------------------------------------------------------- text with headings


def headings(text: str) -> list[Section]:
    raw: list[tuple[str, list[str]]] = [("", [])]
    path: list[tuple[int, str]] = []
    fenced = False
    for line in text.split("\n"):
        fenced ^= line.lstrip().startswith("```")
        m = None if fenced else HEADING.match(line)
        if m:
            level = len(m[1])
            path = [h for h in path if h[0] < level] + [(level, m[2].strip()[:160])]
            raw.append((" › ".join(name for _, name in path), []))
        raw[-1][1].append(line)
    out: list[Section] = []
    for title, lines in raw:
        body = "\n".join(lines).strip()
        if not body:
            continue
        small = out and (len(out[-1].text) < SMALL_SECTION or len(body) < 80)
        if small and len(out[-1].text) + len(body) < 3 * SMALL_SECTION:
            out[-1].text += "\n\n" + body
            out[-1].title = out[-1].title or title
        else:
            out.append(Section(title, body, "text"))
    return out


# ---------------------------------------------------------------- tables


def cell(v: object) -> str:
    match v:
        case None:
            return ""
        case bool():
            return "TRUE" if v else "FALSE"
        case float():
            return str(int(v)) if v.is_integer() and abs(v) < 1e15 else f"{v:.10g}"
        case datetime():
            return v.strftime("%Y-%m-%d") if v.time() == time(0) else v.strftime("%Y-%m-%d %H:%M")
        case date():
            return v.strftime("%Y-%m-%d")
    # " | " separates cells in the stored text, so it must not occur inside one
    return re.sub(r"\s+", " ", re.sub(r"\s*\n\s*", " / ", str(v).strip()).replace("|", "¦"))


def header_row(rows: list[list[str]]) -> int:
    """Which of the first rows holds the column names: the one with the most short, non-numeric cells."""
    best, score = 0, 0.0
    for i, r in enumerate(rows[:12]):
        names = sum(1.0 for c in r if c and len(c) < 60 and not re.fullmatch(r"[\d.,%/: -]+", c))
        if names - i * 0.3 > score:
            best, score = i, names - i * 0.3
    return best


def grid(title: str, rows: list[list[object]]) -> Section | None:
    cells = [[cell(v) for v in r] for r in rows[:ROW_MAX]]
    cells = [r for r in cells if any(r)]
    if not cells:
        return None
    width = max(max(n for n, c in enumerate(r) if c) for r in cells) + 1
    first = min(min(n for n, c in enumerate(r) if c) for r in cells)
    cells = [(r + [""] * width)[first:width] for r in cells]
    head = cells[header_row(cells)] if len(cells) > 1 else []
    return Section(title, "\n".join(" | ".join(r) for r in cells), "sheet", " | ".join(head))


def _xlsx(data: bytes) -> list[Section]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        ws.reset_dimensions()  # the size written in the file is often wrong
        rows: list[list[object]] = []
        empty = 0
        for r in ws.iter_rows(values_only=True):
            if any(v not in (None, "") for v in r):
                rows.append(list(r))
                empty = 0
            else:
                empty += 1
            if len(rows) >= ROW_MAX or empty > 3000:
                break
        if s := grid(ws.title.strip(), rows):
            out.append(s)
    wb.close()
    return out


def _csv(data: bytes) -> list[Section]:
    text = data.decode("utf-8-sig", "replace")
    try:
        dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(text[:4000], ",;\t|")
    except csv.Error:
        dialect = csv.excel
    s = grid("", [list(r) for r in csv.reader(io.StringIO(text), dialect)])
    return [s] if s else []


# ---------------------------------------------------------------- office files, PDF, transcripts


def _docx(data: bytes) -> list[Section]:
    import docx
    from docx.table import Table

    out: list[str] = []
    for block in docx.Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            rows = [[cell(c.text) for c in r.cells] for r in block.rows]
            out += ["", *(" | ".join(r) for r in rows if any(r)), ""]
            continue
        text = block.text.strip()
        if not text:
            continue
        style = (block.style.name or "") if block.style else ""
        level = re.match(r"Heading (\d)", style)
        mark = "#" * min(6, int(level[1])) + " " if level else "# " if style == "Title" else ""
        bullet = "- " if style.startswith("List") else ""
        out.append(f"{mark or bullet}{text}")
    return headings("\n".join(out))


def _pptx(data: bytes) -> list[Section]:
    from pptx import Presentation

    out = []
    for n, slide in enumerate(Presentation(io.BytesIO(data)).slides, 1):
        lines: list[str] = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                lines.append(shape.text_frame.text.strip())  # type: ignore[attr-defined]
            if getattr(shape, "has_table", False):
                lines += [" | ".join(cell(c.text) for c in r.cells) for r in shape.table.rows]  # type: ignore[attr-defined]
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            lines.append(f"Speaker notes: {notes}" if notes else "")
        if body := "\n".join(x for x in lines if x):
            out.append(Section(f"slide {n}", body, "slide"))
    return out


def _pdf(data: bytes) -> list[Section]:
    from pypdf import PdfReader

    out = []
    pages = PdfReader(io.BytesIO(data)).pages
    for n, page in enumerate(pages, 1):
        text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]{3,}", "  ", page.extract_text() or "")).strip()
        if len(text) > 20:
            out.append(Section(f"page {n}", text, "page"))
    if not out:
        raise Unreadable(f"PDF with {len(pages)} pages and no text, probably a scan: needs OCR")
    return out


STAMP = re.compile(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[.,]\d{1,3}\s+-->")


def _captions(data: bytes) -> list[Section]:
    """.vtt and .srt from meeting tools."""
    parts: dict[int, list[str]] = {}
    minute = 0
    for line in data.decode("utf-8-sig", "replace").splitlines():
        line = line.strip()
        if m := STAMP.match(line):
            minute = int(m[1] or 0) * 60 + int(m[2])
        elif line and not line.isdigit() and line != "WEBVTT" and not line.startswith("NOTE"):
            text = re.sub(r"<v ([^>]+)>", r"\1: ", line)
            parts.setdefault(minute // TALK_MINUTES * TALK_MINUTES, []).append(re.sub(r"<[^>]+>", "", text))
    return [Section(f"minute {m}", "\n".join(t), "talk") for m, t in sorted(parts.items())]


def _text(data: bytes) -> list[Section]:
    return headings(data.decode("utf-8-sig", "replace").replace("\r\n", "\n"))


# Add a file type here: suffix → function from bytes to sections. See .claude/skills/add-file-type.
PARSERS: dict[str, Callable[[bytes], list[Section]]] = {
    ".md": _text,
    ".txt": _text,
    ".csv": _csv,
    ".tsv": _csv,
    ".xlsx": _xlsx,
    ".docx": _docx,
    ".pptx": _pptx,
    ".pdf": _pdf,
    ".vtt": _captions,
    ".srt": _captions,
}


def supported(name: str) -> bool:
    return PurePath(name).suffix.lower() in PARSERS


def parse(name: str, data: bytes) -> list[Section]:
    parser = PARSERS.get(PurePath(name).suffix.lower())
    if not parser:
        raise Unreadable(f"no parser for {PurePath(name).suffix or 'files without a suffix'}")
    try:
        sections = parser(data)
    except (zipfile.BadZipFile, KeyError) as e:
        raise Unreadable(f"damaged file: {e}") from e
    if not sections:
        raise Unreadable("empty file")
    for s in sections:  # Postgres rejects NUL, which PDFs often contain
        s.title, s.text, s.header = (x.replace("\x00", "") for x in (s.title, s.text, s.header))
    return sections


# ---------------------------------------------------------------- sections → passages


def pieces(text: str, size: int = PASSAGE) -> list[str]:
    """Cut at line ends; a very long line is cut at the end of a sentence."""
    out: list[str] = []
    cur = ""
    for line in text.split("\n"):
        while len(line) > size * 1.6:
            cut = max(line.rfind(x, size // 2, size) for x in (". ", "? ", "! ", "; ", "。", ", ", " "))
            cut = cut + 1 if cut > 0 else size
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:cut])
            line = line[cut:]
        if cur and len(cur) + len(line) > size:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    if cur.strip():
        out.append(cur)
    return [p for p in out if p.strip()]


def rows_together(text: str, size: int = PASSAGE) -> list[str]:
    """Tables are cut only between rows, however long a row is, so counting rows stays exact."""
    out: list[str] = []
    cur = ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) > size:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    return [*out, cur] if cur else out


def passages(sections: list[Section]) -> list[Passage]:
    return [
        Passage(s.title, body, s.header, s.kind, tail=s.kind == "sheet" and n >= SEARCHED)
        for s in sections
        for n, body in enumerate((rows_together if s.kind == "sheet" else pieces)(s.text))
    ]
