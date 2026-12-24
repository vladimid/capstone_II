from datetime import date
from fractions import Fraction
from math import comb

import pytest

from lottery.odds import (
    at_least_one,
    compare_same_draw_vs_separate_draws,
    draw_outcomes,
    expected_value,
    jackpot_probability_distinct_lines,
    match_distribution,
    odds_report,
)
from lottery.rules import load_game, parse_game

TOTAL = 45_057_474  # C(59, 6)


@pytest.fixture
def old_rules():
    return load_game("uk-lotto").rules_on(date(2025, 1, 1))


@pytest.fixture
def new_rules():
    return load_game("uk-lotto").rules_on(date(2026, 12, 1))


def tier(report, name):
    return next(t for t in report.tiers if t.name == name)


def test_total_combinations(old_rules):
    assert draw_outcomes(old_rules) == comb(59, 6) == TOTAL


@pytest.mark.parametrize(
    ("name", "favourable"),
    [
        ("Match 6 (jackpot)", 1),
        ("Match 5 + Bonus", 6),              # 5 of 6 matched, bonus is the 6th ball on the ticket
        ("Match 5", 6 * 53 - 6),             # 312
        ("Match 4", 15 * comb(53, 2)),       # 20,670
        ("Match 3", 20 * comb(53, 3)),       # 468,520
        ("Match 2", 15 * comb(53, 4)),       # 4,392,375
    ],
)
def test_uk_lotto_tier_probabilities(old_rules, name, favourable):
    assert tier(odds_report(old_rules), name).probability == Fraction(favourable, TOTAL)


def test_published_one_in_figures(old_rules):
    report = odds_report(old_rules)
    assert round(tier(report, "Match 6 (jackpot)").one_in) == 45_057_474
    assert round(tier(report, "Match 5 + Bonus").one_in) == 7_509_579
    assert round(tier(report, "Match 5").one_in) == 144_415
    assert round(tier(report, "Match 4").one_in) == 2_180
    assert round(tier(report, "Match 3").one_in, 1) == 96.2
    assert round(tier(report, "Match 2").one_in, 1) == 10.3


def test_match_distribution_sums_to_one(old_rules):
    assert sum(match_distribution(old_rules).values()) == 1


def test_bonus_split_adds_up(old_rules):
    report = odds_report(old_rules)
    both = tier(report, "Match 5").probability + tier(report, "Match 5 + Bonus").probability
    assert both == match_distribution(old_rules)[5]


def test_any_prize_is_sum_of_tiers(old_rules):
    report = odds_report(old_rules)
    assert report.any_prize_per_round == sum(t.probability for t in report.tiers)
    winning_lines = 1 + 6 + 312 + 20_670 + 468_520 + 4_392_375  # 4,881,884
    assert report.any_prize_per_round == Fraction(winning_lines, TOTAL)
    assert round(float(1 / report.any_prize_per_round), 1) == 9.2  # published as "1 in 9.3"


def test_two_rounds_per_line(new_rules):
    report = odds_report(new_rules)
    p = Fraction(1, TOTAL)
    assert report.jackpot_per_round == p
    assert report.jackpot_per_line == 1 - (1 - p) ** 2
    assert report.jackpot_per_line < 2 * p  # can't double exactly: you could win both rounds


def test_distinct_lines_in_one_draw(old_rules):
    assert jackpot_probability_distinct_lines(old_rules, 15) == Fraction(15, TOTAL)
    assert jackpot_probability_distinct_lines(old_rules, TOTAL) == 1
    with pytest.raises(ValueError):
        jackpot_probability_distinct_lines(old_rules, TOTAL + 1)


def test_same_draw_beats_separate_draws_by_a_tiny_margin(old_rules):
    c = compare_same_draw_vs_separate_draws(old_rules, 10)
    assert c.cost == 20.0
    assert c.jackpot_same_draw > c.jackpot_separate_draws
    assert float(c.jackpot_same_draw - c.jackpot_separate_draws) < 1e-12


def test_at_least_one():
    assert at_least_one(Fraction(1, 2), 2) == Fraction(3, 4)
    assert at_least_one(Fraction(1, 2), 0) == 0


def test_expected_value_without_jackpot(old_rules):
    ev = expected_value(old_rules)
    expected = (
        Fraction(6, TOTAL) * 1_000_000
        + Fraction(312, TOTAL) * 1_750
        + Fraction(20_670, TOTAL) * 140
        + Fraction(468_520, TOTAL) * 30
        + Fraction(4_392_375, TOTAL) * 2  # free ticket at £2
    )
    assert ev.expected_return == expected
    assert not ev.jackpot_included
    assert ev.expected_loss > 0
    assert 0 < ev.return_to_player < 1


def test_expected_value_two_rounds_doubles_fixed_prizes(new_rules):
    ev = expected_value(new_rules)
    per_round = (
        Fraction(6, TOTAL) * 1_000_000
        + Fraction(312, TOTAL) * 1_000
        + Fraction(20_670, TOTAL) * 50
        + Fraction(468_520, TOTAL) * 10
        + Fraction(4_392_375, TOTAL) * 1
    )
    assert ev.expected_return == 2 * per_round


def test_expected_value_with_shared_jackpot(new_rules):
    without = expected_value(new_rules).expected_return
    with_jackpot = expected_value(new_rules, jackpot_amount=2_000_000)
    p = Fraction(1, TOTAL)
    assert with_jackpot.expected_return - without == (1 - (1 - p) ** 2) * 2_000_000
    assert any("upper bound" in n for n in with_jackpot.notes)


def test_separate_pool_bonus_euromillions_shape():
    """5 from 50 plus 2 stars from 12: jackpot odds 1 in 139,838,160."""
    game = parse_game({
        "id": "euro-shape", "name": "EuroMillions-shaped test game", "currency": "EUR",
        "versions": [{
            "label": "test", "effective_from": date(2020, 1, 1), "price_per_line": 2.5,
            "main": {"pool": 50, "drawn": 5, "picks": 5},
            "bonus": {"mode": "separate_pool", "pool": 12, "drawn": 2, "picks": 2},
            "tiers": [
                {"name": "5+2", "main": 5, "bonus": 2, "prize": {"kind": "jackpot"}},
                {"name": "5+1", "main": 5, "bonus": 1, "prize": {"kind": "fixed", "amount": 1}},
                {"name": "2+0", "main": 2, "bonus": 0, "prize": {"kind": "fixed", "amount": 1}},
            ],
        }],
    })
    r = game.rules_on(date(2024, 1, 1))
    report = odds_report(r)
    assert report.jackpot_per_round == Fraction(1, 139_838_160)
    assert round(tier(report, "5+1").one_in) == 6_991_908
    assert jackpot_probability_distinct_lines(r, 3) == Fraction(3, 139_838_160)
