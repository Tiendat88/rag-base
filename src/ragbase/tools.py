"""The read-only tools, written once and used twice: by our own agent and by the MCP server.

Each returns text for a model to read. Documents are named by short IDs (D1, D2…) that `Notebook` hands out; real links
never pass through the model, so it cannot mistype or invent one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ragbase import graph, mask, search, table
from ragbase.access import Viewer
from ragbase.search import Hit

NOTHING = "Nothing found in the documents this person may read."
UNKNOWN = "No source with that ID. Use an ID from an earlier result."

_text: dict[str, Any] = {"type": "string"}

SPECS: list[dict[str, Any]] = [
    {
        "name": "search",
        "description": "Search the content of all documents this person may read. Returns the best passages with their source IDs. "
        "Use when the material so far does not answer the question, with other words than before.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {**_text, "description": "a question or key terms, one subject per call"}},
            "required": ["query"],
        },
    },
    {
        "name": "read_document",
        "description": "Read a document by source ID. Long documents come in parts: choose a section from the list of sections, "
        "continue with start, or give find to get only the lines holding all those words.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": {**_text, "description": "for example D2"},
                "section": {**_text, "description": "heading, tab, page or minute as listed"},
                "start": {"type": "integer", "description": "passage number to start from"},
                "find": {**_text, "description": "words that must all be in the line"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "query_table",
        "description": "Count, filter, group and add up over EVERY row of a table (spreadsheets, and tables inside documents). Use for how many, list all, totals, per person or per month. "
        "Call with only the source first to see tabs and column names. If a filter matches nothing, the result lists the values that do occur.",
        "input_schema": {
            "type": "object",
            "properties": {
                "source": _text,
                "tab": {**_text, "description": "needed when the file has several tabs"},
                "where": {
                    "type": "array",
                    "description": "conditions; a row must meet all of them",
                    "items": {
                        "type": "object",
                        "properties": {
                            "column": _text,
                            "op": {"type": "string", "enum": list(table.OPS)},
                            "value": {**_text, "description": "text, number or date as YYYY-MM-DD"},
                        },
                        "required": ["column", "op"],
                    },
                },
                "group_by": {**_text, "description": "column to count by"},
                "columns": {
                    "type": "array",
                    "items": _text,
                    "description": "columns to list; numeric ones are also added up",
                },
                "limit": {
                    "type": "integer",
                    "description": f"rows to list, {table.ROWS} by default, {table.MAX_ROWS} at most",
                },
            },
            "required": ["source"],
        },
    },
    {
        "name": "find_files",
        "description": "Find documents by file name, folder and summary. Use when the person wants the file itself, or names a customer, project or product.",
        "input_schema": {"type": "object", "properties": {"query": _text}, "required": ["query"]},
    },
    {
        "name": "browse",
        "description": "List a folder: its subfolders with file counts, and its files. Use for what is in a folder or how many files it has.",
        "input_schema": {
            "type": "object",
            "properties": {"folder": {**_text, "description": "folder name or path; empty for the top"}},
            "required": [],
        },
    },
]

# Only offered with GRAPH=on: a tool that never finds anything costs a round each time it is tried
RELATED: dict[str, Any] = {
    "name": "related",
    "description": "Follow connections between people, customers, products, teams and rules across all documents. Returns "
    "stated facts with their sources. Use when the answer needs a chain (who supplies the part that order needs?) or everything known about one name.",
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {**_text, "description": "one name, as the documents write it"},
            "steps": {"type": "integer", "description": "how far to follow, 1 by default, 3 at most"},
        },
        "required": ["name"],
    },
}


def specs() -> list[dict[str, Any]]:
    return [*SPECS, RELATED] if graph.enabled() else SPECS


@dataclass(frozen=True)
class Source:
    key: str
    doc_id: str
    title: str
    path: str
    url: str
    modified: str


class Notebook:
    """The IDs given out and the text shown during one question."""

    def __init__(self, viewer: Viewer):
        self.viewer = viewer
        self.sources: dict[str, Source] = {}
        self.read: list[str] = []
        self._keys: dict[str, str] = {}

    def key(self, doc_id: str, title: str, path: str, url: str, modified: str) -> str:
        if doc_id not in self._keys:
            k = f"D{len(self._keys) + 1}"
            self._keys[doc_id] = k
            self.sources[k] = Source(k, doc_id, title, path, url, modified)
        return self._keys[doc_id]

    def _doc(self, source: str) -> str | None:
        s = self.sources.get(source.strip("[] ").split(" ")[0].upper())
        return s.doc_id if s else None

    def _head(self, h: Hit | search.Page) -> str:
        return (
            f"[{self.key(h.doc_id, h.title, h.path, h.url, h.modified)}] {h.path} · updated {h.modified or 'unknown'}"
        )

    def _passage(self, h: Hit) -> str:
        columns = f"\nColumns: {h.header}" if h.header and h.header not in h.body else ""
        return f"{self._head(h)}\nSection: {h.section or '(start)'} · passage {h.ord}{columns}\n{h.body}"

    def _files(self, rows: list[dict[str, Any]]) -> str:
        return "\n".join(
            f"[{self.key(r['id'], r['title'], r['path'], r['url'], r['modified'])}] {r['path']} · updated {r['modified']} · {r['card'][:200]}"
            for r in rows
        )

    # ------------------------------------------------------------ the tools

    def search(self, query: str, limit: int = 8) -> str:
        return "\n---\n".join(self._passage(h) for h in search.search(self.viewer, query, limit)) or NOTHING

    def read_document(self, source: str, section: str = "", start: int = 0, find: str = "") -> str:
        doc_id = self._doc(source)
        if not doc_id:
            return UNKNOWN
        return self.page(doc_id, section, start, find)

    def page(self, doc_id: str, section: str = "", start: int = 0, find: str = "", max_chars: int = 16_000) -> str:
        p = search.read(self.viewer, doc_id, section, start, max_chars, find)
        if not p:
            return UNKNOWN
        out = [self._head(p), p.card]
        if len(p.toc) > 1:
            shown = "; ".join(f"{t or '(start)'} (passage {o}, {n} characters)" for t, o, n in p.toc[:80])
            out.append(f"Sections: {shown}{f'; and {len(p.toc) - 80} more' if len(p.toc) > 80 else ''}")
        last = None
        for h in p.parts:
            if h.section != last:
                out.append(
                    f"\n== {h.section or '(start)'} ==" + (f" columns: {h.header}" if h.header and h.ord else "")
                )
                last = h.section
            out.append(h.body)
        if find:
            out.append(f"({p.found} lines hold these words.)")
        elif not p.parts:
            out.append("(Nothing here. Choose a section from the list.)")
        if p.more >= 0:
            out.append(f"(More: continue with start={p.more}, choose a section, or use find.)")
        return "\n".join(x for x in out if x)

    def query_table(
        self,
        source: str,
        tab: str = "",
        where: list[dict[str, Any]] | None = None,
        group_by: str = "",
        columns: list[str] | None = None,
        limit: int = table.ROWS,
    ) -> str:
        doc_id = self._doc(source)
        text = table.run(self.viewer, doc_id, tab, where, group_by, columns, limit) if doc_id else None
        return f"[{source.strip('[] ')}] {text}" if text else UNKNOWN

    def find_files(self, query: str) -> str:
        return self._files(search.find_files(self.viewer, query)) or "No file matches by name, folder or summary."

    def browse(self, folder: str = "") -> str:
        found = search.browse(self.viewer, folder)
        if not found:
            return f"No folder named “{folder}” that this person may see."
        path, folders, files = found
        out = [f"Folder: {path or '(top)'} · {len(folders)} subfolders, {len(files)} files directly inside"]
        out += [f"- {name}/ ({n} files)" for name, n in list(folders.items())[:200]]
        return "\n".join([*out, self._files(files[:100])]).strip()

    def related(self, name: str, steps: int = 1) -> str:
        found, facts = graph.around(self.viewer, name, steps)
        if not found:
            return f"No connections noted for “{name}”. Use search instead."
        out = ["Found: " + "; ".join(f"{e['name']} ({e['kind'] or 'thing'}, {e['docs']} documents)" for e in found)]
        out += [
            f"- {mask.hide_text(r['fact'])} [{self.key(r['id'], r['title'], r['path'], r['url'], r['modified'])}]"
            for r in facts
        ]
        return "\n".join([*out, "These are notes. Read the document before you state a rule or a number."])

    def call(self, name: str, args: dict[str, Any]) -> tuple[str, bool]:
        """→ text, and whether it is an error. Errors go back to the model, which can try another way."""
        spec = next((t for t in specs() if t["name"] == name), None)
        if not spec:
            return f"There is no tool {name}.", True
        schema = spec["input_schema"]
        if problem := _invalid(args, schema):
            return problem, True
        text = getattr(self, name)(**args)
        self.read.append(text)
        return text, False


_TYPES: dict[str, type] = {"string": str, "integer": int, "array": list, "object": dict}


def _invalid(args: Any, schema: dict[str, Any]) -> str:
    """Model output is input like any other: check it before it becomes keyword arguments."""
    if not isinstance(args, dict):
        return "Arguments must be an object."
    if missing := [k for k in schema["required"] if k not in args]:
        return f"Missing: {', '.join(missing)}"
    for k, v in args.items():
        want = schema["properties"].get(k)
        if not want:
            return f"Unknown argument: {k}"
        if not isinstance(v, _TYPES[want["type"]]):
            return f"{k} must be of type {want['type']}"
        items: list[Any] = v if isinstance(v, list) else []
        if items and not all(isinstance(x, _TYPES[want["items"]["type"]]) for x in items):
            return f"{k} must hold items of type {want['items']['type']}"
    return ""
