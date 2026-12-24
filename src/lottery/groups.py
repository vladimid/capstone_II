"""Describe selections and lines: parity, ranges, runs, overlap, past frequency.

Everything here is descriptive. In a fair draw every line is equally likely, so no
pattern below makes a line better or worse, and past draws do not affect the next one.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import comb

from lottery.coverage import Line
from lottery.rules import RuleVersion

NOT_PREDICTIVE = "Descriptive only: every line is equally likely, and past draws do not affect future ones."


@dataclass(frozen=True)
class NumberProfile:
    numbers: Line
    odd: int
    even: int
    low: int                             # 1 .. pool // 2
    high: int
    ranges: dict[str, int]               # count per block of ten
    consecutive_runs: tuple[Line, ...]   # runs of two or more neighbours
    total: int


@dataclass(frozen=True)
class OverlapReport:
    lines: int
    distinct_numbers: int
    usage: dict[int, int]            # number -> how many lines use it
    shared_counts: dict[int, int]    # shared numbers -> how many pairs of lines
    max_shared: int
    average_shared: Fraction
    duplicate_lines: int


@dataclass(frozen=True)
class NumberFrequency:
    number: int
    count: int
    expected: Fraction
    draws_since_seen: int | None     # None = never seen in this data


@dataclass(frozen=True)
class FrequencyReport:
    draws: int
    numbers: tuple[NumberFrequency, ...]
    next_draw_probability: Fraction  # the same for every number, whatever its history
    note: str = NOT_PREDICTIVE


def _check_numbers(r: RuleVersion, numbers: Iterable[int]) -> Line:
    given = list(numbers)
    result = tuple(sorted(set(given)))
    if not result or len(result) != len(given) or not all(1 <= n <= r.main.pool for n in result):
        raise ValueError(f"Numbers must be different and between 1 and {r.main.pool}: {given}")
    return result


def check_line(r: RuleVersion, numbers: Iterable[int]) -> Line:
    line = _check_numbers(r, numbers)
    if len(line) != r.main.picks:
        raise ValueError(f"A line needs {r.main.picks} numbers: {list(line)}")
    return line


def profile(r: RuleVersion, numbers: Iterable[int]) -> NumberProfile:
    chosen = _check_numbers(r, numbers)
    middle = r.main.pool // 2
    ranges = {}
    for start in range(1, r.main.pool + 1, 10):
        end = min(start + 9, r.main.pool)
        ranges[f"{start}-{end}"] = sum(start <= n <= end for n in chosen)
    runs, run = [], [chosen[0]]
    for n in chosen[1:]:
        if n == run[-1] + 1:
            run.append(n)
        else:
            runs.append(tuple(run))
            run = [n]
    runs.append(tuple(run))
    odd = sum(n % 2 for n in chosen)
    low = sum(n <= middle for n in chosen)
    return NumberProfile(chosen, odd, len(chosen) - odd, low, len(chosen) - low, ranges,
                         tuple(x for x in runs if len(x) > 1), sum(chosen))


def split_probability(r: RuleVersion, group_size: int, count: int) -> Fraction:
    """Chance that exactly ``count`` drawn numbers come from a group of ``group_size``.

    A 3/3 odd/even split is common only because more lines have that shape; each of
    those lines is still exactly as likely as any other.
    """
    if not 0 <= group_size <= r.main.pool:
        raise ValueError(f"group_size must be between 0 and {r.main.pool}")
    if not 0 <= count <= r.main.drawn:
        return Fraction(0)
    return Fraction(comb(group_size, count) * comb(r.main.pool - group_size, r.main.drawn - count),
                    comb(r.main.pool, r.main.drawn))


def overlap(r: RuleVersion, lines: Iterable[Iterable[int]]) -> OverlapReport:
    checked = [check_line(r, line) for line in lines]
    if not checked:
        raise ValueError("Give at least one line")
    usage = Counter(n for line in checked for n in line)
    shared = Counter(len(set(a) & set(b)) for a, b in combinations(checked, 2))
    pairs = sum(shared.values())
    return OverlapReport(
        lines=len(checked),
        distinct_numbers=len(usage),
        usage=dict(sorted(usage.items())),
        shared_counts=dict(sorted(shared.items())),
        max_shared=max(shared, default=0),
        average_shared=Fraction(sum(k * c for k, c in shared.items()), pairs) if pairs else Fraction(0),
        duplicate_lines=len(checked) - len(set(checked)),
    )


def divide_numbers(r: RuleVersion, numbers: Iterable[int], groups: int, seed: int | None = None) -> tuple[Line, ...]:
    """Split a selection into groups whose sizes differ by at most one.

    Without a seed, numbers are dealt out in order, which spreads low and high numbers
    evenly. With a seed, they are shuffled first.
    """
    chosen = list(_check_numbers(r, numbers))
    if not 1 <= groups <= len(chosen):
        raise ValueError(f"groups must be between 1 and {len(chosen)}")
    if seed is not None:
        random.Random(seed).shuffle(chosen)
    return tuple(tuple(sorted(chosen[i::groups])) for i in range(groups))


def frequency_report(r: RuleVersion, draws: Sequence[Iterable[int]]) -> FrequencyReport:
    """Count how often each number appeared; ``draws`` must be oldest first, main balls only.

    All draws must come from the same number pool as ``r``.
    """
    checked = []
    for draw in draws:
        numbers = _check_numbers(r, draw)
        if len(numbers) != r.main.drawn:
            raise ValueError(f"A draw needs {r.main.drawn} numbers: {list(numbers)}")
        checked.append(numbers)
    if not checked:
        raise ValueError("Give at least one draw")
    p = Fraction(r.main.drawn, r.main.pool)
    counts = Counter(n for draw in checked for n in draw)
    last_seen = {n: i for i, draw in enumerate(checked) for n in draw}
    rows = tuple(
        NumberFrequency(n, counts[n], len(checked) * p,
                        len(checked) - 1 - last_seen[n] if n in last_seen else None)
        for n in range(1, r.main.pool + 1)
    )
    return FrequencyReport(len(checked), rows, p)
