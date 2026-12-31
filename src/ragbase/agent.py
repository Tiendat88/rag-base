"""Answering: search first → let Claude read more if needed → write with source IDs → check in code → attach links."""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ragbase import db, llm, search, verify
from ragbase.access import Viewer
from ragbase.config import settings
from ragbase.tools import Notebook, Source, specs

log = logging.getLogger(__name__)

ROUNDS = 8  # tool rounds before it has to answer with what it has
OPEN_DOCS = 3  # documents opened around the best passage before Claude sees anything
OPEN_CHARS = 6000
HISTORY = 6  # earlier messages passed along


class Failed(RuntimeError):
    """No answer. The message can be shown to the person."""


@dataclass
class Answer:
    text: str = ""  # with [D1] marks
    sources: list[Source] = field(default_factory=list)  # the ones cited, in order
    unsupported: list[str] = field(default_factory=list)  # numbers still not found in anything read
    seconds: float = 0.0
    rounds: int = 0
    usage: llm.Usage = field(default_factory=llm.Usage)
    question_id: int = 0


@dataclass
class Events:
    """What the caller can show while waiting. `draft(None)` means: throw away the text shown so far."""

    step: Callable[[str], None] = lambda _: None
    draft: Callable[[str | None], None] = lambda _: None


def prefetch(book: Notebook, query: str) -> str:
    """Search once and open the best documents around the passage that matched. Most questions are then answered in a
    single model call instead of three."""
    hits = search.search(book.viewer, query, 10)
    best = {h.doc_id: h for h in reversed(hits)}  # the first hit of each document wins
    out, opened = [], []
    for doc_id in list(dict.fromkeys(h.doc_id for h in hits))[:OPEN_DOCS]:
        out.append(book.page(doc_id, start=max(0, best[doc_id].ord - 1), max_chars=OPEN_CHARS))
        opened.append(doc_id)
    out += [book._passage(h) for h in hits if h.doc_id not in opened]
    text = "\n---\n".join(out) or "Nothing found by the first search."
    book.read.append(text)
    return text


def correct(book: Notebook, question: str, material: str, on: Events) -> str:
    """Corrective RAG: judge the first search and repair it before anything is answered. → what to add to the material."""
    try:
        verdict = llm.judge(question, material)
    except Exception as e:  # the check is a help; without it the agent can still search again by itself
        log.warning("search not checked: %s", e)
        return ""
    if not verdict or verdict.enough:
        return ""
    out = []
    for q in [x.strip() for x in verdict.queries if x.strip()][:3]:
        on.step(f"Searching again: {q[:80]}")
        out.append(f"Second search, “{q}”:\n{book.search(q, 5)}")
    if wrong := [k for k in verdict.irrelevant if k in book.sources]:
        out.append(f"A check found these unrelated to the question: {', '.join(wrong)}. Use them only if you disagree.")
    if not out:
        return ""
    text = "\n---\n".join(out)
    book.read.append(text)
    return f"\n---\n{text}"


def _label(name: str, args: dict[str, Any], book: Notebook) -> str:
    about = str(args.get("query") or args.get("folder") or "")[:80]
    src = book.sources.get(str(args.get("source", "")).strip("[] ").split(" ")[0].upper())
    title = src.title if src else "a document"
    return {
        "search": f"Searching: {about}",
        "read_document": f"Reading {title}",
        "query_table": f"Counting in {title}",
        "find_files": f"Looking for files: {about}",
        "browse": f"Opening folder {about}".strip(),
        "related": f"Following connections of {str(args.get('name', ''))[:80]}",
    }.get(name, name)


def _text(message: Any) -> str:
    return "".join(b.text for b in message.content if b.type == "text").strip()


def _loop(book: Notebook, messages: list[dict[str, Any]], system: str, on: Events, res: Answer) -> str:
    """Messages are only ever added to, never edited: Claude's thinking blocks are tied to the history before them, and
    the prompt cache is too."""
    offered = [{**t, "eager_input_streaming": True} for t in specs()]
    for n in range(ROUNDS + 1):
        res.rounds += 1
        may_call = n < ROUNDS
        for attempt in range(3):
            try:
                message = llm.turn(messages, system, offered, may_call, on.draft, res.usage)
                break
            except ValueError:  # a tool call that is not JSON
                on.draft(None)
                if attempt == 2:
                    raise
        if message.stop_reason in ("refusal", "max_tokens"):
            on.draft(None)
            why = "declined to answer this question" if message.stop_reason == "refusal" else "ran out of room"
            raise Failed(f"The model {why}. Try asking it another way.")
        messages.append({"role": "assistant", "content": message.content})
        calls = [b for b in message.content if b.type == "tool_use"] if message.stop_reason == "tool_use" else []
        if not calls:
            return _text(message)
        on.draft(None)  # what it wrote before calling a tool is not the answer
        for c in calls:
            on.step(_label(c.name, c.input if isinstance(c.input, dict) else {}, book))

        def run(c: Any) -> dict[str, Any]:
            try:
                text, bad = book.call(c.name, c.input)
            except Exception as e:
                log.exception("tool %s failed", c.name)
                text, bad = f"The tool failed ({type(e).__name__}). Try another way.", True
            return {"type": "tool_result", "tool_use_id": c.id, "content": text, "is_error": bad}

        # IDs are handed out in the order of the calls, so source numbers stay the same from run to run
        results: list[dict[str, Any]] = [run(c) for c in calls]
        if n == ROUNDS - 1:
            results.append(
                {
                    "type": "text",
                    "text": "No more tool calls. Answer now from what you have read, and say what you could not check.",
                }
            )
        messages.append({"role": "user", "content": results})
    return ""


def answer(
    viewer: Viewer,
    question: str,
    history: list[dict[str, str]] | None = None,
    on: Events | None = None,
    channel: str = "api",
) -> Answer:
    """`history`: earlier turns as {"role": "user" | "assistant", "content": text}."""
    llm.client()  # without credentials, say so before spending time on the search
    start, on, res = time.monotonic(), on or Events(), Answer()
    book = Notebook(viewer)
    past = [m for m in (history or []) if m.get("role") in ("user", "assistant") and m.get("content")][-HISTORY:]
    while past and past[0]["role"] != "user":
        past.pop(0)

    on.step("Searching")
    # "And for part-time staff?" finds nothing alone: the previous question goes into the search with it
    before = next((m["content"][:300] for m in reversed(past) if m["role"] == "user"), "")
    material = prefetch(book, f"{before} {question}".strip())
    if settings().check_search == "on":
        on.step("Checking what was found")
        material += correct(book, f"{before} {question}".strip(), material, on)
    system = llm.prompt("answer").format(today=date.today().isoformat(), who=viewer.email or "unknown")
    messages: list[dict[str, Any]] = [
        {"role": m["role"], "content": re.sub(r"\[D\d+[^\]]*\]", "", m["content"])} for m in past
    ]
    messages.append({"role": "user", "content": f"<material>\n{material}\n</material>\n\n{question}"})
    text = _loop(book, messages, system, on, res)

    told = [*book.read, question, system.split("\n", 2)[0], *(m["content"] for m in past)]
    wrong = verify.unsupported_numbers(text, told)
    _, invented = verify.cited(text, book.sources)
    if wrong or invented:
        on.step("Checking numbers and sources")
        on.draft(None)
        problems = []
        if wrong:
            problems.append(f"These numbers are in no document you read: {', '.join(wrong[:20])}.")
        if invented:
            problems.append(f"These source IDs do not exist: {', '.join(invented)}.")
        messages.append(
            {
                "role": "user",
                "content": f"{' '.join(problems)} Keep a number you calculated and show the calculation; correct or remove the rest. "
                "Write the whole answer again. Do not mention this check.",
            }
        )
        text = _loop(book, messages, system, on, res) or text
        res.unsupported = verify.unsupported_numbers(text, told + book.read)

    keys, invented = verify.cited(text, book.sources)
    for k in invented:
        text = re.sub(rf"\s*\[{k}\b[^\]\n]*\]", "", text)
    res.text, res.sources = text, [book.sources[k] for k in keys]
    res.seconds = round(time.monotonic() - start, 1)
    res.question_id = _log(viewer, question, res, channel)
    return res


def _log(viewer: Viewer, question: str, res: Answer, channel: str) -> int:
    with db.connect() as c:
        row = c.execute(
            """insert into questions (email, channel, question, answer, sources, model, seconds, input_tokens, output_tokens, unsupported)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id""",
            (viewer.email, channel, question, res.text, [s.path for s in res.sources], settings().answer_model, res.seconds,
             res.usage.input_tokens, res.usage.output_tokens, res.unsupported),
        ).fetchone()  # fmt: skip
    return row["id"] if row else 0


def with_links(res: Answer) -> str:
    """Markdown for places without their own source list: [D2 page 4] → [1 · page 4](link), then the list."""
    number = {s.key: n for n, s in enumerate(res.sources, 1)}

    def one(m: re.Match[str]) -> str:
        keys = [k for k in re.findall(r"\bD\d+", m[0]) if k in number]
        note = re.sub(r"\bD\d+", "", m[0][1:-1]).strip(" ,;:·")
        urls = {s.key: s.url for s in res.sources}
        return " ".join(f"[[{number[k]}{f' · {note}' if note else ''}]]({urls[k]})" for k in keys)

    body = verify.CITATION.sub(one, res.text)
    rows = [f"{n}. [{s.title}]({s.url}) · {s.modified}" for n, s in enumerate(res.sources, 1)]
    return body + ("\n\n**Sources**\n" + "\n".join(rows) if rows else "")
