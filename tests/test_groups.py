from fractions import Fraction

import pytest

from lottery.groups import divide_numbers, frequency_report, overlap, profile, split_probability


def test_profile(rules):
    p = profile(rules, [29, 30, 1, 2, 3, 59])
    assert p.numbers == (1, 2, 3, 29, 30, 59)
    assert (p.odd, p.even) == (4, 2)
    assert (p.low, p.high) == (4, 2)  # 1-29 is low, 30-59 is high
    assert p.consecutive_runs == ((1, 2, 3), (29, 30))
    assert p.ranges == {"1-10": 3, "11-20": 0, "21-30": 2, "31-40": 0, "41-50": 0, "51-59": 1}
    assert p.total == 124


def test_split_probability_sums_to_one(rules):
    assert sum(split_probability(rules, 30, k) for k in range(7)) == 1
    assert split_probability(rules, 59, 6) == 1


def test_overlap(rules):
    o = overlap(rules, [(1, 2, 3, 4, 5, 6), (4, 5, 6, 7, 8, 9), (10, 11, 12, 13, 14, 15), (6, 5, 4, 3, 2, 1)])
    assert o.shared_counts == {0: 3, 3: 2, 6: 1}
    assert o.max_shared == 6 and o.duplicate_lines == 1
    assert o.average_shared == Fraction(12, 6)
    assert o.usage[4] == 3 and o.distinct_numbers == 15
    assert overlap(rules, [(1, 2, 3, 4, 5, 6)]).average_shared == 0


@pytest.mark.parametrize("seed", [None, 1])
def test_divide_numbers_uses_each_number_once(rules, seed):
    groups = divide_numbers(rules, range(1, 12), 3, seed)
    assert sorted(n for g in groups for n in g) == list(range(1, 12))
    assert sorted(len(g) for g in groups) == [3, 4, 4]


def test_frequency_is_descriptive_and_does_not_change_the_odds(rules):
    f = frequency_report(rules, [(1, 2, 3, 4, 5, 6), (1, 7, 8, 9, 10, 11), (12, 13, 14, 15, 16, 17)])
    one, unseen = f.numbers[0], f.numbers[58]
    assert (one.count, one.draws_since_seen) == (2, 1)
    assert (unseen.count, unseen.draws_since_seen) == (0, None)
    assert sum(n.count for n in f.numbers) == sum(n.expected for n in f.numbers) == 18
    assert f.next_draw_probability == Fraction(6, 59)


@pytest.mark.parametrize("call", [
    lambda r: profile(r, []), lambda r: profile(r, [1, 1]), lambda r: profile(r, [60]),
    lambda r: overlap(r, []), lambda r: overlap(r, [(1, 2)]),
    lambda r: divide_numbers(r, [1, 2], 3), lambda r: frequency_report(r, []),
    lambda r: frequency_report(r, [(1, 2, 3)]),
])
def test_bad_input_is_rejected(rules, call):
    with pytest.raises(ValueError):
        call(rules)
