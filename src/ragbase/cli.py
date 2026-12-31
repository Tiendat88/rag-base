"""The `ragbase` command."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from ragbase.config import settings


def _table(rows: list[dict[str, Any]]) -> None:
    for r in rows:
        print("  ".join(str(v) for v in r.values()))


def _report(res: Any) -> int:
    for k, v in vars(res).items():
        if v and k != "problems":
            print(f"{k.replace('_', ' ')}: {v}")
    for p in res.problems:
        print(f"! {p}")
    return 1 if res.problems else 0


def cmd_init(_: argparse.Namespace) -> int:
    from ragbase import db

    print("\n".join(f"created: {x}" for x in db.migrate()) or "database is up to date")
    return 0


def cmd_sync(a: argparse.Namespace) -> int:
    from ragbase import sync

    run = sync.reindex if a.command == "reindex" else lambda on_file: sync.run(a.force, on_file, a.retry)
    return _report(run(on_file=lambda path, note: print(f"  {path}: {note}", flush=True)))


def cmd_watch(_: argparse.Namespace) -> int:
    from ragbase import db, sync

    db.migrate()
    sync.watch()
    return 0


def cmd_search(a: argparse.Namespace) -> int:
    from ragbase import access, search

    who = access.viewer(a.user or settings().local_user)
    hits = search.search(who, " ".join(a.query), a.limit)
    for n, h in enumerate(hits, 1):
        print(f"{n}. {h.path} › {h.section or '(start)'}  [{h.score:.3f}]\n   {' '.join(h.body.split())[:220]}\n")
    if not hits:
        print(f"Nothing found for {who.email} (groups: {', '.join(who.groups) or 'none: not in the members file'}).")
    return 0


def cmd_tool(a: argparse.Namespace) -> int:
    """What the assistant sees. For trying a tool without an assistant."""
    from ragbase import access, mcp_server

    book = mcp_server.Direct(access.viewer(a.user or settings().local_user))
    text, bad = book.call(a.name, json.loads(a.args))
    print(text)
    return int(bad)


def cmd_ask(a: argparse.Namespace) -> int:
    from ragbase import access, agent, llm

    who = access.viewer(a.user or settings().local_user)
    try:
        res = agent.answer(
            who, " ".join(a.query), on=agent.Events(step=lambda t: print(f"… {t}", file=sys.stderr)), channel="cli"
        )
    except (llm.NoKey, agent.Failed) as e:
        print(e, file=sys.stderr)
        return 1
    print(agent.with_links(res))
    used = f"{res.usage.input_tokens} tokens in, {res.usage.output_tokens} out"
    print(f"\n({res.seconds} s, {res.rounds} model calls, {used})", file=sys.stderr)
    return 0


def cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    from ragbase import db

    db.migrate()  # so that a new deployment needs no extra step
    uvicorn.run("ragbase.api:app", host=a.host, port=a.port, proxy_headers=True)
    return 0


def cmd_mcp(_: argparse.Namespace) -> int:
    from ragbase import mcp_server

    mcp_server.build().run("stdio")
    return 0


def cmd_token(a: argparse.Namespace) -> int:
    from ragbase import access, auth

    if a.action == "revoke":
        print(f"revoked: {auth.revoke(a.email)}")
        return 0
    if not access.viewer(a.email).groups:
        print(f"{a.email} is not in the members table. Add them to {settings().members_file} and run `ragbase sync`.")
        return 1
    print(f"{auth.create(a.email)}\nShown once. Give it to {a.email} over a private channel.")
    return 0


def cmd_eval(a: argparse.Namespace) -> int:
    from ragbase import evaluate, llm

    if a.answers and not llm.ready():
        print(llm.NoKey())
        return 1

    def show(r: evaluate.Result) -> None:
        place = "LEAK" if r.leaks else (f"#{r.rank}" if r.rank else "miss") if r.judged else "ok"
        graded = {True: " · correct", False: f" · WRONG: {r.reason}", None: ""}[r.correct]
        print(f"{place:>5}  {r.question}{graded}", flush=True)

    summary, file = evaluate.run(a.file, a.answers, show)
    print()
    for k, v in summary.items():
        if v is not None:
            print(f"{k.replace('_', ' ')}: {v}")
    print(f"details: {file}")
    return 1 if summary["leaks"] else 0


def cmd_status(_: argparse.Namespace) -> int:
    from ragbase import db, store

    with db.connect() as c:
        n = (
            c.execute(
                "select (select count(*) from documents) docs, (select count(*) from passages) passages"
            ).fetchone()
            or {}
        )
        hidden = c.execute("select path from documents where groups = '{}' order by path limit 20").fetchall()
    print(f"documents: {n['docs']}, passages: {n['passages']}")
    if last := db.get_state("sync"):
        print("last pass: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in last.items() if v and k != "problems"))
        for p in last["problems"]:
            print(f"! {p}")
    for r in store.skipped().values():
        print(f"not loaded: {r['path']}: {r['reason']}")
    for r in hidden:
        print(f"admins only, no permission row: {r['path']}")
    return 0


def cmd_questions(a: argparse.Namespace) -> int:
    from ragbase import db

    with db.connect() as c:
        rows = c.execute(
            """select to_char(at, 'YYYY-MM-DD HH24:MI') at, email, verdict, question, comment from questions
               where channel <> 'eval' and (not %s or verdict = 'bad') order by id desc limit %s""",
            (a.bad, a.limit),
        ).fetchall()
    _table(rows)
    return 0


def cmd_forget(a: argparse.Namespace) -> int:
    from ragbase import store

    print(f"removed: {store.forget(a.source)}")
    return 0


def cmd_doctor(_: argparse.Namespace) -> int:
    """Checks each part on its own and says what to do about the first thing that is wrong."""
    from ragbase import access, db, embed, llm

    s, bad = settings(), 0

    def check(name: str, fn: Any, fix: str) -> None:
        nonlocal bad
        try:
            print(f"ok    {name}: {fn()}")
        except Exception as e:
            bad += 1
            print(
                f"FAIL  {name}: {type(e).__name__}: {str(e).strip().splitlines()[0] if str(e) else ''}\n      → {fix}"
            )

    def database() -> str:
        with db.connect() as c:
            row = c.execute("select count(*) n from documents").fetchone()
        return f"{row['n'] if row else 0} documents"

    def vectors() -> str:
        v = embed.embed_query("test")
        if not v:
            raise RuntimeError("no answer from the embedding service")
        if len(v) != s.embed_dim:
            raise ValueError(f"the model gives {len(v)} numbers, EMBED_DIM is {s.embed_dim}")
        return f"{s.embed_provider}/{s.embedding}, {len(v)} numbers"

    def rerank() -> str:
        if s.rerank_provider == "none":
            return "off"
        if embed.rerank("cat", ["a cat", "a car"]) is None:
            raise RuntimeError("no answer from the reranking service")
        return f"{s.rerank_provider}/{s.reranker}"

    check("database", database, "`docker compose up -d --wait db`, then `ragbase init`")
    check(
        "permissions",
        lambda: f"{len(access.load_rules(s.permissions_file).rows)} rows",
        "see docs/05-permissions-and-privacy.md",
    )
    check(
        "members",
        lambda: f"{len({e for e, _ in access.load_members(s.members_file)})} people",
        "see docs/05-permissions-and-privacy.md",
    )
    print("      loading the search models; the first time downloads about 1.7 GB", flush=True)
    check("embedding", vectors, "check the network, EMBED_PROVIDER, EMBED_DIM and VOYAGE_API_KEY")
    check("reranking", rerank, "check RERANK_PROVIDER, or set it to none")
    key = (
        "credentials found"
        if llm.ready()
        else "no Claude credentials: `ragbase ask` and /api/ask are off; search and MCP work"
    )
    print(f"ok    answers: {key}")
    on = [
        f"{n.upper()}={v}" for n in ("query_help", "check_search", "graph", "vision") if (v := getattr(s, n)) != "off"
    ]
    if on and not llm.ready():
        bad += 1
        print(
            f"FAIL  techniques: {', '.join(on)} without Claude credentials do nothing\n      → sign in, or switch them off"
        )
    elif on:
        print(f"ok    techniques: {', '.join(on)}")
    return 1 if bad else 0


def main() -> None:
    p = argparse.ArgumentParser(prog="ragbase", description="Load documents, search them, answer from them.")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name: str, fn: Any, text: str) -> argparse.ArgumentParser:
        q = sub.add_parser(name, help=text, description=text)
        q.set_defaults(fn=fn)
        return q

    add("init", cmd_init, "create or update the database tables")
    add("doctor", cmd_doctor, "check every part and say how to fix what is wrong")
    q = add("sync", cmd_sync, "one pass: make the store match the source")
    q.add_argument("--force", action="store_true", help="go past the brakes")
    q.add_argument("--retry", action="store_true", help="also try files again that could not be read before")
    add("reindex", cmd_sync, "empty the store and load everything, after changing the embedding model")
    add("watch", cmd_watch, "sync for ever, every SYNC_EVERY_SECONDS")
    add("status", cmd_status, "what is loaded, what is not, and why")
    for name, fn, text in (
        ("search", cmd_search, "passages for a question"),
        ("ask", cmd_ask, "an answer with sources"),
    ):
        q = add(name, fn, text)
        q.add_argument("query", nargs="+")
        q.add_argument("--as", dest="user", help="email whose permissions to use")
        q.add_argument("--limit", type=int, default=5)
    q = add("tool", cmd_tool, "call one of the assistant's tools by hand")
    q.add_argument("name", help="search, read_document, query_table, find_files or browse")
    q.add_argument(
        "args", nargs="?", default="{}", help='JSON, for example {"query": "leave"}; `source` is a document_id'
    )
    q.add_argument("--as", dest="user", help="email whose permissions to use")
    q = add("serve", cmd_serve, "API and MCP over HTTP, for a team or your own interface")
    q.add_argument("--host", default="127.0.0.1")
    q.add_argument("--port", type=int, default=8000)
    add("mcp", cmd_mcp, "MCP over stdio, for Claude Code, Codex, Antigravity, OpenCode and others")
    q = add("token", cmd_token, "create or revoke a person's token")
    q.add_argument("action", choices=["create", "revoke"])
    q.add_argument("email")
    q = add("eval", cmd_eval, "measure search, and with --answers also answers, on a question file")
    q.add_argument("file", type=Path)
    q.add_argument("--answers", action="store_true", help="also write and grade answers; this costs model calls")
    q = add("questions", cmd_questions, "what people asked")
    q.add_argument("--bad", action="store_true", help="only those marked wrong")
    q.add_argument("--limit", type=int, default=50)
    add("forget", cmd_forget, "remove all documents of a source no longer used").add_argument("source")

    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    for noisy in ("httpx", "httpx2", "fastembed", "huggingface_hub"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    sys.exit(a.fn(a))


if __name__ == "__main__":
    main()
