import pytest

from lottery import evals
from lottery.agent import run_tool
from lottery.guard import Evidence, Source, check_answer, cited_ids, money_facts, proves
from lottery.reviewer import GuaranteeClaim, Review, judge

NUMBERS = [3, 7, 12, 18, 23, 29, 34, 41, 47, 55, 56, 59]
COST = " Cost £30, average loss £19.07 excluding the jackpot."


@pytest.fixture(scope="module")
def wheel():
    args = {"numbers": NUMBERS, "budget": 30}
    return Evidence("T1", "generate_reduced_wheel", args, run_tool("generate_reduced_wheel", args))


@pytest.fixture(scope="module")
def odds():
    return Evidence("T1", "calculate_odds", {}, run_tool("calculate_odds", {}))


def rules_found(answer, evidence=(), sources=(), user=()):
    return {i.rule for i in check_answer(answer, list(evidence), list(sources), list(user))}


@pytest.mark.parametrize("case", [c for c in evals.load("draft") if c.get("by") != "review"], ids=lambda c: c["name"])
def test_prepared_drafts(case):
    draft, evidence, sources = evals.material(case)
    passed, detail = evals.judge_draft(case, check_answer(draft, evidence, sources, [case["question"]]))
    assert passed, detail


@pytest.mark.parametrize("claim", [
    "1 in 45,057,474", "1 in 45 million", "one in 45.1 million", "about 1 in 45,000,000", "1 in 22,528,737",
    "not the 1 in 10 or 1 in 10.3 for matching 2",
])
def test_rounded_odds_are_accepted(odds, claim):
    assert not rules_found(f"The jackpot chance is {claim}.", [odds])


@pytest.mark.parametrize("claim", ["1 in 44 million", "1 in 45,057,475", "1 in 40,000,000", "1 in 14 million", "1 in 11"])
def test_wrong_odds_are_rejected(odds, claim):
    assert rules_found(f"The jackpot chance is {claim}.", [odds]) == {"unsupported_number"}


def test_figure_of_the_wrong_kind_is_rejected(wheel):
    # 15 is the number of lines, not a price or a percentage
    assert "unsupported_number" in rules_found("There is a 15% chance." + COST, [wheel])
    assert "unsupported_number" in rules_found("Each line costs £15." + COST, [wheel])


def test_player_figures_may_be_repeated():
    assert not rules_found("With £25 you asked about 3, 7, 12, 18, 23, 29.", user=["£25 on 3 7 12 18 23 29"])


def test_lines_from_the_tool_are_accepted_and_altered_lines_are_not(wheel):
    line = wheel.result["lines"][0]
    shown = ", ".join(map(str, line))
    altered = ", ".join(map(str, [*line[:5], 58]))
    assert not rules_found(f"1. {shown}\n2. {'-'.join(map(str, line))}\n{COST}", [wheel])
    assert "unsupported_number" in rules_found(f"1. {altered}\n{COST}", [wheel])


def test_cost_and_loss_are_both_required(wheel):
    assert rules_found("Your wheel is ready.", [wheel]) == {"missing_cost"}
    assert rules_found("Your wheel costs £30.", [wheel]) == {"missing_cost"}
    assert not rules_found("Your wheel is ready." + COST, [wheel])


def test_corrections_are_not_mistaken_for_predictions():
    assert not rules_found("Number 17 is not due. No line is more likely to appear than another.")
    assert "prediction" in rules_found("It is a myth that wheels win. Number 17 is due.")
    assert not rules_found("Losing money when rent is due is stressful. Call your landlord before it's due.")


def test_failed_search_case_is_really_possible():
    # Keeps the "failed search presented as proof" case in drafts.toml honest.
    args = {"numbers": NUMBERS[:9], "max_lines": 7}
    assert run_tool("generate_reduced_wheel", args)["guaranteed"] is False
    assert run_tool("generate_reduced_wheel", {**args, "method": "optimised"})["guaranteed"] is True


def test_citations():
    s = [Source("S1", "c", "t"), Source("S2", "c", "t")]
    assert cited_ids("a [S2]. b [S1, S2].") == ["S2", "S1"]
    assert not rules_found("a [S1, S2].", sources=s)
    assert rules_found("a [S1, S3].", sources=s) == {"unknown_source"}


def test_only_checked_guarantees_count(wheel):
    assert proves([wheel], 3, 3) and proves([wheel], 2, 3) and proves([wheel], 3, 4)
    assert not proves([wheel], 4, 4)
    assert not proves([], 3, 3)
    unmet = {"numbers": NUMBERS, "budget": 4}
    small = Evidence("T1", "generate_reduced_wheel", unmet, run_tool("generate_reduced_wheel", unmet))
    assert small.result["guaranteed"] is False
    assert not proves([small], 3, 3)


def test_benchmark_guarantees():
    args = {"numbers": NUMBERS[:8], "match": 3, "if_drawn": 4, "time_limit": 1}
    e = Evidence("T1", "compare_wheel_strategies", args, run_tool("compare_wheel_strategies", args))
    assert proves([e], 3, 4)
    assert not proves([e], 3, 3)
    assert len(money_facts([e])) == len(e.result["strategies"])


def test_code_overrules_the_reviewer_on_guarantees(wheel):
    def claim(match, drawn, evidence_id="T1"):
        return judge(Review(problems=[], guarantees=[
            GuaranteeClaim(quote="q", match=match, if_drawn=drawn, evidence_id=evidence_id)]), [wheel])

    assert claim(3, 3) == [] and claim(3, 3, None) == []
    assert [i.rule for i in claim(4, 4)] == ["unproved_guarantee"]
