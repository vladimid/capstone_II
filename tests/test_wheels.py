from math import comb

import pytest

from lottery.wheels import affordable_lines, build_wheel, greedy_wheel

NUMBERS = [3, 7, 12, 18, 23, 29, 34, 41, 47, 55, 56, 57, 58, 59]


def test_full_wheel(rules):
    w = build_wheel(rules, NUMBERS[:10], 6, 6, method="full")
    assert len(w.lines) == len(set(w.lines)) == 210
    assert w.cost == 420
    assert w.check.holds


def test_full_wheel_over_budget_is_refused(rules):
    with pytest.raises(ValueError, match="needs 210 lines, but the limit is 15"):
        build_wheel(rules, NUMBERS[:10], method="full", budget=30)


@pytest.mark.parametrize(("budget", "lines"), [(30, 15), ("1.99", 0), (2, 1), ("29.99", 14)])
def test_affordable_lines(rules, budget, lines):
    assert affordable_lines(rules, budget) == lines


# Smallest possible covering designs C(v, 6, 3).
@pytest.mark.parametrize(("v", "minimum"), [(7, 4), (8, 4), (9, 7)])
def test_optimiser_proves_known_minimum(rules, v, minimum):
    w = build_wheel(rules, NUMBERS[:v], 3, 3, method="optimised")
    assert w.check.holds and w.proven_optimal
    assert len(w.lines) == minimum


@pytest.mark.parametrize("method", ["greedy", "optimised"])
def test_readme_example_ten_numbers_for_thirty_pounds(rules, method):
    w = build_wheel(rules, NUMBERS[:10], 3, 3, method=method, budget=30, time_limit=2)
    assert w.check.holds
    assert 10 <= len(w.lines) <= 15  # 10 is the known minimum
    assert w.cost <= 30


@pytest.mark.parametrize("method", ["greedy", "optimised"])
def test_tight_budget_reports_the_broken_guarantee(rules, method):
    w = build_wheel(rules, NUMBERS[:10], 3, 3, method=method, budget=10, time_limit=2)
    assert len(w.lines) <= 5
    assert not w.check.holds
    assert w.check.counterexample is not None


def test_optimiser_is_never_worse_than_greedy(rules):
    greedy = build_wheel(rules, NUMBERS[:10], 4, 4, method="greedy", max_lines=15)
    best = build_wheel(rules, NUMBERS[:10], 4, 4, method="optimised", max_lines=15, time_limit=2)
    assert best.check.covered >= greedy.check.covered


def test_greedy_is_repeatable(rules):
    assert greedy_wheel(rules, NUMBERS, 3, 3, seed=5) == greedy_wheel(rules, NUMBERS, 3, 3, seed=5)


def test_large_selection_uses_sampling_and_still_covers(rules):
    w = build_wheel(rules, range(1, 19), 3, 6)
    assert w.check.holds
    assert w.check.total == comb(18, 6)


def test_optimiser_refuses_oversized_problems(rules):
    with pytest.raises(ValueError, match="Too large"):
        build_wheel(rules, range(1, 21), method="optimised")


def test_no_affordable_line(rules):
    with pytest.raises(ValueError, match="single line"):
        build_wheel(rules, NUMBERS[:10], budget=1)
