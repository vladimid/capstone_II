"""Exact odds, multi-ticket probabilities and expected value.

All probabilities are exact ``Fraction`` values computed from the game rules.
The AI layer may explain these numbers, but never computes them itself.

Assumptions (stated so that explanations can repeat them):
* Every draw is fair and independent; each round of a multi-round line is an
  independent draw.
* Probabilities are for one line unless a function says otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import comb

from lottery.rules import RuleVersion, Tier


@dataclass(frozen=True)
class TierOdds:
    name: str
    probability: Fraction
    prize_kind: str
    prize_amount: float | None

    @property
    def one_in(self) -> float:
        return float(1 / self.probability) if self.probability else float("inf")


@dataclass(frozen=True)
class OddsReport:
    """Odds for one line in one round, plus the per-line view across rounds."""

    game: str
    rules_label: str
    rounds_per_line: int
    tiers: tuple[TierOdds, ...]
    any_prize_per_round: Fraction
    jackpot_per_round: Fraction
    any_prize_per_line: Fraction
    jackpot_per_line: Fraction
    verified: bool
    source: str


def draw_outcomes(r: RuleVersion) -> int:
    """Number of equally likely draw outcomes for the balls the player picks."""
    n = comb(r.main.pool, r.main.drawn)
    if r.bonus and r.bonus.mode == "separate_pool":
        n *= comb(r.bonus.pool, r.bonus.drawn)
    return n


def main_match_probability(r: RuleVersion, matches: int) -> Fraction:
    """P(exactly ``matches`` of the player's main numbers are drawn) — hypergeometric."""
    k, drawn, pool = r.main.picks, r.main.drawn, r.main.pool
    if not 0 <= matches <= min(k, drawn):
        return Fraction(0)
    return Fraction(comb(k, matches) * comb(pool - k, drawn - matches), comb(pool, drawn))


def bonus_match_probability(r: RuleVersion, main_matches: int, bonus_matches: int) -> Fraction:
    """P(exactly ``bonus_matches`` bonus hits | ``main_matches`` main hits)."""
    b = r.bonus
    if b is None:
        return Fraction(1 if bonus_matches == 0 else 0)
    if b.mode == "same_pool":
        # The player's unmatched numbers are all among the balls left after the main draw.
        left = r.main.pool - r.main.drawn
        unmatched = r.main.picks - main_matches
        if not 0 <= bonus_matches <= min(unmatched, b.drawn):
            return Fraction(0)
        return Fraction(comb(unmatched, bonus_matches) * comb(left - unmatched, b.drawn - bonus_matches),
                        comb(left, b.drawn))
    # separate_pool: independent of the main draw.
    if not 0 <= bonus_matches <= min(b.picks, b.drawn):
        return Fraction(0)
    return Fraction(comb(b.picks, bonus_matches) * comb(b.pool - b.picks, b.drawn - bonus_matches),
                    comb(b.pool, b.drawn))


def tier_probability(r: RuleVersion, tier: Tier) -> Fraction:
    p_main = main_match_probability(r, tier.main)
    if tier.bonus is None:
        return p_main
    return p_main * bonus_match_probability(r, tier.main, tier.bonus)


def match_distribution(r: RuleVersion) -> dict[int, Fraction]:
    """P(exactly m main matches) for every m; the values sum to 1."""
    return {m: main_match_probability(r, m) for m in range(min(r.main.picks, r.main.drawn) + 1)}


def at_least_one(p: Fraction, trials: int) -> Fraction:
    """P(at least one success in ``trials`` independent tries with probability ``p``)."""
    if trials < 0:
        raise ValueError("trials must be >= 0")
    return 1 - (1 - p) ** trials


def odds_report(r: RuleVersion) -> OddsReport:
    tiers = tuple(TierOdds(t.name, tier_probability(r, t), t.prize.kind, t.prize.amount) for t in r.tiers)
    any_prize = sum((t.probability for t in tiers), Fraction(0))
    jackpot = sum((t.probability for t in tiers if t.prize_kind == "jackpot"), Fraction(0))
    return OddsReport(
        game=r.game_name,
        rules_label=r.label,
        rounds_per_line=r.rounds_per_line,
        tiers=tiers,
        any_prize_per_round=any_prize,
        jackpot_per_round=jackpot,
        any_prize_per_line=at_least_one(any_prize, r.rounds_per_line),
        jackpot_per_line=at_least_one(jackpot, r.rounds_per_line),
        verified=r.verified,
        source=r.source,
    )


def _jackpot_tier(r: RuleVersion) -> Tier:
    for t in r.tiers:
        if t.prize.kind == "jackpot":
            return t
    raise ValueError(f"{r.game_name} has no jackpot tier")


def jackpot_probability_distinct_lines(r: RuleVersion, lines: int) -> Fraction:
    """P(jackpot in one round) when playing ``lines`` *distinct* lines in that round.

    A draw can match at most one distinct line completely, so the events are
    disjoint and the probability is exactly ``lines / outcomes``. More lines
    raise the chance in direct proportion to the extra cost; nothing makes any
    single line more likely.
    """
    tier = _jackpot_tier(r)
    separate = r.bonus is not None and r.bonus.mode == "separate_pool"
    full_main = r.main.picks == r.main.drawn == tier.main
    full_bonus = not separate or r.bonus.picks == r.bonus.drawn == tier.bonus
    if not (full_main and full_bonus):
        raise ValueError("The distinct-line formula only applies when the jackpot needs every picked number")
    possible_lines = draw_outcomes(r)
    if not 0 <= lines <= possible_lines:
        raise ValueError(f"lines must be between 0 and {possible_lines}")
    return lines * tier_probability(r, tier)


@dataclass(frozen=True)
class StrategyComparison:
    tickets: int
    cost: float
    jackpot_same_draw: Fraction       # N distinct lines in one draw (one round)
    jackpot_separate_draws: Fraction  # 1 line in each of N independent draws (one round each)


def compare_same_draw_vs_separate_draws(r: RuleVersion, tickets: int) -> StrategyComparison:
    """Same spend, two ways: N distinct lines in one draw vs one line in N draws.

    N distinct lines in one draw is always at least as likely to win (no chance of
    "winning twice"), but the difference is tiny when N is small relative to the odds.
    Both cost the same, and the expected loss is the same.
    """
    if tickets < 1:
        raise ValueError("tickets must be >= 1")
    p = tier_probability(r, _jackpot_tier(r))
    return StrategyComparison(
        tickets=tickets,
        cost=tickets * r.price_per_line,
        jackpot_same_draw=jackpot_probability_distinct_lines(r, tickets),
        jackpot_separate_draws=at_least_one(p, tickets),
    )


@dataclass(frozen=True)
class ExpectedValue:
    price: Fraction
    expected_return: Fraction
    jackpot_included: bool
    notes: tuple[str, ...]

    @property
    def expected_loss(self) -> Fraction:
        return self.price - self.expected_return

    @property
    def return_to_player(self) -> float:
        return float(self.expected_return / self.price)


def expected_value(r: RuleVersion, jackpot_amount: float | None = None) -> ExpectedValue:
    """Expected return of one line, using the configured prizes.

    ``jackpot_amount`` is what a *sole* winner would receive; real jackpots are
    split between winners, so including it gives an upper bound. When omitted,
    the jackpot is left out. A free ticket is valued at the line price, which
    overstates it (a free ticket is itself worth less than its price).
    """
    price = Fraction(str(r.price_per_line))
    rounds = r.rounds_per_line
    total = Fraction(0)
    notes = []
    jackpot_included = False
    for t in r.tiers:
        p = tier_probability(r, t)
        if t.prize.kind == "fixed":
            total += rounds * p * Fraction(str(t.prize.amount))
        elif t.prize.kind == "free_ticket":
            total += rounds * p * price
            notes.append(f"{t.name}: free ticket valued at the line price ({price}).")
        elif jackpot_amount is not None:
            jackpot_included = True
            j = Fraction(str(jackpot_amount))
            if r.jackpot_shared_across_rounds:
                total += at_least_one(p, rounds) * j
            else:
                total += rounds * p * j
            notes.append("Jackpot assumes you are the only winner, so this is an upper bound.")
    if not jackpot_included:
        notes.append("Jackpot not included: pass an estimated jackpot to include it.")
    if not r.verified:
        notes.append(f"Prize amounts are not yet verified against official rules (source: {r.source}).")
    return ExpectedValue(price=price, expected_return=total, jackpot_included=jackpot_included, notes=tuple(notes))
