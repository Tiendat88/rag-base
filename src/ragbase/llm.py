"""Everything that calls Claude. Change the model provider here and nowhere else."""

from __future__ import annotations

import base64
import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from typing import Any

import anthropic
from pydantic import BaseModel, ValidationError

from ragbase.config import settings

log = logging.getLogger(__name__)

# If a safety classifier declines a request, the API runs it on another Claude model inside the same call
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class NoKey(RuntimeError):
    def __init__(self) -> None:
        super().__init__(
            "No Claude credentials. Run `ant auth login` or set ANTHROPIC_API_KEY, "
            "or use the MCP server from Claude Code, which needs neither."
        )


@lru_cache
def client() -> anthropic.Anthropic:
    c = anthropic.Anthropic(api_key=settings().anthropic_api_key or None, timeout=180.0, max_retries=3)
    if not (c.api_key or c.auth_token or c.credentials):
        raise NoKey
    return c


def ready() -> bool:
    try:
        return bool(client())
    except NoKey:
        return False


@lru_cache
def prompt(name: str) -> str:
    return (resources.files("ragbase") / "prompts" / f"{name}.md").read_text(encoding="utf-8")


@dataclass
class Usage:
    input_tokens: int = 0  # including the cached part
    output_tokens: int = 0

    def add(self, u: Any) -> None:
        self.input_tokens += u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        self.output_tokens += u.output_tokens


def turn(
    messages: list[dict[str, Any]],
    system: str,
    tools: list[dict[str, Any]],
    may_call: bool,
    on_text: Callable[[str], None],
    usage: Usage,
) -> Any:
    """One request of the agent loop. `on_text` receives the text while it is being written."""
    s = settings()
    with client().beta.messages.stream(
        model=s.answer_model,
        max_tokens=16_000,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        cache_control={"type": "ephemeral"},  # and everything read so far, for the next round
        output_config={"effort": s.answer_effort},
        tools=tools,  # type: ignore[arg-type]
        tool_choice={"type": "auto"} if may_call else {"type": "none"},
        messages=messages,  # type: ignore[arg-type]
        betas=[FALLBACK_BETA],
        fallbacks="default",
    ) as stream:
        for text in stream.text_stream:
            on_text(text)
        message = stream.get_final_message()
    usage.add(message.usage)
    return message


def _fill[T: BaseModel](name: str, content: Any, shape: type[T], model: str = "", max_tokens: int = 2000) -> T | None:
    """One small job: a prompt file, some material, an answer in a fixed shape. None if the model did not deliver it."""
    try:
        r = client().messages.parse(
            model=model or settings().small_model,
            max_tokens=max_tokens,
            system=prompt(name),
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": content}],
            output_format=shape,
        )
    except ValidationError:
        return None
    return r.parsed_output if r.stop_reason == "end_turn" else None


class Card(BaseModel):
    card: str


def write_card(path: str, sections: list[str], beginning: str) -> str:
    """One or two sentences on what a document is for. Search shows it, and it finds files by meaning, not just name."""
    text = f"Path: {path}\nSections: {'; '.join(x for x in sections if x)[:1500]}\n\n<document>\n{beginning[:6000]}\n</document>"
    r = _fill("card", text, Card)
    return r.card.strip()[:500] if r else ""


class Grade(BaseModel):
    correct: bool
    reason: str


def grade(question: str, expected: str, answer: str) -> Grade | None:
    """For `ragbase eval --answers`."""
    text = f"<question>{question}</question>\n<expected>{expected}</expected>\n<answer>{answer}</answer>"
    return _fill("grade", text, Grade, settings().answer_model, 4000)


# ---------------------------------------------------------------- optional techniques


class Imagined(BaseModel):
    passage: str


class Wordings(BaseModel):
    queries: list[str]


@lru_cache(maxsize=500)
def imagine(question: str) -> str:
    """HyDE: a made-up answer, used only as something to compare real passages with."""
    r = _fill("hyde", question, Imagined)
    return r.passage.strip() if r else ""


@lru_cache(maxsize=500)
def rephrase(question: str) -> tuple[str, ...]:
    r = _fill("multi", question, Wordings)
    return tuple(q.strip() for q in r.queries if q.strip())[:3] if r else ()


class Judgement(BaseModel):
    enough: bool
    queries: list[str]
    irrelevant: list[str]


def judge(question: str, material: str) -> Judgement | None:
    """Corrective RAG: is this enough to answer?"""
    return _fill("judge", f"<material>\n{material}\n</material>\n\n<question>{question}</question>", Judgement)


class Entity(BaseModel):
    name: str
    kind: str


class Relation(BaseModel):
    a: str
    b: str
    fact: str


class Graph(BaseModel):
    entities: list[Entity]
    relations: list[Relation]


def read_graph(path: str, text: str) -> Graph | None:
    return _fill("graph", f"Path: {path}\n\n<document>\n{text}\n</document>", Graph, max_tokens=12_000)


class Seen(BaseModel):
    number: int
    text: str


class Pages(BaseModel):
    pages: list[Seen]


def look(data: bytes, mime: str, pages: int) -> list[Seen]:
    """What is written and drawn on an image or on the pages of a PDF."""
    source = {"type": "base64", "media_type": mime, "data": base64.standard_b64encode(data).decode()}
    content = [
        {"type": "document" if mime == "application/pdf" else "image", "source": source},
        {"type": "text", "text": f"{pages} page{'s' if pages > 1 else ''}."},
    ]
    r = _fill("look", content, Pages, settings().vision_model, 16_000)
    if r is None:  # better no document than one with silent holes
        raise RuntimeError("the vision model gave no complete result")
    return r.pages
