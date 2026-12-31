"""Finding and reading. Everything that leaves the store goes through here, and every query carries the viewer.

search():  vector neighbours + rare words → merged by rank → reranked → the best few.
Permissions are part of the SQL. Filtering afterwards would return five hidden results and an empty page, and one
forgotten filter would be a leak.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from pgvector import HalfVector

from ragbase import db, embed, llm, mask
from ragbase.access import Viewer
from ragbase.config import settings
from ragbase.store import embed_text
from ragbase.words import fold, spellings, terms

log = logging.getLogger(__name__)

CANDIDATES = 60  # from each of the two searches
RERANKED = 40  # merged passages sent to the reranker
RRF = 20  # reciprocal rank fusion: smaller trusts the top ranks more
COMMON = 0.05  # a word in more than this share of passages cannot select candidates, only add to their score
SAME_TEXT = 0.7  # two passages sharing this share of words are copies of one template…
COPIES = 2  # …and only this many of them may stand in front


@dataclass
class Hit:
    doc_id: str
    ord: int
    kind: str
    section: str
    header: str
    body: str
    title: str
    path: str
    url: str
    modified: str
    card: str
    score: float = 0.0


@dataclass
class Page:
    """Part of a document, for reading."""

    doc_id: str
    title: str
    path: str
    url: str
    modified: str
    card: str
    toc: list[tuple[str, int, int]] = field(default_factory=list)  # section, first passage, characters
    parts: list[Hit] = field(default_factory=list)
    more: int = -1  # next passage to read, -1 at the end
    found: int = 0  # lines that match `find`


COLUMNS = """p.id, p.doc_id, p.ord, p.kind, p.section, p.header, p.body, d.title, d.path, d.url, d.card,
             coalesce(to_char(d.modified_at, 'YYYY-MM-DD'), '') modified"""


def gate(v: Viewer) -> tuple[str, dict[str, Any]]:
    """The one permission condition. `d` is the documents table."""
    if v.admin:
        return "true", {}
    return "d.groups && %(viewer_groups)s", {"viewer_groups": list(v.groups)}


def _hit(r: dict[str, Any]) -> Hit:
    """The only way from a row to a result: masking happens here."""
    values: dict[str, Any] = {k: r[k] for k in ("doc_id", "ord", "kind", "path", "url", "modified")}
    clean: dict[str, Any] = {k: mask.hide_text(r[k]) for k in ("title", "section", "card")}
    return Hit(**values, **clean, header=r["header"], body=mask.hide(r["body"], r["header"]))


# ---------------------------------------------------------------- the two searches


def _near(v: Viewer, vector: tuple[float, ...]) -> list[dict[str, Any]]:
    where, args = gate(v)
    with db.connect() as c:
        # The index looks at a few hundred neighbours and only then applies the permission filter. For someone who may
        # read 2% of the store that leaves nothing, so it has to look further until enough rows pass.
        c.execute("set local hnsw.ef_search = 400")
        c.execute("set local hnsw.iterative_scan = relaxed_order")
        c.execute("set local hnsw.max_scan_tuples = 60000")
        return c.execute(
            f"""select {COLUMNS} from passages p join documents d on d.id = p.doc_id
                where p.embedding is not null and {where}
                order by p.embedding <=> %(vector)s limit %(n)s""",
            {**args, "vector": HalfVector(list(vector)), "n": CANDIDATES},
        ).fetchall()


def _matched(v: Viewer, words: list[str]) -> list[dict[str, Any]]:
    """Passages holding the rarest words of the question. Finds what vectors are bad at: names, codes, numbers."""
    where, args = gate(v)
    with db.connect() as c:
        row = c.execute("select count(*) n from passages where embedding is not null").fetchone()
        total = max(1, row["n"] if row else 0)
        other = {w: spellings(w) for w in words}
        asked = sorted({x for w, more in other.items() for x in (w, *more)})
        docs = {r["term"]: r["docs"] for r in c.execute("select term, docs from terms where term = any(%s)", (asked,))}
        query: dict[str, str] = {}
        weight: dict[str, float] = {}
        for w in words:
            same = [x for x in other[w] if x in docs]
            if any(x in query for x in same):  # "pop up popup": one word, count it once
                continue
            query[w] = " | ".join("'" + x.replace("'", "''").replace("\\", "\\\\") + "'" for x in (w, *same))
            weight[w] = math.log(1 + total / max(1, docs.get(w, 0) + sum(docs[x] for x in same)))
        limit = math.log(1 + 1 / COMMON)
        rare = [w for w in query if weight[w] >= limit or docs.get(w, 0) <= 50] or list(query)
        if not rare:
            return []
        arms = " union all ".join(
            f"""select p.id, %(w{n})s::float8 s from passages p join documents d on d.id = p.doc_id
                where p.words @@ %(q{n})s::tsquery and {where}"""
            for n in range(len(rare))
        )
        common = [w for w in query if w not in rare]
        return c.execute(
            f"""with top as materialized (select id, sum(s) s from ({arms}) x group by id order by s desc, id limit 300),
                     best as materialized (
                       select top.id, top.s + coalesce((
                         select sum(w.weight) from unnest(%(names)s::text[], %(weights)s::float8[]) w(term, weight)
                         where q.words @@ w.term::tsquery), 0) score
                       from top join passages q on q.id = top.id order by score desc, top.id limit %(n)s)
                select {COLUMNS} from best join passages p on p.id = best.id join documents d on d.id = p.doc_id
                order by best.score desc, p.id""",
            {
                **args,
                **{f"w{n}": weight[w] for n, w in enumerate(rare)},
                **{f"q{n}": query[w] for n, w in enumerate(rare)},
                "names": [query[w] for w in common],
                "weights": [weight[w] for w in common],
                "n": CANDIDATES,
            },
        ).fetchall()


# ---------------------------------------------------------------- merging


def _spread(hits: list[Hit], per_doc: int, limit: int) -> list[Hit]:
    """Best first, at most `per_doc` passages of one document, so a long file cannot fill the whole page."""
    seen: Counter[str] = Counter()
    out = []
    for h in sorted(hits, key=lambda h: -h.score):
        seen[h.doc_id] += 1
        if seen[h.doc_id] <= per_doc:
            out.append(h)
    return out[:limit]


def _copies_last(hits: list[Hit]) -> list[Hit]:
    """Fifty contracts from one template all match equally well and push out the policy the question is about."""
    first: list[Hit] = []
    rest: list[Hit] = []
    seen: list[tuple[str, frozenset[str]]] = []
    for h in hits:
        bag = frozenset(terms(h.body))
        same = sum(d != h.doc_id and len(bag & b) >= SAME_TEXT * max(1, len(bag | b)) for d, b in seen)
        (rest if same >= COPIES else first).append(h)
        seen.append((h.doc_id, bag))
    return first + rest


def _helped(v: Viewer, query: str) -> list[list[dict[str, Any]]]:
    """More ranked lists from QUERY_HELP. The question's own two lists always stay: a bad guess can add, not replace."""
    kind = settings().query_help
    if kind == "off" or not llm.ready():
        return []
    lists: list[list[dict[str, Any]]] = []
    try:
        if kind == "hyde":
            text = llm.imagine(query)
            if text and (vector := embed.embed_passage(text)):
                lists.append(_near(v, vector))
        else:
            for other in llm.rephrase(query):
                if vector := embed.embed_query(other):
                    lists.append(_near(v, vector))
                lists.append(_matched(v, list(dict.fromkeys(terms(other)))[:60]))
    except Exception as e:  # help that fails must not cost the search
        log.warning("search without %s: %s", kind, e)
    return lists


def search(v: Viewer, query: str, limit: int = 10, per_doc: int = 4) -> list[Hit]:
    words = list(dict.fromkeys(terms(query)))[:60]
    with ThreadPoolExecutor(2) as ex:
        by_words = ex.submit(_matched, v, words)
        vector = embed.embed_query(query)
        near = _near(v, vector) if vector else []
        matched = by_words.result()
    pool: dict[int, Hit] = {}
    for rows in (near, matched, *_helped(v, query)):
        for rank, r in enumerate(rows):
            h = pool.setdefault(r["id"], _hit(r))
            h.score += 1 / (RRF + rank)
    top = _spread(list(pool.values()), per_doc, RERANKED)
    # The date is in the text on purpose: of two versions of a document the reranker then prefers the newer one
    texts = [f"{embed_text(h.title, h.path, h.section, h.header, h.body)}\nUpdated {h.modified}" for h in top]
    scores = embed.rerank(query, texts)
    if scores is not None:
        for h, s in zip(top, scores, strict=True):
            h.score = s
    return _copies_last(_spread(top, per_doc, RERANKED))[:limit]


# ---------------------------------------------------------------- reading


def read(
    v: Viewer, doc_id: str, section: str = "", start: int = 0, max_chars: int = 16_000, find: str = ""
) -> Page | None:
    """None when the document does not exist or the viewer may not see it: the two must look the same from outside."""
    where, args = gate(v)
    with db.connect() as c:
        d = c.execute(
            f"""select d.id, d.title, d.path, d.url, d.card, coalesce(to_char(d.modified_at, 'YYYY-MM-DD'), '') modified
                from documents d where d.id = %(id)s and {where}""",
            {**args, "id": doc_id},
        ).fetchone()
        if not d:
            return None
        rows = c.execute(
            f"select {COLUMNS} from passages p join documents d on d.id = p.doc_id where p.doc_id = %s order by p.ord",
            (doc_id,),
        ).fetchall()
    page = Page(d["id"], mask.hide_text(d["title"]), d["path"], d["url"], d["modified"], mask.hide_text(d["card"]))
    for r in rows:
        if page.toc and page.toc[-1][0] == r["section"]:
            name, first, size = page.toc[-1]
            page.toc[-1] = (name, first, size + len(r["body"]))
        else:
            page.toc.append((r["section"], r["ord"], len(r["body"])))
    if want := fold(section):
        exact = {r["section"] for r in rows if fold(r["section"]) == want}
        names = exact or {r["section"] for r in rows if want in fold(r["section"])}
        rows = [r for r in rows if r["section"] in names]
    wanted = fold(find).split()
    size = 0
    for r in rows:
        if r["ord"] < start:
            continue
        h = _hit(r)
        if wanted:
            lines = [x for x in h.body.split("\n") if all(w in fold(x) for w in wanted)]
            page.found += len(lines)
            h.body = "\n".join(lines)
            if not lines:
                continue
        if page.parts and size + len(h.body) > max_chars:
            if page.more < 0:
                page.more = r["ord"]
            if not wanted:
                break
            continue  # keep counting matches
        page.parts.append(h)
        size += len(h.body)
    return page


def documents(v: Viewer, folder: str = "") -> list[dict[str, Any]]:
    where, args = gate(v)
    if folder:
        where, args = f"{where} and starts_with(d.path, %(folder)s)", {**args, "folder": f"{folder} / "}
    with db.connect() as c:
        rows = c.execute(
            f"""select d.id, d.title, d.path, d.url, d.card, d.chars, d.groups,
                       coalesce(to_char(d.modified_at, 'YYYY-MM-DD'), '') modified
                from documents d where {where} order by d.path""",
            args,
        ).fetchall()
    return [r | {"title": mask.hide_text(r["title"]), "card": mask.hide_text(r["card"])} for r in rows]


def find_files(v: Viewer, query: str, limit: int = 20) -> list[dict[str, Any]]:
    """By file name, folder and card, for "where is the file about…". A hit in the name counts three times."""
    rows = documents(v)
    bags = [(set(terms(r["title"])), set(terms(r["path"])), set(terms(r["card"]))) for r in rows]
    words = set(terms(query))
    count = {w: sum(any(w in b for b in bag) for bag in bags) for w in words}
    weight = {w: math.log(1 + len(rows) / n) for w, n in count.items() if n}
    scored = [
        (sum(x * (3 * (w in t) + (w in p) + (w in c)) for w, x in weight.items()), r)
        for r, (t, p, c) in zip(rows, bags, strict=True)
    ]
    return [r for s, r in sorted(scored, key=lambda x: (-x[0], x[1]["path"])) if s > 0][:limit]


def browse(v: Viewer, folder: str = "") -> tuple[str, dict[str, int], list[dict[str, Any]]] | None:
    """→ the folder's full path, its subfolders with the number of readable files inside, and its own files."""
    rows = documents(v)
    names = {" / ".join(parts[:n]) for r in rows for parts in [r["path"].split(" / ")] for n in range(1, len(parts))}
    path = ""
    if want := fold(folder):
        found = [n for n in names if fold(n) == want] or [n for n in names if want in fold(n.rsplit(" / ", 1)[-1])]
        if not found:
            return None
        path = min(found, key=lambda n: (n.count(" / "), n))
    head = f"{path} / " if path else ""
    inside = [(r, r["path"][len(head) :].split(" / ")) for r in rows if r["path"].startswith(head)]
    folders = Counter(rest[0] for _, rest in inside if len(rest) > 1)
    return path, dict(sorted(folders.items())), [r for r, rest in inside if len(rest) == 1]
