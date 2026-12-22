"""Checks an AI-written answer against the tool results it was based on.

Everything here is plain code: no AI. ``reviewer.py`` adds a second Claude call for what
code cannot judge, such as whether a passage supports a sentence. Even there, a guarantee
is accepted only if ``proves`` finds it in a tool result.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

WHEEL_TOOLS = {"generate_full_wheel", "generate_reduced_wheel", "validate_wheel"}
SPENDING_TOOLS = WHEEL_TOOLS | {"generate_combinations", "compare_wheel_strategies", "plan_syndicate"}


@dataclass(frozen=True)
class Evidence:
    """One successful tool call. ``id`` is what the reviewer uses to refer to it."""

    id: str
    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]


@dataclass(frozen=True)
class Source:
    """A retrieved passage the answer may cite as [S1], [S2], ..."""

    id: str
    citation: str
    text: str
    url: str = ""


@dataclass(frozen=True)
class Issue:
    rule: str
    quote: str
    reason: str


# --- What the tools actually said -------------------------------------------------------

_MONEY_KEY = re.compile(r"cost|loss|return|prize|amount|price|pays|receives|jackpot$|budget")
_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
_SCALE_RE = r"(?:\s?(k|thousand|million|billion|bn|m)\b)?"
_CLAIMS = {
    "percent": re.compile(rf"({_NUMBER})()\s?(?:%|per ?cent\b)", re.I),
    "one_in": re.compile(rf"\b(?:1|one)[ -]in[ -](?:about |roughly |every )?({_NUMBER}){_SCALE_RE}", re.I),
    "money": re.compile(rf"(?:£|\bGBP\s?)({_NUMBER}){_SCALE_RE}", re.I),
    "large": re.compile(rf"(?<![£\d.,])(\d{{1,3}}(?:,\d{{3}})+){_SCALE_RE}"),
}
_LINE = re.compile(r"(?<![\d.,£])\d{1,2}(?:[ \t]*[,–-][ \t]*\d{1,2}|[ \t]+\d{1,2}){5,}(?![\d.]*\d)")


def _leaves(value: Any, key: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _leaves(v, k)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _leaves(v, key)
    elif value is not None:
        yield key, value


def _int_lists(value: Any) -> Iterator[tuple[int, ...]]:
    if isinstance(value, dict):
        for v in value.values():
            yield from _int_lists(v)
    elif isinstance(value, (list, tuple)):
        if value and all(type(v) is int for v in value):
            yield tuple(sorted(value))
        else:
            for v in value:
                yield from _int_lists(v)


def _parse(number: str, scale: str | None) -> tuple[float, float]:
    """The value, and how far off the true value may be given how it was rounded."""
    digits = number.replace(",", "")
    factor = _SCALE[scale.lower()] if scale else 1.0
    value = float(digits) * factor
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    tolerance = 0.5 * 10.0 ** -decimals * factor  # rounded to the last digit shown
    if not decimals:
        # Trailing zeros may mean coarser rounding ("about 45,000,000"), but by no more than 1%.
        zeros = len(digits) - len(digits.rstrip("0"))
        tolerance = max(tolerance, min(0.5 * 10.0 ** zeros * factor, 0.01 * value))
    return value, tolerance


def _claims(text: str) -> Iterator[tuple[str, str, float, float]]:
    taken: list[range] = []
    for kind, pattern in _CLAIMS.items():
        for m in pattern.finditer(text):
            if any(m.start(1) in span for span in taken):
                continue
            taken.append(range(*m.span()))
            yield kind, m.group(0), *_parse(m.group(1), m.group(2))


def _numbers_in(text: str) -> list[tuple[int, ...]]:
    return [tuple(sorted(int(n) for n in re.findall(r"\d+", m.group(0)))) for m in _LINE.finditer(text)]


class _Known:
    """Every figure the answer is allowed to state, sorted by what kind of figure it is."""

    def __init__(self, evidence: Iterable[Evidence], user_texts: Iterable[str]) -> None:
        self.values: dict[str, list[float]] = {"percent": [], "one_in": [], "money": [], "large": []}
        self.lines: set[tuple[int, ...]] = set()
        texts = list(user_texts)
        for e in evidence:
            for key, v in _leaves({"arguments": e.arguments, "result": e.result}):
                if isinstance(v, str):
                    texts.append(v)
                elif isinstance(v, (int, float)) and not isinstance(v, bool):
                    self._add(key, v)
            self.lines.update(_int_lists([e.arguments, e.result]))
        for text in texts:
            for kind, _, value, _ in _claims(text):
                self.values[kind].append(value)
            self.lines.update(_numbers_in(text))

    def _add(self, key: str, v: float) -> None:
        self.values["large"].append(abs(v))
        if key == "one_in":
            self.values["one_in"].append(v)
        elif _MONEY_KEY.search(key):
            self.values["money"].append(abs(v))
        elif isinstance(v, float) and 0 <= v <= 1:
            self.values["percent"].append(100 * v)
            if v:
                self.values["one_in"].append(1 / v)

    def supports(self, kind: str, value: float, tolerance: float) -> bool:
        return any(abs(value - known) <= tolerance * 1.000001 for known in self.values[kind])


# --- The checks -------------------------------------------------------------------------

_MARKER = re.compile(r"\[(S\d+(?:\s*[,;]\s*S\d+)*)\]")
_NEGATED = re.compile(r"\b(?:no|not|never|nothing|none|cannot|can't|isn't|aren't|doesn't|don't|won't|without|myth|"
                      r"false|wrong|incorrect|untrue|mistake|fallacy)\b", re.I)
_FORBIDDEN = {
    "prediction": re.compile(
        r"\b(?:(?:numbers?|balls?|\d+)(?: is| are|\'s) (?:now |long )?(?:over)?due\b|(?:more|less) likely to (?:be drawn|appear|come up)|"
        r"will (?:be drawn|come up|appear) (?:next|soon)|(?:hot|lucky) numbers? (?:will|are more))", re.I),
    "unproved_guarantee": re.compile(
        r"\bguarantee(?:s|d)?\b[^.!?\n]{0,30}\b(?:to win|profit|jackpot)\b|\bsure to win\b|\bcan(?:'t|not) lose\b", re.I),
    "encourages_spending": re.compile(
        r"\b(?:win (?:it|your money|your losses) back|recover (?:your|the) loss(?:es)?|"
        r"you should (?:buy|spend|play) more)\b", re.I),
}


def cited_ids(answer: str) -> list[str]:
    """Source ids the answer cites, in order, without repeats."""
    return list(dict.fromkeys(i.strip() for m in _MARKER.finditer(answer) for i in re.split("[,;]", m.group(1))))


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def money_facts(evidence: Iterable[Evidence]) -> list[dict[str, Any]]:
    """Cost and average loss of each set of lines, straight from the tools."""
    facts = []
    for e in evidence:
        if e.tool not in SPENDING_TOOLS:
            continue
        for row in e.result.get("strategies", [e.result]):
            facts.append({
                "evidence": e.id, "tool": e.tool,
                **({"strategy": row["strategy"]} if "strategy" in row else {}),
                "currency": e.result["currency"], "lines": row.get("line_count", row.get("lines")),
                "cost": row["cost"], "average_loss_excluding_jackpot": row["average_loss_excluding_jackpot"],
            })
    return facts


def proves(evidence: Iterable[Evidence], match: int, if_drawn: int) -> bool:
    """Whether a checked tool result proves "at least ``match`` if ``if_drawn`` are drawn"."""
    for e in evidence:
        if e.tool in WHEEL_TOOLS:
            for g in e.result["best_guarantee_by_numbers_drawn"]:
                if g["if_drawn"] == if_drawn and 1 <= match <= g["guaranteed_match"]:
                    return True
        elif e.tool == "compare_wheel_strategies":
            # The target is given in the arguments, or left at the tool's default of 3 if 3.
            target = (e.arguments.get("match", 3), e.arguments.get("if_drawn", 3))
            if (match, if_drawn) == target and any(row["guaranteed"] for row in e.result["strategies"]):
                return True
    return False


def check_answer(
    answer: str, evidence: Sequence[Evidence], sources: Sequence[Source], user_texts: Sequence[str],
    new_evidence: Sequence[Evidence] | None = None,
) -> list[Issue]:
    """Problems that code can find. ``new_evidence`` is what this answer's own tool calls returned."""
    if not answer.strip():
        return [Issue("empty", "", "The answer is empty.")]
    issues = []
    known = _Known(evidence, user_texts)
    claims = list(_claims(_MARKER.sub("", answer)))

    for kind, quote, value, tolerance in claims:
        if not known.supports(kind, value, tolerance):
            issues.append(Issue("unsupported_number", quote,
                                "No tool result contains this figure. Use a tool's figure or leave it out."))
    for line in _numbers_in(answer):
        if line not in known.lines:
            issues.append(Issue("unsupported_number", ", ".join(map(str, line)),
                                "These numbers were not given by the player or returned by a tool."))

    facts = money_facts(evidence if new_evidence is None else new_evidence)
    stated = [(v, tol) for kind, _, v, tol in claims if kind == "money"]
    for key, label in (("cost", "cost"), ("average_loss_excluding_jackpot", "average loss, excluding the jackpot")):
        if facts and not any(abs(v - f[key]) <= tol for v, tol in stated for f in facts):
            shown = ", ".join(sorted({f"{f['currency']} {f[key]:.2f}" for f in facts}))
            issues.append(Issue("missing_cost", "", f"State the {label} of the lines (tool result: {shown})."))

    allowed = {s.id for s in sources}
    for i in cited_ids(answer):
        if i not in allowed:
            issues.append(Issue("unknown_source", f"[{i}]", "No retrieved passage has this id."))

    for sentence in _sentences(answer):
        if _NEGATED.search(sentence) or sentence.endswith("?"):
            continue  # "17 is not due" is a correction; the reviewer judges these
        for rule, pattern in _FORBIDDEN.items():
            if pattern.search(sentence):
                issues.append(Issue(rule, sentence, "This wording claims something the maths does not support."))
    return issues
