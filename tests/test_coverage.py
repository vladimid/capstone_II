from dataclasses import replace
from fractions import Fraction
from itertools import combinations
from math import comb

import pytest

from lottery.coverage import check_guarantee, guarantee_table, normalise_selection, probability_at_least
from lottery.odds import match_distribution
from lottery.rules import MainDraw

SEVEN = range(1, 8)


def without(*missing):
    """Six-number lines on 1..7, each leaving out one number."""
    return [tuple(n for n in SEVEN if n != x) for x in missing]


def test_hand_checked_guarantee(rules):
    # A triple is on a line unless it contains that line's missing number, so
    # four different missing numbers always leave one line intact; three do not.
    assert check_guarantee(rules, SEVEN, without(1, 2, 3, 4), 3, 3).holds
    broken = check_guarantee(rules, SEVEN, without(1, 2, 3), 3, 3)
    assert not broken.holds
    assert broken.counterexample == (1, 2, 3)
    assert (broken.covered, broken.total) == (34, 35)


def test_removing_a_line_is_detected(rules):
    lines = list(combinations(range(1, 9), 6))
    assert check_guarantee(rules, range(1, 9), lines, 6, 6).holds
    broken = check_guarantee(rules, range(1, 9), lines[1:], 6, 6)
    assert broken.counterexample == lines[0]


def test_no_lines_guarantee_nothing(rules):
    check = check_guarantee(rules, SEVEN, [], 1, 6)
    assert check.covered == 0 and not check.holds
    assert probability_at_least(rules, SEVEN, [], 2) == 0


def test_table_agrees_with_single_checks(rules):
    lines = [(1, 2, 3, 4, 5, 6), (3, 4, 5, 6, 7, 8), (1, 2, 5, 7, 8, 9)]
    for row in guarantee_table(rules, range(1, 10), lines):
        assert row == check_guarantee(rules, range(1, 10), lines, row.match, row.if_drawn)


@pytest.mark.parametrize("match", [2, 3, 4, 5, 6])
def test_single_line_probability_matches_odds_engine(rules, match):
    expected = sum(p for m, p in match_distribution(rules).items() if m >= match)
    assert probability_at_least(rules, range(1, 7), [range(1, 7)], match) == expected


def test_full_wheel_jackpot_probability(rules):
    lines = list(combinations(range(1, 10), 6))
    assert probability_at_least(rules, range(1, 10), lines, 6) == Fraction(comb(9, 6), comb(59, 6))


def test_probability_agrees_with_enumerating_every_draw(rules):
    """Independent brute force on a small 6-from-12 game, with overlapping lines."""
    small = replace(rules, main=MainDraw(pool=12, drawn=6, picks=6))
    lines = [(1, 2, 3, 4, 5, 6), (1, 2, 3, 7, 8, 9), (4, 5, 6, 7, 8, 9)]
    for match in range(2, 7):
        wins = sum(any(len(set(d) & set(line)) >= match for line in lines) for d in combinations(range(1, 13), 6))
        assert probability_at_least(small, range(1, 10), lines, match) == Fraction(wins, comb(12, 6))


@pytest.mark.parametrize("numbers", [[1, 2, 3, 4, 5], [1, 1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5], [55, 56, 57, 58, 59, 60], range(1, 22)])
def test_bad_selections_are_rejected(rules, numbers):
    with pytest.raises(ValueError):
        normalise_selection(rules, numbers)


@pytest.mark.parametrize("lines", [[(1, 2, 3)], [(1, 2, 3, 4, 5, 9)], [(1, 1, 2, 3, 4, 5)], [(1, 2, 3, 4, 5, 6), (6, 5, 4, 3, 2, 1)]])
def test_bad_lines_are_rejected(rules, lines):
    with pytest.raises(ValueError):
        check_guarantee(rules, SEVEN, lines, 3, 3)


@pytest.mark.parametrize(("match", "if_drawn"), [(4, 3), (0, 3), (3, 7)])
def test_bad_targets_are_rejected(rules, match, if_drawn):
    with pytest.raises(ValueError):
        check_guarantee(rules, SEVEN, without(1), match, if_drawn)
