"""Compare wheel strategies on the same selection and target."""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import comb

from lottery.coverage import Line, guarantee_table, normalise_selection, probability_from_table
from lottery.odds import expected_value
from lottery.rules import RuleVersion
from lottery.wheels import affordable_lines, build_wheel, random_lines


@dataclass(frozen=True)
class BenchmarkRow:
    strategy: str
    lines: int
    cost: Fraction
    coverage: Fraction          # share of if_drawn-subsets covered (mean for random)
    guaranteed: bool            # checked exhaustively; for random, True only if every sample passed
    p_match: Fraction           # P(some line matches >= target) in one round (mean for random)
    expected_loss: Fraction     # jackpot excluded
    proven_optimal: bool = False


@dataclass(frozen=True)
class Benchmark:
    selection: Line
    match: int
    if_drawn: int
    rows: tuple[BenchmarkRow, ...]
    skipped: tuple[str, ...]


def run_benchmark(
    r: RuleVersion, numbers: Iterable[int], match: int = 3, if_drawn: int = 3, *,
    budget: float | str | None = None, max_lines: int | None = None,
    samples: int = 20, seed: int = 0, time_limit: float = 10.0,
) -> Benchmark:
    """Full, greedy and optimised wheels against random lines.

    Random lines are measured at the size of the smallest wheel (same spend) and,
    if a limit is given, also when spending the whole limit.
    """
    if samples < 1:
        raise ValueError("samples must be >= 1")
    selection = normalise_selection(r, numbers)
    limits = [n for n in (max_lines, None if budget is None else affordable_lines(r, budget)) if n is not None]
    limit = min(limits) if limits else None
    price = Fraction(str(r.price_per_line))
    loss_per_line = expected_value(r).expected_loss
    rows: list[BenchmarkRow] = []
    skipped: list[str] = []

    def measure(lines: Iterable[Line]) -> tuple[Fraction, bool, Fraction]:
        table = guarantee_table(r, selection, lines, min_match=match)
        check = next(c for c in table if c.match == match and c.if_drawn == if_drawn)
        return check.coverage, check.holds, probability_from_table(r, len(selection), table, match)

    for method in ("greedy", "optimised", "full"):
        try:
            wheel = build_wheel(r, selection, match, if_drawn, method=method, max_lines=limit,
                                seed=seed, time_limit=time_limit)
        except ValueError as e:
            skipped.append(f"{method}: {e}")
            continue
        coverage, holds, p = measure(wheel.lines)
        rows.append(BenchmarkRow(method, len(wheel.lines), wheel.cost, coverage, holds, p,
                                 len(wheel.lines) * loss_per_line, wheel.proven_optimal))

    if rows:
        rng = random.Random(seed)
        smallest = min(row.lines for row in rows)
        possible = comb(len(selection), r.main.picks)
        for count in sorted({smallest, min(limit or smallest, possible)}):
            results = [measure(random_lines(r, selection, count, rng)) for _ in range(samples)]
            rows.append(BenchmarkRow(
                f"random (mean of {samples})", count, count * price,
                sum((c for c, _, _ in results), Fraction(0)) / samples,
                all(h for _, h, _ in results),
                sum((p for _, _, p in results), Fraction(0)) / samples,
                count * loss_per_line,
            ))
    return Benchmark(selection, match, if_drawn, tuple(rows), tuple(skipped))

