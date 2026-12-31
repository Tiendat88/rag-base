"""Writing documents. Reading is in search.py, where permissions are applied."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pgvector import HalfVector

from ragbase import db
from ragbase.parse import Passage
from ragbase.words import terms


@dataclass
class Doc:
    id: str
    source: str
    title: str
    path: str
    version: str
    url: str = ""
    mime: str = ""
    modified_at: datetime | None = None
    card: str = ""
    groups: list[str] = field(default_factory=list)
    rule: str = ""


def embed_text(title: str, path: str, section: str, header: str, body: str) -> str:
    """What the vector is made from: a passage alone rarely says which product, year or customer it is about."""
    folder = " / ".join(path.split(" / ")[-3:-1])
    place = f"{title} › {section}" if section else title
    return "\n".join(x for x in (folder, place, header, body) if x)


def vectors_of(doc_id: str) -> dict[str, list[float]]:
    """Vectors made last time, by the text they were made from: an edited document only pays for what changed."""
    with db.connect() as c:
        rows = c.execute(
            """select d.title, d.path, p.section, p.header, p.body, p.embedding
               from passages p join documents d on d.id = p.doc_id where d.id = %s and p.embedding is not null""",
            (doc_id,),
        ).fetchall()
    return {
        embed_text(r["title"], r["path"], r["section"], r["header"], r["body"]): r["embedding"].to_list() for r in rows
    }


def save(doc: Doc, ps: list[Passage], embed: Callable[[list[str]], list[list[float]]]) -> int:
    """Replace the whole document in one transaction: readers see the old one or the new one, never half of each.
    → number of vectors that had to be made."""
    have = vectors_of(doc.id)
    texts = {n: embed_text(doc.title, doc.path, p.section, p.header, p.body) for n, p in enumerate(ps) if not p.tail}
    fresh = list(dict.fromkeys(t for t in texts.values() if t not in have))
    have |= dict(zip(fresh, embed(fresh), strict=True))
    with db.connect() as c:
        c.execute("delete from documents where id = %s", (doc.id,))
        c.execute("delete from skipped where id = %s", (doc.id,))
        c.execute(
            """insert into documents (id, source, title, path, url, mime, modified_at, version, card, groups, rule, chars)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (doc.id, doc.source, doc.title, doc.path, doc.url, doc.mime, doc.modified_at, doc.version, doc.card,
             doc.groups, doc.rule, sum(len(p.body) for p in ps)),
        )  # fmt: skip
        with c.cursor() as cur:
            cur.executemany(
                """insert into passages (doc_id, ord, kind, section, header, body, words, embedding)
                   values (%s, %s, %s, %s, %s, %s, array_to_tsvector(%s), %s)""",
                [
                    (doc.id, n, p.kind, p.section, p.header, p.body,
                     [] if p.tail else sorted(set(terms(f"{doc.title} {p.section} {p.header} {p.body}"))),
                     None if p.tail else HalfVector(have[texts[n]]))
                    for n, p in enumerate(ps)
                ],
            )  # fmt: skip
    return len(fresh)


def known(source: str) -> dict[str, dict[str, Any]]:
    with db.connect() as c:
        rows = c.execute(
            "select id, version, title, path, url, groups, rule from documents where source = %s", (source,)
        ).fetchall()
    return {r["id"]: r for r in rows}


def other_sources(current: str) -> dict[str, int]:
    with db.connect() as c:
        rows = c.execute(
            "select source, count(*) n from documents where source <> %s group by 1", (current,)
        ).fetchall()
    return {r["source"]: r["n"] for r in rows}


def forget(source: str) -> int:
    with db.connect() as c:
        return c.execute("delete from documents where source = %s", (source,)).rowcount


def update(docs: list[Doc]) -> None:
    """Renamed, moved or given to other groups: no need to read the file again. Permissions live on the document row
    only, so a change is one small write and holds from the next question on."""
    with db.connect() as c, c.cursor() as cur:
        cur.executemany(
            "update documents set title = %s, path = %s, url = %s, groups = %s, rule = %s where id = %s",
            [(d.title, d.path, d.url, d.groups, d.rule, d.id) for d in docs],
        )


def remove(ids: list[str]) -> None:
    with db.connect() as c:
        c.execute("delete from documents where id = any(%s)", (ids,))
        c.execute("delete from skipped where id = any(%s)", (ids,))


def skip(doc: Doc, reason: str) -> None:
    with db.connect() as c:
        c.execute(
            """insert into skipped (id, path, version, reason) values (%s, %s, %s, %s) on conflict (id) do update set
               tries = case when skipped.version = excluded.version then skipped.tries + 1 else 1 end,
               path = excluded.path, version = excluded.version, reason = excluded.reason, at = now()""",
            (doc.id, doc.path, doc.version, reason[:300]),
        )


def skipped() -> dict[str, dict[str, Any]]:
    with db.connect() as c:
        return {r["id"]: r for r in c.execute("select id, path, version, reason, tries from skipped order by path")}


def count_terms() -> None:
    """Recount how many passages hold each word. Words in one or two passages are left out: search treats a missing
    word as the rarest kind, and leaving them out keeps this table small."""
    with db.connect() as c:
        c.execute("select pg_advisory_xact_lock(hashtext('ragbase.terms'))")
        c.execute(
            "create temp table fresh on commit drop as "
            "select word, ndoc from ts_stat('select words from passages') where ndoc >= 3"
        )
        c.execute("delete from terms")  # not truncate: running searches keep reading the old rows
        c.execute("insert into terms select word, ndoc from fresh")
    with db.connect() as c:
        c.execute("analyze passages")
