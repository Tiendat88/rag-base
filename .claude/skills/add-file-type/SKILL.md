---
name: add-file-type
description: Read a new kind of file, such as EPUB, RTF, e-mail, images, scanned PDFs (OCR), audio or video, or improve how an existing type is read. Use when `ragbase status` says "no parser", "needs OCR", or when text or tables from a file come out wrong.
---

# Add a file type

A parser is a function from bytes to a list of `Section`, registered in `PARSERS` in `src/ragbase/parse.py`.

```python
def _rst(data: bytes) -> list[Section]:
    text = data.decode("utf-8", "replace")
    return headings(re.sub(r"(?m)^(.+)\n={3,}$", r"# \1", text))  # their headings → Markdown headings

PARSERS = {..., ".rst": _rst}
```

## Rules

- **Cut where the file cuts.** A section is a heading, page, slide, tab, chapter, or some minutes of talk. Its title is
  shown in the citation, so it has to lead a reader to the place: "page 4", not "chunk 12".
- **Leave nothing out quietly.** What a parser drops can never be found, and nobody notices. If there is nothing to read,
  raise `Unreadable` with a reason a person understands; `ragbase status` shows it.
- **Text with headings** goes through `headings()`, with `#` for each level.
- **Tables:** a file that is a table goes through `grid()`, one section per tab, each with its own title. A table inside a
  text is written as lines with ` | ` between the cells, column names first; `query_table` finds and counts it there.
  Pass cells through `cell()`, which keeps a `|` in the content from moving the columns. `_docx` does this; `_html` shows
  the way for large tables that should be sections of their own.
- Imports of heavy libraries go inside the function. Check the licence: this repository is Apache-2.0, and some PDF
  libraries are AGPL.

## Scanned PDFs, images, audio

These need a model, so they cost time or money. Ask first, and test five real files before all of them.

- Scans and images: Claude reads PDFs and images directly. Put the call into `llm.py`, ask for the text page by page as
  it stands, and call it from `_pdf` only for pages without text. A local OCR engine is the free way.
- Audio and video: transcribe outside into `.vtt` or `.srt`, which are already supported with minutes as sections.
- **Mind the order:** `sync.load_one` masks after parsing. Sending a scan to a model means sending it unmasked. Tell the
  person, and leave out folders with identity papers.

## Test

1. A small file built in the test, as in `tests/test_text.py`. Compare text in and text out.
2. Three real files: print the sections and read them next to the original.

```bash
uv run python -c "from pathlib import Path; from ragbase import parse; p = Path('FILE'); [print('==', s.title, '|', s.kind, len(s.text)) or print(s.text[:400]) for s in parse.parse(p.name, p.read_bytes())]"
```

3. Load it and try what the assistant will see: `uv run ragbase tool find_files '{"query": "NAME"}'` gives the
   `document_id`, then `uv run ragbase tool query_table '{"source": "ID"}'`.
4. Put invented test files into the test itself, not into `samples/`: one more sample changes the results of others.
5. Changed an existing parser? Stored documents keep the old text, because their `version` is the same. Ask, then
   `uv run ragbase reindex`, or change the files.
