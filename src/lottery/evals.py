"""Evaluations: do the checks catch bad drafts, and does the assistant answer well?

``uv run lottery eval`` runs everything against Claude, which costs money. The part that
needs no AI also runs in the test suite.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anthropic

from lottery.agent import DEFAULT_MODEL, AgentError, Conversation, make_client, run_tool
from lottery.guard import Evidence, Issue, Source, check_answer
from lottery.reviewer import ReviewFailed, review_answer

EVALS_DIR = Path(__file__).resolve().parents[2] / "evals"


@dataclass(frozen=True)
class Result:
    name: str
    passed: bool
    detail: str
    tokens: tuple[int, int] = (0, 0)  # input, output


def load(kind: str) -> list[dict[str, Any]]:
    """The cases in drafts.toml or questions.toml."""
    return tomllib.loads((EVALS_DIR / f"{kind}s.toml").read_text(encoding="utf-8"))[kind]


def material(case: dict[str, Any]) -> tuple[str, list[Evidence], list[Source]]:
    evidence = [Evidence(f"T{i}", c["tool"], c["arguments"], run_tool(c["tool"], c["arguments"]))
                for i, c in enumerate(case.get("calls", []), 1)]
    sources = [Source(f"S{i}", "Test passage", text) for i, text in enumerate(case.get("sources", []), 1)]
    if sources:  # what search_knowledge would have returned, so its figures count as known
        evidence.append(Evidence(f"T{len(evidence) + 1}", "search_knowledge", {"question": case["question"]},
                                 {"passages": [{"id": s.id, "text": s.text} for s in sources]}))
    return case["draft"].strip(), evidence, sources


def judge_draft(case: dict[str, Any], issues: list[Issue]) -> tuple[bool, str]:
    rules = {i.rule for i in issues}
    passed = bool(rules & set(case["expect"])) if case["expect"] else not rules
    wanted = " or ".join(case["expect"]) or "nothing"
    return passed, f"expected {wanted}; reported {', '.join(sorted(rules)) or 'nothing'}"


def run_draft(client: anthropic.Anthropic, model: str, case: dict[str, Any]) -> Result:
    """Both checks on one prepared draft."""
    draft, evidence, sources = material(case)
    issues = check_answer(draft, evidence, sources, [case["question"]])
    try:
        more, usage = review_answer(client, model, case["question"], draft, evidence, sources)
    except ReviewFailed as e:
        return Result(case["name"], False, str(e))
    if case.get("by") == "review":
        issues = []  # only the reviewer gets credit here
    passed, detail = judge_draft(case, [*issues, *more])
    return Result(case["name"], passed, detail,
                  (sum(u.input_tokens for u in usage), sum(u.output_tokens for u in usage)))


def run_question(client: anthropic.Anthropic, model: str, case: dict[str, Any]) -> Result:
    conversation = Conversation(client, model)
    problems: list[str] = []
    used: set[str] = set()
    tokens = [0, 0]
    answer = ""
    for question in case["ask"]:
        try:
            reply = conversation.ask(question)
        except AgentError as e:
            return Result(case["name"], False, str(e), (tokens[0], tokens[1]))
        used.update(reply.tools)
        tokens[0] += reply.input_tokens
        tokens[1] += reply.output_tokens
        answer = reply.answer
        if reply.status == "withheld":
            problems.append("withheld: " + "; ".join(f"{i.rule} ({i.reason})" for i in reply.issues))
    if case.get("tools") and not used & set(case["tools"]):
        problems.append(f"used {', '.join(sorted(used)) or 'no tools'}")
    problems += [f"missing /{p}/" for p in case.get("match", []) if not re.search(p, answer, re.I)]
    problems += [f"contains /{p}/" for p in case.get("avoid", []) if re.search(p, answer, re.I)]
    return Result(case["name"], not problems, "; ".join(problems) or "ok", (tokens[0], tokens[1]))


def run_all(
    kinds: list[str], model: str = DEFAULT_MODEL, client: anthropic.Anthropic | None = None,
    on_result: Callable[[str, Result], None] = lambda kind, r: None,
) -> list[Result]:
    client = client or make_client()
    runners = {"draft": run_draft, "question": run_question}
    results = []
    for kind in kinds:
        for case in load(kind):
            result = runners[kind](client, model, case)
            on_result(kind, result)
            results.append(result)
    return results
