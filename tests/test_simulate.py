from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from lottery.odds import expected_value
from lottery.rules import BonusDraw, MainDraw, load_game
from lottery.simulate import draw_balls, simulate

WHEEL = [(1, 2, 3, 4, 5, 6), (1, 2, 3, 7, 8, 9), (4, 5, 6, 7, 8, 9)]


def test_draws_are_valid_and_uniform(rules):
    main, bonus = draw_balls(rules, 100_000, np.random.default_rng(1))
    balls = np.sort(np.hstack([main, bonus]), axis=1)
    assert balls.shape == (100_000, 7)
    assert (np.diff(balls, axis=1) > 0).all()  # no repeats within a draw
    assert balls.min() == 1 and balls.max() == 59
    expected = 100_000 * 6 / 59
    counts = np.bincount(main.ravel(), minlength=60)[1:]
    assert abs(counts - expected).max() < 5 * (expected * 53 / 59) ** 0.5
    expected_bonus = 100_000 / 59
    assert abs(np.bincount(bonus.ravel(), minlength=60)[1:] - expected_bonus).max() < 5 * expected_bonus ** 0.5


def test_simulation_agrees_with_exact_odds(rules):
    s = simulate(rules, WHEEL, entries=200_000, seed=1)
    assert s.rounds == 400_000
    for m in s.matches[:3]:  # 2+, 3+, 4+: enough wins for the comparison to mean something
        assert abs(m.z_score) < 4
    for t in s.tiers:
        if t.expected_wins > 1000:
            assert t.wins == pytest.approx(t.expected_wins, rel=0.1)


def test_bonus_tiers_and_return_on_a_small_game(rules):
    """A 3-from-8 game makes the rare tiers and the average return measurable."""
    tiers = tuple(replace(t, main=m) for t, m in zip(rules.tiers[:3], (3, 2, 2)))
    tiers = tuple(replace(t, prize=replace(t.prize, amount=a)) for t, a in zip(tiers, (None, 10, 5)))
    small = replace(rules, main=MainDraw(8, 3, 3), tiers=tiers)
    s = simulate(small, [(1, 2, 3)], entries=200_000, seed=2)
    for t in s.tiers:
        assert t.wins == pytest.approx(t.expected_wins, rel=0.03)
    assert s.average_return == pytest.approx(float(expected_value(small).expected_return), rel=0.02)


def test_seed_makes_it_repeatable(rules):
    assert simulate(rules, WHEEL, 1000, seed=3) == simulate(rules, WHEEL, 1000, seed=3)
    assert simulate(rules, WHEEL, 1000, seed=3) != simulate(rules, WHEEL, 1000, seed=4)


def test_old_rules_have_one_round():
    old = load_game("uk-lotto").rules_on(date(2025, 1, 1))
    assert simulate(old, WHEEL, 1000).rounds == 1000


def test_too_many_numbers_for_an_exact_figure(rules):
    lines = [tuple(range(i, i + 6)) for i in range(1, 25, 6)]
    assert all(m.exact is None and m.z_score is None for m in simulate(rules, lines, 100).matches)


def test_bad_input_is_rejected(rules):
    separate = replace(rules, bonus=BonusDraw("separate_pool", 2, 12, 2))
    for r, lines, entries in [(rules, [], 10), (rules, WHEEL * 2, 10), (rules, WHEEL, 0),
                              (rules, WHEEL, 10**9), (separate, WHEEL, 10)]:
        with pytest.raises(ValueError):
            simulate(r, lines, entries)
