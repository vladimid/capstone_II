"""Syndicate tools: pool lines, share costs and prizes, compare with playing alone.

Money is handled in whole pence (or cents), so shares always add up exactly.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from lottery.coverage import Line
from lottery.groups import check_line
from lottery.odds import expected_value, jackpot_probability_distinct_lines
from lottery.rules import RuleVersion


def to_minor(amount: str | int | float | Decimal) -> int:
    """Convert pounds to pence, rejecting negative amounts and fractions of a penny."""
    try:
        minor = Decimal(str(amount)) * 100
        whole = int(minor)
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError(f"Not a valid amount: {amount!r}") from None
    if minor != whole or minor < 0:
        raise ValueError(f"Amount must be positive with at most two decimals: {amount!r}")
    return whole


def split_amount(total: int, weights: Mapping[str, int]) -> dict[str, int]:
    """Split a whole amount in proportion to ``weights`` (largest-remainder method).

    The parts always sum to ``total``. Leftover units go to the largest remainders,
    with ties going to whoever is listed first.
    """
    if total < 0:
        raise ValueError("total must not be negative")
    if not weights or any(w <= 0 for w in weights.values()):
        raise ValueError("Every member needs a share greater than zero")
    whole = sum(weights.values())
    parts = {name: total * w // whole for name, w in weights.items()}
    by_remainder = sorted(weights, key=lambda name: -(total * weights[name] % whole))
    for name in by_remainder[: total - sum(parts.values())]:
        parts[name] += 1
    return parts


@dataclass(frozen=True)
class MergedLines:
    lines: tuple[Line, ...]
    removed: int                 # duplicate entries dropped
    saved: Fraction              # their cost


def merge_lines(r: RuleVersion, lines: Iterable[Iterable[int]]) -> MergedLines:
    """Combine members' lines and drop duplicates.

    A duplicate adds no new combination: if it hits the jackpot you only split the
    prize with yourself.
    """
    checked = [check_line(r, line) for line in lines]
    unique = tuple(dict.fromkeys(checked))
    removed = len(checked) - len(unique)
    return MergedLines(unique, removed, removed * Fraction(str(r.price_per_line)))


@dataclass(frozen=True)
class MemberPlan:
    name: str
    share: Fraction              # of the cost and of every prize
    pays: int                    # pence
    lines: tuple[Line, ...]      # lines this member buys and looks after


@dataclass(frozen=True)
class SyndicatePlan:
    members: tuple[MemberPlan, ...]
    lines: tuple[Line, ...]
    cost: int                    # pence
    merged: MergedLines


def plan_syndicate(r: RuleVersion, lines: Iterable[Iterable[int]], shares: Mapping[str, int]) -> SyndicatePlan:
    """Share out the cost and the lines. Prizes belong to the pool, whoever holds the line."""
    merged = merge_lines(r, lines)
    if not merged.lines:
        raise ValueError("Give at least one line")
    cost = len(merged.lines) * to_minor(r.price_per_line)
    pays = split_amount(cost, shares)
    counts = split_amount(len(merged.lines), shares)
    total = sum(shares.values())
    members, start = [], 0
    for name, weight in shares.items():
        end = start + counts[name]
        members.append(MemberPlan(name, Fraction(weight, total), pays[name], merged.lines[start:end]))
        start = end
    return SyndicatePlan(tuple(members), merged.lines, cost, merged)


@dataclass(frozen=True)
class PoolComparison:
    """One member's position alone and in the pool, for the same personal spend."""

    solo_lines: int
    pool_lines: int
    share: Fraction
    solo_jackpot: Fraction       # chance per round
    pool_jackpot: Fraction       # chance per round that the pool wins
    solo_expected_loss: Fraction # jackpot excluded
    pool_expected_loss: Fraction # this member's share of the pool's loss


def compare_with_solo(r: RuleVersion, solo_lines: int, pool_lines: int) -> PoolComparison:
    """Pooling raises the chance of a win and shrinks your part of it by the same factor."""
    if not 1 <= solo_lines <= pool_lines:
        raise ValueError("Need 1 <= solo_lines <= pool_lines")
    share = Fraction(solo_lines, pool_lines)
    loss = expected_value(r).expected_loss
    return PoolComparison(
        solo_lines, pool_lines, share,
        jackpot_probability_distinct_lines(r, solo_lines),
        jackpot_probability_distinct_lines(r, pool_lines),
        solo_lines * loss,
        share * pool_lines * loss,
    )
