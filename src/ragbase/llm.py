"""Everything that calls Claude. Change the model provider here and nowhere else."""

from __future__ import annotations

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


class Card(BaseModel):
    card: str


def write_card(path: str, sections: list[str], beginning: str) -> str:
    """One or two sentences on what a document is for. Search shows it, and it finds files by meaning, not just name."""
    text = f"Path: {path}\nSections: {'; '.join(x for x in sections if x)[:1500]}\n\n<document>\n{beginning[:6000]}\n</document>"
    try:
        r = client().messages.parse(
            model=settings().card_model,
            max_tokens=1000,
            system=prompt("card"),
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": text}],
            output_format=Card,
        )
    except ValidationError:
        return ""
    if r.stop_reason != "end_turn" or not r.parsed_output:
        return ""
    return r.parsed_output.card.strip()[:500]


class Grade(BaseModel):
    correct: bool
    reason: str


def grade(question: str, expected: str, answer: str) -> Grade | None:
    """For `ragbase eval --answers`."""
    text = f"<question>{question}</question>\n<expected>{expected}</expected>\n<answer>{answer}</answer>"
    try:
        r = client().messages.parse(
            model=settings().answer_model,
            max_tokens=4000,
            system=prompt("grade"),
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": text}],
            output_format=Grade,
        )
    except ValidationError:
        return None
    return r.parsed_output if r.stop_reason == "end_turn" else None
