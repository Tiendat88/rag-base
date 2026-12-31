"""Make the store match the source. No approval step: what is in the folder is in the store.

One pass: list every file → compare → write renames and permissions → remove what is gone → load what is new.
The brakes matter more than the speed. A listing that fails halfway looks exactly like "everything was deleted", and a
half-edited permission table looks like "nobody may read anything", so in doubt the pass stops and says why.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

import anthropic

from ragbase import access, db, embed, graph, llm, mask, parse, sources, store, vision
from ragbase.config import settings

log = logging.getLogger(__name__)

MAX_TRIES = 3
SMALL = 20  # fewer deletions than this are not suspicious, unless nothing at all is left
LOCK = "ragbase.sync"


@dataclass
class Plan:
    load: list[store.Doc] = field(default_factory=list)
    update: list[store.Doc] = field(default_factory=list)
    remove: list[str] = field(default_factory=list)


@dataclass
class Report:
    files: int = 0
    loaded: int = 0
    vectors: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0
    graphed: int = 0
    left_out: dict[str, int] = field(default_factory=dict)  # file types without a parser
    problems: list[str] = field(default_factory=list)
    seconds: float = 0.0


def plan(docs: list[store.Doc], have: dict[str, dict[str, Any]], bad: dict[str, dict[str, Any]]) -> Plan:
    p = Plan()
    for d in docs:
        old = have.get(d.id)
        was = old and (old["title"], old["path"], old["url"], sorted(old["groups"]))
        moved = old and was != (d.title, d.path, d.url, sorted(d.groups))
        if moved:
            p.update.append(d)  # also when the content changed too: new permissions must not wait for a slow load
        if old and old["version"] == d.version:
            continue
        b = bad.get(d.id)
        if b and b["version"] == d.version and b["tries"] >= MAX_TRIES:
            continue
        p.load.append(d)
    now = {d.id for d in docs}
    p.remove = [i for i in have if i not in now]
    return p


def check_model() -> str:
    """Vectors of two models cannot be compared, and mixing them breaks search without any error."""
    now = {"provider": settings().embed_provider, "model": settings().embedding, "dim": settings().embed_dim}
    was = db.get_state("embedding")
    if was is None:
        db.set_state("embedding", now)
    elif was != now:
        return (
            f"The store was built with {was['provider']}/{was['model']} ({was['dim']}), "
            f"the settings say {now['provider']}/{now['model']} ({now['dim']}). Run `ragbase reindex`, or change the settings back."
        )
    return ""


def load_one(source: sources.Source, file: sources.File, doc: store.Doc) -> int:
    sections = vision.read(file.parse_as or file.path.rsplit(" / ", 1)[-1], source.read(file))
    for s in sections:  # before anything is stored or sent out
        s.text, s.header, s.title = mask.hide(s.text, s.header), mask.hide_text(s.header), mask.hide_text(s.title)
    doc.card = _card(doc, sections)
    return store.save(doc, parse.passages(sections), embed.embed_documents)


def _card(doc: store.Doc, sections: list[parse.Section]) -> str:
    if settings().cards == "auto" and llm.ready():
        try:
            beginning = "\n\n".join(s.text[:3000] for s in sections[:4])
            if card := llm.write_card(doc.path, [s.title for s in sections], beginning):
                return card
        except Exception as e:  # a missing summary must not keep a document out of search
            log.warning("no card for %s: %s", doc.path, e)
    first = [x.strip("#*- ") for x in sections[0].text.split("\n") if len(x.strip("#*- ")) > 3]
    return " · ".join(first[:3])[:300]


def run(force: bool = False, on_file: Any = None, retry: bool = False) -> Report:
    """One pass. `force`: go past the two brakes on numbers, after a person has looked. `retry`: also try the files again
    that could not be read before, for example after switching VISION on."""
    with db.pool().connection() as lock:
        row: Any = lock.execute("select pg_try_advisory_lock(hashtext(%s)) ok", (LOCK,)).fetchone()
        lock.commit()
        if not row or not row["ok"]:
            return Report(problems=["Another pass is running."])
        try:
            return _run(force, on_file, retry)
        finally:
            lock.execute("select pg_advisory_unlock(hashtext(%s))", (LOCK,))


def _run(force: bool, on_file: Any, retry: bool) -> Report:
    start, s, res = time.monotonic(), settings(), Report()
    if problem := check_model():
        res.problems.append(problem)
        return _save(res, start)
    try:
        rules, members = access.load_rules(s.permissions_file), access.load_members(s.members_file)
        source = sources.current()
        files = list(source.files())
    except Exception as e:
        res.problems.append(f"Nothing was changed. {type(e).__name__}: {e}")
        return _save(res, start)
    access.save_members(members)

    called = {f.id: f.parse_as or f.path for f in files}
    readable = {
        f.id: f for f in files if parse.supported(called[f.id]) or (vision.enabled() and vision.is_image(called[f.id]))
    }
    res.files = len(readable)
    res.left_out = dict(Counter("." + f.path.rsplit(".", 1)[-1].lower() for f in files if f.id not in readable))
    docs = []
    for f in readable.values():
        groups, rule = rules.groups_of(f.path)
        title = mask.hide_text(f.path.rsplit(" / ", 1)[-1])
        docs.append(
            store.Doc(f.id, source.name, title, f.path, f.version, f.url, f.mime, f.modified_at, "", groups, rule)
        )

    have = store.known(source.name)
    p = plan(docs, have, {} if retry else store.skipped())
    store.update(p.update)
    res.updated = len(p.update)

    if (len(p.remove) > max(SMALL, len(have) * s.max_removed_share) or (have and not docs)) and not force:
        res.problems.append(
            f"{len(p.remove)} of {len(have)} files are gone from the source. Kept them; `ragbase sync --force` removes them."
        )
    elif p.remove:
        store.remove(p.remove)
        res.removed = len(p.remove)

    new = [d for d in p.load if d.id not in have]
    if len(new) > s.max_new_files and not force:
        res.problems.append(f"{len(new)} new files at once. Held them; `ragbase sync --force` loads them.")
        p.load = [d for d in p.load if d.id in have]

    count = threading.Lock()

    def one(d: store.Doc) -> None:
        try:
            made = load_one(source, readable[d.id], d)
            with count:
                res.loaded += 1
                res.vectors += made
            note = f"{made} vectors"
        except (embed.ProviderError, anthropic.APIError) as e:  # the service, not the file: try again next pass
            res.problems.append(f"{d.path}: {e}")
            note = str(e)
        except Exception as e:
            log.debug("cannot load %s", d.path, exc_info=True)
            store.skip(d, str(e) if isinstance(e, parse.Unreadable) else f"{type(e).__name__}: {e}")
            with count:
                res.skipped += 1
            note = f"skipped: {e}"
        if on_file:
            on_file(d.path, note)

    with ThreadPoolExecutor(s.load_workers) as ex:
        list(ex.map(one, p.load))
    if others := store.other_sources(source.name):
        names = ", ".join(f"{k} ({n} documents)" for k, n in others.items())
        res.problems.append(f"Still in the store from an earlier source: {names}. `ragbase forget NAME` removes them.")
    if res.loaded or res.removed:
        store.count_terms()
    res.graphed = graph.build(on_file)
    return _save(res, start)


def _save(res: Report, start: float) -> Report:
    res.seconds = round(time.monotonic() - start, 1)
    res.problems = res.problems[:20]
    db.set_state("sync", vars(res))
    return res


def reindex(on_file: Any = None) -> Report:
    """New embedding model: empty the store and load everything again."""
    s = settings()
    with db.connect() as c:
        c.execute("delete from documents")
        c.execute("delete from skipped")
        c.execute("drop index if exists passages_embedding")
        c.execute(f"alter table passages alter column embedding type halfvec({int(s.embed_dim)})")
        c.execute("create index passages_embedding on passages using hnsw (embedding halfvec_cosine_ops)")
        c.execute("delete from state where key = 'embedding'")
    return run(force=True, on_file=on_file)


def watch() -> None:
    """The worker: one pass, a pause, the next pass, for ever."""
    while True:
        try:
            res = run()
            log.info("sync: %s", {k: v for k, v in vars(res).items() if v})
        except Exception:
            log.exception("sync failed")
        time.sleep(settings().sync_every_seconds)
