"""The assistant: Claude chooses which tools to call, and no answer is shown unchecked.

One question runs through three steps:
1. Claude calls the tools in ``server.py`` until it can write a draft.
2. ``guard.py`` (code) and ``reviewer.py`` (a second Claude call) check the draft.
3. Claude revises a draft that fails. If it keeps failing, the answer is withheld and the
   user gets only the calculated results.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any, Literal

import anthropic
from mcp.server.fastmcp.exceptions import ToolError

from lottery.guard import Evidence, Issue, Source, check_answer, cited_ids, money_facts
from lottery.reviewer import ReviewFailed, review_answer
from lottery.server import INSTRUCTIONS, mcp

DEFAULT_MODEL = "claude-opus-5-6"
MAX_STEPS = 12        # model calls while answering one question, revisions included
MAX_REVISIONS = 2
MAX_QUESTION = 4000   # characters

SYSTEM_PROMPT = INSTRUCTIONS + """
You are the Lottery Strategy & Wheeling Assistant. You help adults understand lottery odds, build
and check wheels, and share costs in a syndicate. You explain; the tools calculate.

How to answer:
- Every probability, cost, count of combinations and set of lines must be copied from a tool result
  in this conversation. Round if you like, but do not add, subtract, divide or estimate. If you need
  a figure, call the tool that gives it.
- Name a guarantee by its exact condition, for example "at least 3 matches on one line if 3 of your
  12 numbers are drawn", and say it does not apply otherwise.
- A search that misses a target does not prove the target impossible. Say that you did not find such a
  wheel, unless a result has "proven_optimal": true or the numbers drawn make it impossible.
- Whenever you present or discuss a set of lines, state its cost and its average loss excluding the
  jackpot.
- In UK Lotto one line now plays in two rounds. Say whether a chance is per round or per entry.
- When you explain theory or game rules, call search_knowledge and cite the passages you used with
  their ids, like [S1]. Put the marker after the sentence it supports. The reader sees the source
  list below your answer, so do not write one. Cite only what a passage says; if none answers the
  question, say so.
- If the question rests on a mistake, such as a number being "due", correct it plainly and kindly
  before anything else, then explain why.
- If the player seems to be chasing losses, playing with money they need, or distressed, do not help
  them buy more lines. Say what the maths means for them and point them to support, using the
  responsible-play passages.
- Politely decline topics unrelated to lotteries, probability or safer play.
- Keep answers short: lead with the answer, then the few facts that matter. Use pounds for UK Lotto.

A draft answer may be returned to you by an automated check, listing problems. Fix each one and
reply with the complete corrected answer, without mentioning the check.
"""

WITHHELD = ("I could not produce an answer that passed the accuracy checks, so I am not showing it. "
            "Try asking in a different way.")


class AgentError(RuntimeError):
    """Claude did not finish an answer."""


@dataclass(frozen=True)
class Reply:
    answer: str
    status: Literal["passed", "revised", "withheld"]
    sources: tuple[Source, ...]            # only those the answer cites
    costs: tuple[dict[str, Any], ...]      # straight from the tools, never from the model
    tools: tuple[str, ...]
    issues: tuple[Issue, ...]              # what the checks found along the way
    input_tokens: int
    output_tokens: int


def tool_definitions() -> list[dict[str, Any]]:
    """The MCP server's own tools, in the form the Claude API expects."""
    return [{"name": t.name, "description": t.description, "input_schema": t.inputSchema}
            for t in asyncio.run(mcp.list_tools())]


def run_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call a tool with its arguments validated. Raises ToolError with a readable reason."""
    content, structured = asyncio.run(mcp.call_tool(name, arguments))
    return structured if structured is not None else json.loads(content[0].text)


def make_client() -> anthropic.Anthropic:
    """Finds credentials the standard way: ANTHROPIC_API_KEY, or a Claude Console sign-in."""
    logging.getLogger("httpx2").setLevel(logging.WARNING)  # the MCP library turns on a line per request
    return anthropic.Anthropic(timeout=180.0)


@dataclass
class _State:
    messages: list[Any] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    user_texts: list[str] = field(default_factory=list)

    def copy(self) -> _State:
        return _State(*(list(getattr(self, f)) for f in ("messages", "evidence", "sources", "user_texts")))


class Conversation:
    """A chat with memory. Not safe for simultaneous questions; the API locks each one."""

    def __init__(self, client: anthropic.Anthropic | None = None, model: str | None = None) -> None:
        self.client = client or make_client()
        self.model = model or os.environ.get("LOTTERY_MODEL", DEFAULT_MODEL)
        self._tools = tool_definitions()
        self._state = _State()

    def ask(self, question: str, on_event: Callable[[str], None] = lambda _: None) -> Reply:
        """Answer one question. ``on_event`` receives short progress messages."""
        question = question.strip()
        if not question:
            raise ValueError("Ask a question")
        if len(question) > MAX_QUESTION:
            raise ValueError(f"Keep the question under {MAX_QUESTION:,} characters")

        # Work on a copy: a withheld or failed answer leaves no trace in the conversation.
        s = self._state.copy()
        first_new = len(s.evidence)
        s.user_texts.append(question)
        s.messages.append({"role": "user", "content": question})
        usages: list[Any] = []
        found: list[Issue] = []
        tools: list[str] = []
        steps = revisions = 0

        def reply(answer: str, status: Literal["passed", "revised", "withheld"]) -> Reply:
            cited = set(cited_ids(answer))
            return Reply(
                answer, status, tuple(x for x in s.sources if x.id in cited),
                tuple(money_facts(s.evidence[first_new:])), tuple(tools), tuple(found),
                sum(u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
                    for u in usages),
                sum(u.output_tokens for u in usages),
            )

        while True:
            if steps == MAX_STEPS:
                found.append(Issue("too_many_steps", "", f"No answer after {MAX_STEPS} steps."))
                return reply(WITHHELD, "withheld")
            steps += 1
            response = self._call(s.messages)
            usages.append(response.usage)
            if response.stop_reason == "refusal":
                raise AgentError("Claude declined to answer this question.")
            if response.stop_reason not in ("tool_use", "end_turn"):
                raise AgentError(f"Claude stopped early ({response.stop_reason}).")
            # Kept whole and unedited: the API rejects a changed history.
            s.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "tool_use":
                calls = [b for b in response.content if b.type == "tool_use"]
                for call in calls:
                    on_event(f"Using {call.name}")
                    tools.append(call.name)
                s.messages.append({"role": "user", "content": [self._run(s, c) for c in calls]})
                continue

            draft = "\n\n".join(b.text for b in response.content if b.type == "text").strip()
            on_event("Checking the answer")
            issues = check_answer(draft, s.evidence, s.sources, s.user_texts, s.evidence[first_new:])
            if draft:
                try:
                    more, used = review_answer(self.client, self.model, question, draft, s.evidence, s.sources)
                except ReviewFailed as e:
                    found.extend([*issues, Issue("review_failed", "", str(e))])
                    return reply(WITHHELD, "withheld")
                issues += more
                usages.extend(used)
            if not issues:
                self._state = s
                return reply(draft, "revised" if revisions else "passed")
            found.extend(issues)
            if revisions == MAX_REVISIONS:
                return reply(WITHHELD, "withheld")
            revisions += 1
            on_event("Correcting the answer")
            s.messages.append({"role": "user", "content": _feedback(issues)})

    def _call(self, messages: list[Any]) -> anthropic.types.beta.BetaMessage:
        return self.client.beta.messages.create(
            model=self.model, max_tokens=16000, system=SYSTEM_PROMPT, tools=self._tools, messages=messages,
            output_config={"effort": "medium"}, cache_control={"type": "ephemeral"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )

    @staticmethod
    def _run(s: _State, call: Any) -> dict[str, Any]:
        try:
            result = run_tool(call.name, call.input)
        except ToolError as e:
            return {"type": "tool_result", "tool_use_id": call.id, "content": str(e), "is_error": True}
        if call.name == "search_knowledge":
            result = {**result, "passages": [_register(s.sources, p) for p in result["passages"]]}
        e = Evidence(f"T{len(s.evidence) + 1}", call.name, dict(call.input), result)
        s.evidence.append(e)
        return {"type": "tool_result", "tool_use_id": call.id, "content": json.dumps(result, ensure_ascii=False)}


def _register(sources: list[Source], passage: dict[str, Any]) -> dict[str, Any]:
    """Give a passage a citation id, reusing it if the passage was found before."""
    new = Source(f"S{len(sources) + 1}", passage["citation"], passage["text"], passage.get("url", ""))
    for old in sources:
        if replace(old, id="") == replace(new, id=""):
            return {"id": old.id, **passage}
    sources.append(new)
    return {"id": new.id, **passage}


def _feedback(issues: list[Issue]) -> str:
    lines = [f"- {i.rule}: {json.dumps(i.quote, ensure_ascii=False) + ' ' if i.quote else ''}{i.reason}"
             for i in issues]
    return ("[Automated check, not the player] The player has not seen your draft, because of these problems:\n"
            + "\n".join(lines) + "\nReply with the complete corrected answer. Call tools if you need to.")
