"""Monte Carlo simulation of fair draws, to sanity-check the exact maths.

The exact figures come from ``odds.py`` and ``coverage.py``. A simulation only
estimates them, and says nothing about which numbers will come up.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import sqrt

import numpy as np

from lottery.coverage import MAX_SELECTION, probability_at_least
from lottery.groups import check_line
from lottery.odds import tier_probability
from lottery.rules import RuleVersion

MAX_WORK = 200_000_000   # entries x rounds x lines
BATCH_ROUNDS = 50_000


@dataclass(frozen=True)
class TierResult:
    name: str
    wins: int                    # winning lines, over all rounds
    expected_wins: float


@dataclass(frozen=True)
class MatchResult:
    """At least one line matching ``match`` or more main numbers, per round."""

    match: int
    observed: float
    exact: Fraction | None       # None when the lines use too many numbers to enumerate
    standard_error: float | None # of the observed rate, from the exact probability

    @property
    def z_score(self) -> float | None:
        if self.exact is None or not self.standard_error:
            return None
        return (self.observed - float(self.exact)) / self.standard_error


@dataclass(frozen=True)
class SimulationResult:
    entries: int                 # simulated draw entries
    rounds: int                  # entries x rounds per line
    lines: int
    seed: int
    tiers: tuple[TierResult, ...]
    matches: tuple[MatchResult, ...]
    cost_per_entry: float
    average_return: float        # per entry, jackpot excluded
    losing_share: float          # entries that got back less than they cost
    no_prize_share: float        # entries that won nothing at all


def draw_balls(r: RuleVersion, rounds: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Fair draws without replacement: (main balls, same-pool bonus balls), one row per round."""
    bonus = r.bonus.drawn if r.bonus and r.bonus.mode == "same_pool" else 0
    size = r.main.drawn + bonus
    # Partial Fisher-Yates shuffle on every row at once.
    balls = np.tile(np.arange(1, r.main.pool + 1, dtype=np.int16), (rounds, 1))
    rows = np.arange(rounds)
    for i in range(size):
        j = rng.integers(i, r.main.pool, size=rounds)
        picked = balls[rows, j].copy()
        balls[rows, j] = balls[:, i]
        balls[:, i] = picked
    return balls[:, :r.main.drawn], balls[:, r.main.drawn:size]


def simulate(r: RuleVersion, lines: Iterable[Iterable[int]], entries: int = 100_000, seed: int = 0) -> SimulationResult:
    """Play the same lines in ``entries`` independent draws."""
    if r.bonus and r.bonus.mode == "separate_pool":
        raise ValueError("Simulation does not support games with a separate bonus pool yet")
    checked = [check_line(r, line) for line in lines]
    if not checked:
        raise ValueError("Give at least one line")
    if len(set(checked)) != len(checked):
        raise ValueError("Duplicate lines")
    if entries < 1:
        raise ValueError("entries must be >= 1")
    per_entry = r.rounds_per_line
    if entries * per_entry * len(checked) > MAX_WORK:
        raise ValueError(f"Too large: entries x rounds x lines must not exceed {MAX_WORK:,}")

    # One row per ball, one column per line: 1 where the line contains the ball.
    has = np.zeros((r.main.pool + 1, len(checked)), dtype=np.int8)
    for column, line in enumerate(checked):
        has[list(line), column] = 1

    rng = np.random.default_rng(seed)
    wins = [0] * len(r.tiers)
    best_counts = np.zeros(r.main.drawn + 1, dtype=np.int64)
    cost = len(checked) * r.price_per_line
    returned = 0.0
    losing = no_prize = 0
    done = 0
    batch = max(1, min(BATCH_ROUNDS, 5_000_000 // len(checked)) // per_entry)
    while done < entries:
        n = min(batch, entries - done)
        main, bonus = draw_balls(r, n * per_entry, rng)
        matched = sum(has[main[:, i]] for i in range(main.shape[1]))
        bonus_hits = sum((has[bonus[:, i]] for i in range(bonus.shape[1])), np.zeros_like(matched))
        best_counts += np.bincount(matched.max(axis=1), minlength=len(best_counts))
        money = np.zeros(n * per_entry)
        prizes = np.zeros(n * per_entry, dtype=np.int64)
        jackpots = np.zeros(n * per_entry, dtype=np.int64)
        for i, tier in enumerate(r.tiers):
            won = matched == tier.main
            if tier.bonus is not None:
                won &= bonus_hits == tier.bonus
            count = won.sum(axis=1)
            wins[i] += int(count.sum())
            prizes += count
            if tier.prize.kind == "fixed":
                money += count * tier.prize.amount
            elif tier.prize.kind == "free_ticket":
                money += count * r.price_per_line
            else:
                jackpots += count
        money = money.reshape(n, per_entry).sum(axis=1)
        prizes = prizes.reshape(n, per_entry).sum(axis=1)
        jackpots = jackpots.reshape(n, per_entry).sum(axis=1)
        returned += float(money.sum())
        losing += int(((money < cost) & (jackpots == 0)).sum())
        no_prize += int((prizes == 0).sum())
        done += n

    rounds = entries * per_entry
    selection = sorted({n for line in checked for n in line})
    matches = []
    for t in range(2, r.main.drawn + 1):
        exact = probability_at_least(r, selection, checked, t) if len(selection) <= MAX_SELECTION else None
        error = sqrt(float(exact * (1 - exact)) / rounds) if exact is not None else None
        matches.append(MatchResult(t, int(best_counts[t:].sum()) / rounds, exact, error))
    return SimulationResult(
        entries=entries, rounds=rounds, lines=len(checked), seed=seed,
        tiers=tuple(TierResult(t.name, w, float(tier_probability(r, t)) * rounds * len(checked))
                    for t, w in zip(r.tiers, wins)),
        matches=tuple(matches),
        cost_per_entry=cost,
        average_return=returned / entries,
        losing_share=losing / entries,
        no_prize_share=no_prize / entries,
    )
