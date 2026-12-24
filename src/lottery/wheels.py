"""Wheel generators: full, greedy and optimised (OR-Tools CP-SAT).

Generators only *aim* at a "match if if_drawn" guarantee. Whether a wheel achieves
it is decided by ``lottery.coverage``. ``build_wheel`` always runs that check.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, islice
from math import comb
from typing import Literal

from ortools.sat.python import cp_model

from lottery.coverage import GuaranteeCheck, Line, check_guarantee, normalise_selection
from lottery.rules import RuleVersion

Method = Literal["full", "greedy", "optimised"]

MAX_FULL_LINES = 50_000
# Limits on (candidate lines x cases each one covers), to keep run time and memory sane.
GREEDY_WORK_LIMIT = 2_000_000
OPTIMISER_WORK_LIMIT = 500_000


@dataclass(frozen=True)
class Wheel:
    selection: Line
    lines: tuple[Line, ...]
    method: str
    cost: Fraction
    check: GuaranteeCheck            # exhaustive result for the requested guarantee
    proven_optimal: bool = False     # the solver proved no better wheel exists for this request


def affordable_lines(r: RuleVersion, budget: float | str) -> int:
    """How many whole lines a budget buys."""
    money = Fraction(str(budget))
    if money < 0:
        raise ValueError("Budget must not be negative")
    return int(money // Fraction(str(r.price_per_line)))


def full_wheel(r: RuleVersion, numbers: Iterable[int]) -> tuple[Line, ...]:
    selection = normalise_selection(r, numbers)
    count = comb(len(selection), r.main.picks)
    if count > MAX_FULL_LINES:
        raise ValueError(f"A full wheel would need {count:,} lines (limit {MAX_FULL_LINES:,})")
    return tuple(combinations(selection, r.main.picks))


def _covered_cases(line: Line, selection: Line, match: int, if_drawn: int) -> Iterable[Line]:
    """Every if_drawn-subset of the selection that ``line`` matches in >= match places."""
    rest = [n for n in selection if n not in line]
    for inside in range(match, min(if_drawn, len(line)) + 1):
        for a in combinations(line, inside):
            for b in combinations(rest, if_drawn - inside):
                yield tuple(sorted(a + b))


def _cases_per_line(v: int, k: int, match: int, if_drawn: int) -> int:
    return sum(comb(k, i) * comb(v - k, if_drawn - i) for i in range(match, min(k, if_drawn) + 1))


def _greedy_once(selection: Line, k: int, match: int, if_drawn: int, max_lines: int, rng: random.Random) -> list[Line]:
    case_bit = {c: 1 << i for i, c in enumerate(combinations(selection, if_drawn))}

    def mask(line: Line) -> int:
        bits = 0
        for case in _covered_cases(line, selection, match, if_drawn):
            bits |= case_bit[case]
        return bits

    # Use every possible line when that is affordable, otherwise a random sample.
    limit = max(200, GREEDY_WORK_LIMIT // _cases_per_line(len(selection), k, match, if_drawn))
    total = comb(len(selection), k)
    if total <= limit:
        candidates = list(combinations(selection, k))
        rng.shuffle(candidates)
    else:
        candidates = list({tuple(sorted(rng.sample(selection, k))) for _ in range(limit)})
        candidates.sort()
        rng.shuffle(candidates)
    masks = {line: mask(line) for line in candidates}

    uncovered = (1 << len(case_bit)) - 1
    chosen: list[Line] = []
    while uncovered and len(chosen) < max_lines:
        best = max(masks, key=lambda line: (masks[line] & uncovered).bit_count())
        if not masks[best] & uncovered:
            # Only possible with a sample: build a line around an uncovered case.
            case = next(c for c, bit in case_bit.items() if bit & uncovered)
            others = [n for n in selection if n not in case]
            best = tuple(sorted((case + tuple(rng.sample(others, max(0, k - len(case)))))[:k]))
            masks[best] = mask(best)
        chosen.append(best)
        uncovered &= ~masks[best]

    if not uncovered:
        # Drop lines made redundant by later choices.
        for line in list(chosen):
            others_mask = 0
            for other in chosen:
                if other != line:
                    others_mask |= masks[other]
            if others_mask.bit_count() == len(case_bit):
                chosen.remove(line)
    return sorted(chosen)


def _rank(r: RuleVersion, selection: Line, lines: Iterable[Line], match: int, if_drawn: int) -> tuple[int, int]:
    """Sort key: more coverage first, then fewer lines."""
    lines = list(lines)
    return (-check_guarantee(r, selection, lines, match, if_drawn).covered, len(lines))


def greedy_wheel(
    r: RuleVersion, numbers: Iterable[int], match: int, if_drawn: int,
    max_lines: int | None = None, seed: int = 0, restarts: int | None = None,
) -> tuple[Line, ...]:
    """Repeatedly add the line covering most uncovered cases; keep the best of several tries.

    Stops as soon as everything is covered, even if the budget allows more lines.
    """
    selection = normalise_selection(r, numbers)
    _validate_target(r, match, if_drawn, max_lines)
    k = r.main.picks
    if max_lines is None:
        max_lines = comb(len(selection), k)
    if restarts is None:
        restarts = 20 if len(selection) <= 10 else 5 if len(selection) <= 12 else 1
    rng = random.Random(seed)
    tries = [_greedy_once(selection, k, match, if_drawn, max_lines, rng) for _ in range(max(1, restarts))]
    return tuple(min(tries, key=lambda lines: _rank(r, selection, lines, match, if_drawn)))


def optimised_wheel(
    r: RuleVersion, numbers: Iterable[int], match: int, if_drawn: int,
    max_lines: int | None = None, seed: int = 0, time_limit: float = 10.0,
) -> tuple[tuple[Line, ...], bool]:
    """Search with CP-SAT, starting from the greedy wheel; returns (lines, proven_optimal).

    If the greedy wheel already covers everything within the limit, minimise the
    number of lines. Otherwise maximise coverage first, then minimise lines.
    """
    selection = normalise_selection(r, numbers)
    _validate_target(r, match, if_drawn, max_lines)
    k = r.main.picks
    candidate_count = comb(len(selection), k)
    if candidate_count * _cases_per_line(len(selection), k, match, if_drawn) > OPTIMISER_WORK_LIMIT:
        raise ValueError("Too large for the optimiser; use the greedy method")
    limit = candidate_count if max_lines is None else min(max_lines, candidate_count)
    start = greedy_wheel(r, selection, match, if_drawn, limit, seed)
    start_rank = _rank(r, selection, start, match, if_drawn)
    total = comb(len(selection), if_drawn)
    can_cover_all = -start_rank[0] == total

    model = cp_model.CpModel()
    use = {line: model.new_bool_var(f"line_{i}") for i, line in enumerate(combinations(selection, k))}
    covering: dict[Line, list] = {case: [] for case in combinations(selection, if_drawn)}
    for line, var in use.items():
        model.add_hint(var, line in start)
        for case in _covered_cases(line, selection, match, if_drawn):
            covering[case].append(var)
    line_count = sum(use.values())
    model.add(line_count <= limit)
    if can_cover_all:
        for vars_ in covering.values():
            model.add_bool_or(vars_)
        model.minimize(line_count)
    else:
        hits = []
        for i, vars_ in enumerate(covering.values()):
            hit = model.new_bool_var(f"case_{i}")
            model.add_bool_or(vars_).only_enforce_if(hit)
            hits.append(hit)
        model.maximize((limit + 1) * sum(hits) - line_count)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.random_seed = seed
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return start, False
    found = tuple(line for line, var in use.items() if solver.value(var))
    if status != cp_model.OPTIMAL and _rank(r, selection, found, match, if_drawn) > start_rank:
        return start, False
    return found, status == cp_model.OPTIMAL


def random_lines(r: RuleVersion, numbers: Iterable[int], count: int, rng: random.Random) -> tuple[Line, ...]:
    """``count`` different random lines from the selection (the benchmark baseline)."""
    selection = normalise_selection(r, numbers)
    possible = comb(len(selection), r.main.picks)
    if not 0 <= count <= possible:
        raise ValueError(f"count must be between 0 and {possible}")
    picks = set(rng.sample(range(possible), count))
    everything = combinations(selection, r.main.picks)
    return tuple(line for i, line in enumerate(islice(everything, possible)) if i in picks)


def _validate_target(r: RuleVersion, match: int, if_drawn: int, max_lines: int | None) -> None:
    if not 1 <= match <= if_drawn <= r.main.drawn or match > r.main.picks:
        raise ValueError(f"Need 1 <= match <= if_drawn <= {r.main.drawn}")
    if max_lines is not None and max_lines < 1:
        raise ValueError("The budget or line limit does not allow a single line")


def build_wheel(
    r: RuleVersion, numbers: Iterable[int], match: int = 3, if_drawn: int = 3, *,
    method: Method = "greedy", budget: float | str | None = None, max_lines: int | None = None,
    seed: int = 0, time_limit: float = 10.0,
) -> Wheel:
    """Generate a wheel within the limits and check its guarantee exhaustively."""
    selection = normalise_selection(r, numbers)
    limits = [n for n in (max_lines, None if budget is None else affordable_lines(r, budget)) if n is not None]
    limit = min(limits) if limits else None
    _validate_target(r, match, if_drawn, limit)
    proven = False
    if method == "full":
        needed = comb(len(selection), r.main.picks)
        if limit is not None and needed > limit:
            raise ValueError(f"A full wheel needs {needed:,} lines, but the limit is {limit:,}")
        lines = full_wheel(r, selection)
    elif method == "greedy":
        lines = greedy_wheel(r, selection, match, if_drawn, limit, seed)
    elif method == "optimised":
        lines, proven = optimised_wheel(r, selection, match, if_drawn, limit, seed, time_limit)
    else:
        raise ValueError(f"Unknown method {method!r}")
    return Wheel(
        selection=selection,
        lines=lines,
        method=method,
        cost=len(lines) * Fraction(str(r.price_per_line)),
        check=check_guarantee(r, selection, lines, match, if_drawn),
        proven_optimal=proven,
    )
