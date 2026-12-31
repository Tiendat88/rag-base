"""Measuring. Every change to loading, search or prompts is judged here, not by trying three favourite questions.

A question file is YAML:
- question: how many days of leave do I get?
  as: staff@example.com        # whose permissions to use
  documents: [Leave policy]    # any of these in the path counts as the right source
  answer: 14 days              # for --answers
- question: what is the salary band of a senior mechanic?
  as: staff@example.com
  forbidden: [Salary bands]    # must never appear: a permission test
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from ragbase import access, agent, llm, search
from ragbase.config import settings
from ragbase.words import fold


@dataclass
class Result:
    question: str
    rank: int = 0  # place of the first right document among the documents found, 0 = not found
    judged: bool = False  # the file names a right document
    leaks: list[str] = field(default_factory=list)
    found: list[str] = field(default_factory=list)
    answer: str = ""
    correct: bool | None = None
    reason: str = ""


def load(file: Path) -> list[dict[str, Any]]:
    cases = yaml.safe_load(file.read_text(encoding="utf-8"))
    for n, c in enumerate(cases, 1):
        if not c.get("question") or not c.get("as"):
            raise ValueError(f"{file}, item {n}: needs `question` and `as`")
    return cases


def _any(path: str, names: list[str]) -> bool:
    return any(fold(n) in fold(path) for n in names)


def one(case: dict[str, Any], answers: bool) -> Result:
    who = access.viewer(case["as"])
    hits = search.search(who, case["question"], limit=10)
    paths = list(dict.fromkeys(h.path for h in hits))
    res = Result(case["question"], judged=bool(case.get("documents")), found=paths)
    res.rank = next((n for n, p in enumerate(paths, 1) if _any(p, case.get("documents", []))), 0)
    res.leaks = [p for p in paths if _any(p, case.get("forbidden", []))]
    if answers and case.get("answer"):
        a = agent.answer(who, case["question"], channel="eval")
        res.answer = a.text
        res.leaks += [s.path for s in a.sources if _any(s.path, case.get("forbidden", []))]
        if g := llm.grade(case["question"], str(case["answer"]), a.text):
            res.correct, res.reason = g.correct, g.reason
    return res


def run(
    file: Path, answers: bool = False, on: Callable[[Result], None] = lambda _: None
) -> tuple[dict[str, Any], Path]:
    results = []
    for case in load(file):
        results.append(one(case, answers))
        on(results[-1])
    judged = [r for r in results if r.judged]
    graded = [r for r in results if r.correct is not None]
    share = lambda n, of: round(n / len(of), 3) if of else None  # noqa: E731
    summary = {
        "questions": len(results),
        "right_document_first": share(sum(r.rank == 1 for r in judged), judged),
        "right_document_in_top_3": share(sum(0 < r.rank <= 3 for r in judged), judged),
        "right_document_found": share(sum(r.rank > 0 for r in judged), judged),
        "mean_reciprocal_rank": share(sum(1 / r.rank for r in judged if r.rank), judged),
        "leaks": sum(bool(r.leaks) for r in results),
        "answers_correct": share(sum(bool(r.correct) for r in graded), graded),
        "answers_graded": len(graded),
    }
    s = settings()
    out = Path("eval-results") / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(exist_ok=True)
    using = {"embed": s.embedding, "rerank": s.reranker, "answer": s.answer_model if answers else ""}
    out.write_text(
        json.dumps(
            {"summary": summary, "using": using, "results": [asdict(r) for r in results]}, ensure_ascii=False, indent=1
        ),
        encoding="utf-8",
    )
    return summary, out
