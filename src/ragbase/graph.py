"""Graph RAG: which people, customers, products and rules occur, and how they are connected across documents.

Search finds passages that resemble the question. It cannot follow a chain: who supplies the part that is missing in the
order of customer X? With GRAPH=on, a small model notes the entities and relations of each document once, and the tool
`related` walks along them.

There is no text about an entity as a whole on purpose: it would be mixed from all documents, also from those a reader
may not see.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import anthropic

from ragbase import db, llm, mask, search
from ragbase.access import Viewer
from ragbase.config import settings
from ragbase.words import fold

log = logging.getLogger(__name__)

TEXT = 24_000  # characters of a document that are read; the beginning says what it is about
FACTS = 60


def enabled() -> bool:
    return settings().graph == "on"


def build(on_file: Any = None) -> int:
    """Read every document not read yet, so switching GRAPH on later also covers what is already loaded."""
    if not enabled() or not llm.ready():
        return 0
    with db.connect() as c:
        todo = c.execute("select id, path from documents where not graphed order by path").fetchall()

    def one(d: dict[str, Any]) -> int:
        try:
            _read(d["id"], d["path"])
        except anthropic.APIError as e:  # the service, not the document: try again next pass
            log.warning("no graph for %s: %s", d["path"], e)
            return 0
        if on_file:
            on_file(d["path"], "read for the graph")
        return 1

    with ThreadPoolExecutor(settings().load_workers) as ex:
        return sum(ex.map(one, todo))


def _read(doc_id: str, path: str) -> None:
    with db.connect() as c:
        rows = c.execute("select body from passages where doc_id = %s order by ord limit 40", (doc_id,)).fetchall()
    found = llm.read_graph(path, "\n".join(r["body"] for r in rows)[:TEXT])
    names = {key: e for e in (found.entities if found else []) if (key := fold(e.name))}
    facts = [(fold(r.a), fold(r.b), r.fact) for r in (found.relations if found else [])]
    with db.connect() as c, c.cursor() as cur:
        cur.execute("delete from entities where doc_id = %s", (doc_id,))
        cur.execute("delete from relations where doc_id = %s", (doc_id,))
        cur.executemany(
            "insert into entities (doc_id, key, name, kind) values (%s, %s, %s, %s)",
            [(doc_id, k, e.name[:200], e.kind[:40].lower()) for k, e in names.items()],
        )
        cur.executemany(
            "insert into relations (doc_id, a, b, fact) values (%s, %s, %s, %s)",
            [(doc_id, a, b, mask.hide_text(fact)[:400]) for a, b, fact in facts if a in names and b in names],
        )
        cur.execute("update documents set graphed = true where id = %s", (doc_id,))


def around(v: Viewer, name: str, steps: int = 1) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """→ entities with that name, and the facts up to `steps` away. Both only from documents this person may read."""
    where, args = search.gate(v)
    want = fold(name)
    if not want:
        return [], []
    with db.connect() as c:
        match = "e.key = %(want)s"
        for _ in range(2):  # the exact name first, then names that contain it
            found = c.execute(
                f"""select e.key, min(e.name) name, min(e.kind) kind, count(*) docs
                    from entities e join documents d on d.id = e.doc_id where {match} and {where}
                    group by e.key order by docs desc, e.key limit 8""",
                {**args, "want": want},
            ).fetchall()
            if found:
                break
            match = "position(%(want)s in e.key) > 0"
        near = {f["key"] for f in found}
        facts: dict[tuple[str, str], dict[str, Any]] = {}
        for _ in range(max(1, min(steps, 3))):
            rows = c.execute(
                f"""select r.a, r.b, r.fact, d.id, d.title, d.path, d.url,
                           coalesce(to_char(d.modified_at, 'YYYY-MM-DD'), '') modified
                    from relations r join documents d on d.id = r.doc_id
                    where (r.a = any(%(near)s) or r.b = any(%(near)s)) and {where}
                    order by d.modified_at desc nulls last, r.fact limit %(n)s""",
                {**args, "near": sorted(near), "n": FACTS},
            ).fetchall()
            for r in rows:
                facts.setdefault((r["id"], r["fact"]), r)
            near |= {k for r in rows for k in (r["a"], r["b"])}
    return found, list(facts.values())[:FACTS]
