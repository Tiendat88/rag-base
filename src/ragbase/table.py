"""Counting and filtering whole tables.

"How many orders are late?" is not a search question: the answer needs every row, and a model that has read 20 rows
will still give a number. Here the model picks the tab, columns and conditions, and code does the counting.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from ragbase import parse, search
from ragbase.access import Viewer
from ragbase.words import fold

ROWS, MAX_ROWS = 20, 200
OPS = ("is", "is_not", "contains", "not_contains", "empty", "not_empty", "gte", "lte")


class Unclear(ValueError):
    """Wrong tab, column or operator. The message lists what exists, so the model can call again."""


@dataclass
class Table:
    tab: str
    columns: list[str]
    rows: list[list[str]]


def build(tab: str, bodies: list[str]) -> Table:
    grid = [line.split(" | ") for line in "\n".join(bodies).split("\n")]
    at = parse.header_row(grid) if len(grid) > 1 else 0
    names: list[str] = []
    for n, c in enumerate(grid[at]):
        name = c or f"column {n + 1}"
        names.append(f"{name} ({n + 1})" if name in names else name)
    return Table(tab, names, [(r + [""] * len(names))[: len(names)] for r in grid[at + 1 :]])


def _pick(name: str, among: list[str], what: str) -> int:
    want = fold(name)
    same = [n for n, x in enumerate(among) if fold(x) == want]
    near = same or [n for n, x in enumerate(among) if want and want in fold(x)]
    if len(near) == 1 or same:
        return near[0]
    listed = "; ".join(among[n] for n in near) if near else "; ".join(among)
    raise Unclear(f"{'Several' if near else 'No'} {what} match “{name}”. There is: {listed}")


def order(text: str) -> tuple[str, float] | None:
    """Something that can be compared: a date (2026-05-31 or 31/05/2026) or a number, with thousands separators."""
    text = text.strip()
    if m := re.match(r"(\d{4})-(\d{2})-(\d{2})\b", text):
        y, mo, d = int(m[1]), int(m[2]), int(m[3])
    elif m := re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})\b", text):
        y, mo, d = int(m[3]), int(m[2]), int(m[1])
    else:
        n = re.sub(r"^[^\d-]+|[^\d]+$", "", text)
        if not re.fullmatch(r"-?\d+(?:[.,]\d+)*", n):
            return None
        if re.fullmatch(r"-?[1-9]\d{0,2}(?:[.,]\d{3})+(?:[.,]\d{1,2})?", n):
            n = re.sub(r"[.,](?=\d{3}(?:\D|$))", "", n)
        n = n.replace(",", ".")
        return ("number", float(n)) if n.count(".") <= 1 else None
    try:
        return "date", date(y, mo, d).toordinal()
    except ValueError:
        return None


def _test(op: str, value: str) -> Callable[[str], bool]:
    want, level = fold(value), order(value)
    if op in ("gte", "lte"):
        if not level:
            raise Unclear(f"“{value}” is neither a number nor a date (YYYY-MM-DD), so it cannot be compared")

        def compare(c: str) -> bool:
            have = order(c)
            return bool(have and have[0] == level[0] and (have[1] >= level[1] if op == "gte" else have[1] <= level[1]))

        return compare
    if op in ("is", "is_not", "contains", "not_contains") and not want:
        raise Unclear("this condition needs a value; use op `empty` to find empty cells")
    tests: dict[str, Callable[[str], bool]] = {
        "is": lambda c: fold(c) == want,
        "is_not": lambda c: fold(c) != want,
        "contains": lambda c: want in fold(c),
        "not_contains": lambda c: want not in fold(c),
        "empty": lambda c: not c.strip(),
        "not_empty": lambda c: bool(c.strip()),
    }
    if op not in tests:
        raise Unclear(f"no operator “{op}”. There is: {', '.join(OPS)}")
    return tests[op]


def _listed(values: list[str], limit: int) -> str:
    found = Counter(v or "(empty)" for v in values).most_common()
    more = f"; … and {len(found) - limit} more values" if len(found) > limit else ""
    return "; ".join(f"{v[:200]}: {n}" for v, n in found[:limit]) + more


def ask(t: Table, where: list[dict[str, Any]], group_by: str, columns: list[str], limit: int) -> str:
    """The first line always says how many rows were counted and how they were filtered."""
    rows, said, used = t.rows, [], []
    for w in where:
        n = _pick(str(w.get("column", "")), t.columns, "column")
        op, value = str(w.get("op") or "is"), str(w.get("value") or "")
        ok = _test(op, value)
        rows = [r for r in rows if ok(r[n])]
        said.append(f"“{t.columns[n]}” {op} {f'“{value}”' if op not in ('empty', 'not_empty') else ''}".strip())
        used.append(n)
    filters = "filtered by " + " and ".join(said) if said else "no filter"
    out = [f"Table “{t.tab or 'sheet'}”: {len(t.rows)} rows under the header; {filters}; {len(rows)} rows match."]
    if not (where or group_by or columns):
        out.append("Columns: " + "; ".join(t.columns))
    if where and not rows:
        out += [
            f"Values that occur in “{t.columns[n]}”: {_listed([r[n] for r in t.rows], 15)}" for n in dict.fromkeys(used)
        ]
    if group_by:
        n = _pick(group_by, t.columns, "column")
        out.append(f"Count by “{t.columns[n]}”: {_listed([r[n] for r in rows], 80)}")
        for m, name in enumerate(t.columns):
            if fold(name) in {fold(c) for c in columns}:
                totals: dict[str, float] = {}
                for r in rows:
                    if (x := order(r[m])) and x[0] == "number":
                        totals[r[n] or "(empty)"] = totals.get(r[n] or "(empty)", 0) + x[1]
                if totals:
                    out.append(
                        f"Sum of “{name}” by “{t.columns[n]}”: " + "; ".join(f"{k}: {v:g}" for k, v in totals.items())
                    )
    show = [_pick(c, t.columns, "column") for c in columns] or ([] if group_by else list(range(min(5, len(t.columns)))))
    if rows and not group_by:
        for n in show:
            numbers = [x[1] for r in rows if (x := order(r[n])) and x[0] == "number"]
            if columns and numbers and len(numbers) >= 0.8 * len(rows):
                out.append(
                    f"Sum of “{t.columns[n]}” over the matching rows: {sum(numbers):.12g} ({len(numbers)} numbers)"
                )
        cut = rows[: max(1, min(limit or ROWS, MAX_ROWS))]
        out.append(f"First {len(cut)} of {len(rows)} matching rows:" if len(cut) < len(rows) else "Matching rows:")
        out.append(" | ".join(t.columns[n] for n in show))
        out += [" | ".join(r[n][:300] for n in show) for r in cut]
    return "\n".join(out)


def in_text(section: str, text: str) -> dict[str, list[str]]:
    """Tables written inside a document (Word, Markdown, Google Docs): two or more neighbouring lines with cells."""
    found: list[list[str]] = [[]]
    for line in text.split("\n"):
        if " | " not in line:
            found.append([])
        elif not re.fullmatch(r"[\s|:-]+", line):  # the line of dashes under a Markdown header
            found[-1].append(re.sub(r"^\s*\|\s?|\s?\|\s*$", "", line))
    tables = [rows for rows in found if len(rows) > 1]
    name = section or "table"
    return {name if n == 1 else f"{name} (table {n})": rows for n, rows in enumerate(tables, 1)}


def run(
    v: Viewer,
    doc_id: str,
    tab: str = "",
    where: list[dict[str, Any]] | None = None,
    group_by: str = "",
    columns: list[str] | None = None,
    limit: int = ROWS,
) -> str | None:
    """None when the viewer may not see the document."""
    page = search.read(v, doc_id, max_chars=10**9)
    if not page:
        return None
    tabs: dict[str, list[str]] = {}
    texts: dict[str, list[str]] = {}
    for h in page.parts:
        (tabs if h.kind == "sheet" else texts).setdefault(h.section, []).append(h.body)
    for section, bodies in texts.items():
        for name, lines in in_text(section, "\n".join(bodies)).items():
            tabs.setdefault(name, lines)
    if not tabs:
        return "There is no table in this document. Read it instead."
    names = list(tabs)
    try:
        if len(names) > 1 and not tab:
            sizes = [build(n, tabs[n]) for n in names]
            return "Several tabs, choose one and call again:\n" + "\n".join(
                f"- {t.tab} ({len(t.rows)} rows): {'; '.join(t.columns[:15])}" for t in sizes
            )
        name = names[_pick(tab, names, "tab")] if len(names) > 1 else names[0]
        return ask(build(name, tabs[name]), where or [], group_by, columns or [], limit)
    except Unclear as e:
        return str(e)
