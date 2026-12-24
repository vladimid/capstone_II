from fractions import Fraction

import pytest

from lottery.syndicate import compare_with_solo, merge_lines, plan_syndicate, split_amount, to_minor

LINES = [(1, 2, 3, 4, 5, n) for n in range(6, 16)]


def test_split_never_loses_a_penny():
    assert split_amount(100, {"a": 1, "b": 1, "c": 1}) == {"a": 34, "b": 33, "c": 33}
    for total in (0, 1, 999, 1_000_001):
        assert sum(split_amount(total, {"a": 3, "b": 7, "c": 11}).values()) == total


@pytest.mark.parametrize("weights", [{}, {"a": 0}, {"a": 2, "b": -1}])
def test_bad_shares_are_rejected(weights):
    with pytest.raises(ValueError):
        split_amount(100, weights)


def test_to_minor():
    assert to_minor("12.34") == 1234
    assert to_minor(2.0) == 200
    for bad in ("1.234", "-1", "abc", "inf", "nan"):
        with pytest.raises(ValueError):
            to_minor(bad)


def test_merge_removes_reordered_duplicates(rules):
    m = merge_lines(rules, [(1, 2, 3, 4, 5, 6), (6, 5, 4, 3, 2, 1), (1, 2, 3, 4, 5, 7)])
    assert m.lines == ((1, 2, 3, 4, 5, 6), (1, 2, 3, 4, 5, 7))
    assert (m.removed, m.saved) == (1, 2)


def test_plan_allocates_every_line_once_and_pays_in_full(rules):
    plan = plan_syndicate(rules, LINES, {"Ana": 5, "Ben": 3, "Cy": 2})
    assert [len(m.lines) for m in plan.members] == [5, 3, 2]
    assert [m.pays for m in plan.members] == [1000, 600, 400]
    assert [line for m in plan.members for line in m.lines] == list(plan.lines)
    assert sum(m.pays for m in plan.members) == plan.cost == 2000


def test_more_members_than_lines(rules):
    plan = plan_syndicate(rules, LINES[:1], {"a": 1, "b": 1, "c": 1})
    assert sum(len(m.lines) for m in plan.members) == 1
    assert sum(m.pays for m in plan.members) == 200


def test_pooling_does_not_change_the_average(rules):
    c = compare_with_solo(rules, 2, 20)
    assert c.pool_jackpot == 10 * c.solo_jackpot
    assert c.share == Fraction(1, 10)
    assert c.share * c.pool_jackpot == c.solo_jackpot
    assert c.pool_expected_loss == c.solo_expected_loss
