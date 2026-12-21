"""Exhaustive checks on a set of lines: guarantees, coverage, exact odds.

This module is the only place allowed to say that a wheel guarantees something.
It shares no code with the generators in ``wheels.py``, so a generator bug cannot
vouch for itself.

A "t if m" guarantee means: whenever exactly m of the drawn main numbers are among
the numbers you selected, at least one of your lines matches t or more of them.
It says nothing about how likely it is that m of your numbers are drawn.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import comb

from lottery.rules import RuleVersion

Line = tuple[int, ...]

# Exhaustive checks grow very quickly with the size of the selection.
MAX_SELECTION = 20


@dataclass(frozen=True)
class GuaranteeCheck:
    match: int                       # t
    if_drawn: int                    # m
    covered: int                     # m-subsets of the selection with a line matching >= t
    total: int                       # all m-subsets of the selection
    counterexample: Line | None      # a draw that breaks the guarantee, if any

    @property
    def holds(self) -> bool:
        return self.covered == self.total

    @property
    def coverage(self) -> Fraction:
        return Fraction(self.covered, self.total)

    @property
    def label(self) -> str:
        return f"{self.match} if {self.if_drawn}"


def normalise_selection(r: RuleVersion, numbers: Iterable[int]) -> Line:
    """Validate a player's selection and return it sorted."""
    given = list(numbers)
    selection = tuple(sorted(set(given)))
    if len(selection) != len(given):
        raise ValueError("Selected numbers must not repeat")
    if any(not 1 <= n <= r.main.pool for n in selection):
        raise ValueError(f"Selected numbers must be between 1 and {r.main.pool}")
    if len(selection) < r.main.picks:
        raise ValueError(f"Select at least {r.main.picks} numbers")
    if len(selection) > MAX_SELECTION:
        raise ValueError(f"Select at most {MAX_SELECTION} numbers: larger wheels cannot be checked exhaustively")
    return selection


def normalise_lines(r: RuleVersion, selection: Line, lines: Iterable[Iterable[int]]) -> tuple[Line, ...]:
    """Validate lines against the game and selection; duplicates are an error."""
    chosen = set(selection)
    result = []
    for raw in lines:
        given = list(raw)
        line = tuple(sorted(given))
        if len(line) != r.main.picks or len(set(line)) != len(line):
            raise ValueError(f"Line {given} must have {r.main.picks} different numbers")
        if not set(line) <= chosen:
            raise ValueError(f"Line {given} uses numbers outside the selection")
        result.append(line)
    if len(set(result)) != len(result):
        raise ValueError("Duplicate lines")
    return tuple(result)


def _best_match(drawn: Line, line_sets: Sequence[frozenset[int]]) -> int:
    return max((len(s.intersection(drawn)) for s in line_sets), default=0)


def check_guarantee(
    r: RuleVersion, numbers: Iterable[int], lines: Iterable[Iterable[int]], match: int, if_drawn: int
) -> GuaranteeCheck:
    """Test "match if if_drawn" against every possible case."""
    if not 1 <= match <= if_drawn <= r.main.drawn:
        raise ValueError(f"Need 1 <= match <= if_drawn <= {r.main.drawn}")
    selection = normalise_selection(r, numbers)
    line_sets = [frozenset(line) for line in normalise_lines(r, selection, lines)]
    covered = 0
    counterexample = None
    for drawn in combinations(selection, if_drawn):
        if _best_match(drawn, line_sets) >= match:
            covered += 1
        elif counterexample is None:
            counterexample = drawn
    return GuaranteeCheck(match, if_drawn, covered, comb(len(selection), if_drawn), counterexample)


def guarantee_table(
    r: RuleVersion, numbers: Iterable[int], lines: Iterable[Iterable[int]], min_match: int = 2
) -> tuple[GuaranteeCheck, ...]:
    """For each m, the check for every t from ``min_match`` to m, in one pass."""
    selection = normalise_selection(r, numbers)
    line_sets = [frozenset(line) for line in normalise_lines(r, selection, lines)]
    checks = []
    for m in range(min_match, r.main.drawn + 1):
        covered = {t: 0 for t in range(min_match, m + 1)}
        missed: dict[int, Line] = {}
        for drawn in combinations(selection, m):
            best = _best_match(drawn, line_sets)
            for t in covered:
                if best >= t:
                    covered[t] += 1
                else:
                    missed.setdefault(t, drawn)
        total = comb(len(selection), m)
        checks += [GuaranteeCheck(t, m, c, total, missed.get(t)) for t, c in covered.items()]
    return tuple(checks)


def probability_from_table(r: RuleVersion, selection_size: int, table: Iterable[GuaranteeCheck], match: int) -> Fraction:
    """Exact P(at least one line matches >= ``match`` main numbers) in one round.

    Splits every draw by how many drawn numbers fall inside the selection, then
    counts the covered cases. Overlap between lines is therefore fully accounted for.
    """
    rows = {c.if_drawn: c for c in table if c.match == match}
    if set(rows) != set(range(match, r.main.drawn + 1)):
        raise ValueError(f"The table has no complete set of rows for match {match}")
    outside = r.main.pool - selection_size
    favourable = sum(c.covered * comb(outside, r.main.drawn - m) for m, c in rows.items())
    return Fraction(favourable, comb(r.main.pool, r.main.drawn))


def probability_at_least(
    r: RuleVersion, numbers: Iterable[int], lines: Iterable[Iterable[int]], match: int
) -> Fraction:
    """Exact chance, in one round, that at least one line matches ``match`` or more."""
    if not 1 <= match <= r.main.drawn:
        raise ValueError(f"match must be between 1 and {r.main.drawn}")
    selection = tuple(numbers)
    table = guarantee_table(r, selection, lines, min_match=match)
    return probability_from_table(r, len(selection), table, match)
