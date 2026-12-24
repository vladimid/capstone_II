"""Drive the server the way Claude does: a real MCP client over stdio."""

import asyncio
import json
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from lottery.knowledge import DEFAULT_DIR

TEN = [3, 7, 12, 18, 23, 29, 34, 41, 47, 55]
CSV = """DrawDate,Ball 1,Ball 2,Ball 3,Ball 4,Ball 5,Ball 6,Bonus Ball,Round
2026-07-01,1,2,3,4,5,6,7,1
2026-07-01,1,12,13,14,15,16,17,2
"""  # made-up draws, for testing only


@pytest.fixture(scope="module")
def session_results(tmp_path_factory):
    """One server process for the whole module; returns {name: result} for the calls below."""
    data = tmp_path_factory.mktemp("data")
    (data / "draws").mkdir()
    (data / "kb").mkdir()
    for name in ("sources.toml", "external.toml"):  # lists only: the index is not built here
        (data / "kb" / name).write_bytes((DEFAULT_DIR / name).read_bytes())
    (data / "draws" / "uk_lotto.csv").write_text(CSV)
    calls = {
        "rules_old": ("get_lottery_rules", {"on_date": "2025-01-01"}),
        "rules_new": ("get_lottery_rules", {"on_date": "2026-12-01"}),
        "odds": ("calculate_odds", {"lines": 15, "on_date": "2026-12-01"}),
        "random": ("generate_combinations", {"count": 5, "seed": 1}),
        "full": ("generate_full_wheel", {"numbers": TEN}),
        "full_budget": ("generate_full_wheel", {"numbers": TEN, "budget": 30}),
        "full_huge": ("generate_full_wheel", {"numbers": list(range(1, 21))}),
        "reduced": ("generate_reduced_wheel", {"numbers": TEN, "budget": 30}),
        "tight": ("generate_reduced_wheel", {"numbers": TEN, "budget": 10}),
        "poor": ("generate_reduced_wheel", {"numbers": TEN, "budget": 1}),
        "validate": ("validate_wheel", {"lines": [TEN[:6], TEN[4:]]}),
        "compare": ("compare_wheel_strategies", {"numbers": TEN[:9], "budget": 30, "time_limit": 2}),
        "groups": ("analyse_number_groups", {"lines": [TEN[:6], TEN[4:]]}),
        "simulate": ("simulate_lottery", {"lines": [TEN[:6]], "entries": 1000}),
        "syndicate": ("plan_syndicate", {"lines": [TEN[:6], TEN[4:], TEN[:6]], "shares": {"Ana": 2, "Ben": 1}, "prize": 100}),
        "history": ("get_historical_draws", {"limit": 1, "include_frequency": True}),
        "links": ("search_external_sources", {"topic": "covering designs for wheels"}),
        "kb_unbuilt": ("search_knowledge", {"question": "What is a wheel?"}),
        "bad_line": ("validate_wheel", {"lines": [[1, 2, 3]]}),
    }

    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "lottery.server"],
                                       env={**os.environ, "LOTTERY_DATA_DIR": str(data),
                                            "LOTTERY_KNOWLEDGE_DIR": str(data / "kb")})
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            init = await session.initialize()
            tools = (await session.list_tools()).tools
            return init, tools, {k: await session.call_tool(name, args) for k, (name, args) in calls.items()}

    return asyncio.run(asyncio.wait_for(run(), 60))


@pytest.fixture
def reply(session_results):
    def get(key):
        result = session_results[2][key]
        assert not result.isError, result.content
        return json.loads(result.content[0].text)
    return get


@pytest.fixture
def error(session_results):
    def get(key):
        result = session_results[2][key]
        assert result.isError
        return result.content[0].text
    return get


def test_tools_and_instructions_are_published(session_results):
    init, tools, _ = session_results
    assert init.serverInfo.name == "lottery"
    assert "never work them out yourself" in init.instructions
    assert {t.name for t in tools} >= {
        "get_lottery_rules", "calculate_odds", "generate_combinations", "generate_full_wheel",
        "generate_reduced_wheel", "validate_wheel", "analyse_number_groups", "simulate_lottery", "get_historical_draws",
        "search_knowledge", "search_external_sources"}
    assert all(t.description for t in tools)


def test_rules_follow_the_date(reply):
    assert reply("rules_old")["rounds_per_line"] == 1
    new = reply("rules_new")
    assert new["rounds_per_line"] == 2 and new["effective_from"] == "2026-06-07"
    assert new["verified"] and not new["caveats"]
    assert any("not verified" in c for c in reply("rules_old")["caveats"])


def test_odds(reply):
    r = reply("odds")
    assert r["one_line"]["tiers_per_round"][0]["one_in"] == 45_057_474
    assert r["all_lines"]["cost"] == 30
    assert r["all_lines"]["jackpot_per_round"]["one_in"] == pytest.approx(45_057_474 / 15, abs=0.01)


def test_full_wheel(reply, error):
    r = reply("full")
    assert r["line_count"] == 210 and r["guaranteed"]
    assert len(r["lines"]) == 100 and r["lines_truncated"]
    assert "210 lines costing GBP 420.00" in error("full_budget")
    assert "77,520.00" in error("full_huge")


def test_reduced_wheel_states_only_proven_guarantees(reply, error):
    good, tight = reply("reduced"), reply("tight")
    assert good["guaranteed"] and good["cost"] <= 30 and good["failing_example"] is None
    assert not tight["guaranteed"] and tight["cost"] <= 10 and len(tight["failing_example"]) == 3
    assert "does not allow a single line" in error("poor")


def test_validate_agrees_with_the_lines(reply, error):
    r = reply("validate")
    best = {g["if_drawn"]: g["guaranteed_match"] for g in r["best_guarantee_by_numbers_drawn"]}
    # Every number is on a line, and 6 drawn numbers always put 3 or more on one of the two.
    assert best[1] == 1 and best[6] == 3
    assert "at least 6 numbers" in error("bad_line")


def test_other_tools(reply):
    assert reply("random")["line_count"] == 5
    rows = reply("compare")["strategies"]
    assert {"greedy", "optimised"} <= {r["strategy"] for r in rows}
    assert reply("groups")["overlap"]["most_shared"] == 2
    assert reply("simulate")["rounds"] == 2000
    s = reply("syndicate")
    assert s["duplicate_lines_removed"] == 1 and s["cost"] == 4
    assert sum(m["receives"] for m in s["members"]) == pytest.approx(100)


def test_history(reply):
    h = reply("history")
    assert h["draws_on_file"] == 2 and h["draws"][0]["round"] == 2
    assert h["frequency"]["count_by_number"]["1"] == 2
    assert h["frequency"]["chance_of_any_number_next_draw"]["probability"] == pytest.approx(6 / 59)


def test_knowledge_tools(reply, error):
    assert any("coveringrepository.com" in x["url"] for x in reply("links")["links"])
    assert "lottery kb build" in error("kb_unbuilt")
