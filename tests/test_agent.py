import json

import pytest
from fake_claude import FakeClaude, review, stop, text, use

from lottery import knowledge
from lottery.agent import MAX_STEPS, AgentError, Conversation

WHEEL = ("generate_reduced_wheel", {"numbers": [3, 7, 12, 18, 23, 29, 34, 41, 47, 55, 56, 59], "budget": 30})
GOOD = "15 lines. Cost £30, average loss £19.07 excluding the jackpot."


@pytest.fixture
def passages(monkeypatch):
    def search(query, scope="theory", **_):
        p = knowledge.Passage("fallacies", "Notes: fallacies", "", "The balls have no memory.", 0.7)
        return knowledge.SearchResult(query, False, (p,), False)
    monkeypatch.setattr(knowledge, "search", search)


def test_answers_with_a_tool():
    fake = FakeClaude([use(WHEEL), text(GOOD)], [review(guarantees=[(3, 3, "T1")])])
    reply = Conversation(fake.client).ask("Build my wheel for £30")
    assert (reply.status, reply.answer, reply.tools) == ("passed", GOOD, ("generate_reduced_wheel",))
    assert reply.costs[0]["cost"] == 30 and reply.costs[0]["average_loss_excluding_jackpot"] == 19.07
    assert (reply.input_tokens, reply.output_tokens) == (300, 30)
    result = fake.agent_requests[1]["messages"][2]["content"][0]
    assert json.loads(result["content"])["guaranteed"] is True


def test_request_shape():
    fake = FakeClaude([text("Hello.")], [review()])
    Conversation(fake.client).ask("Hi")
    body = fake.agent_requests[0]
    assert body["model"] == "claude-opus-5-6" and body["fallbacks"] == "default"
    assert body["cache_control"] == {"type": "ephemeral"}
    assert len(body["tools"]) == 13
    assert not {"thinking", "temperature", "tool_choice"} & set(body)
    assert body["output_config"] == {"effort": "medium"}
    assert fake.review_requests[0]["output_config"]["format"]["type"] == "json_schema"


def test_bad_draft_is_corrected_before_it_is_shown():
    fake = FakeClaude([text("Number 17 is overdue."), text("Number 17 is not overdue.")], [review(), review()])
    reply = Conversation(fake.client).ask("Is 17 overdue?")
    assert (reply.status, reply.answer) == ("revised", "Number 17 is not overdue.")
    assert [i.rule for i in reply.issues] == ["prediction"]
    assert "prediction" in fake.agent_requests[1]["messages"][-1]["content"]


def test_unproved_guarantee_is_withheld_with_the_real_costs():
    draft = text("Guaranteed 4 if 4. " + GOOD)
    fake = FakeClaude([use(WHEEL), draft, draft, draft], [review(guarantees=[(4, 4, "T1")])] * 3)
    reply = Conversation(fake.client).ask("Build my wheel for £30")
    assert reply.status == "withheld" and "4 if 4" not in reply.answer
    assert {i.rule for i in reply.issues} == {"unproved_guarantee"}
    assert reply.costs[0]["cost"] == 30


@pytest.mark.parametrize("reviews", [
    [stop("schema_enforcement_failed")] * 2, [stop("refusal")], [text('{"problems": ')] * 2,
])
def test_no_answer_without_a_review(reviews):
    reply = Conversation(FakeClaude([text("Hello.")], reviews).client).ask("Hi")
    assert reply.status == "withheld" and reply.issues[-1].rule == "review_failed"


def test_review_is_retried_once():
    fake = FakeClaude([text("Hello.")], [stop("schema_enforcement_failed"), review()])
    assert Conversation(fake.client).ask("Hi").status == "passed"


def test_tool_errors_go_back_to_the_model():
    fake = FakeClaude([use(("calculate_odds", {"lines": 0}), ("no_such_tool", {})), text("Sorry.")], [review()])
    Conversation(fake.client).ask("Odds for no lines?")
    results = fake.agent_requests[1]["messages"][2]["content"]
    assert [r["is_error"] for r in results] == [True, True]
    assert "at least 1" in results[0]["content"]


def test_only_cited_sources_are_listed_and_ids_are_reused(passages):
    search = use(("search_knowledge", {"question": "memory"}))
    fake = FakeClaude([search, search, text("The balls have no memory [S1].")], [review()])
    reply = Conversation(fake.client).ask("Do balls remember?")
    assert [(s.id, s.citation) for s in reply.sources] == [("S1", "Notes: fallacies")]
    assert len(json.loads(fake.review_requests[0]["messages"][0]["content"])["sources"]) == 1


def test_history_only_grows():
    fake = FakeClaude([use(WHEEL), text("No cost."), text(GOOD), text("Yes.")], [review()] * 3)
    chat = Conversation(fake.client)
    chat.ask("Build my wheel for £30")
    chat.ask("Thanks?")
    sent = [r["messages"] for r in fake.agent_requests]
    for before, after in zip(sent, sent[1:]):
        assert after[:len(before)] == before


def test_withheld_answer_is_forgotten():
    bad = text("Number 17 is overdue.")
    fake = FakeClaude([bad, bad, bad, text("Hello.")], [review()] * 4)
    chat = Conversation(fake.client)
    assert chat.ask("Is 17 overdue?").status == "withheld"
    assert chat.ask("Hi").status == "passed"
    assert fake.agent_requests[-1]["messages"] == [{"role": "user", "content": "Hi"}]


def test_endless_tool_use_stops():
    fake = FakeClaude([use(("calculate_odds", {}))] * MAX_STEPS)
    reply = Conversation(fake.client).ask("Odds?")
    assert reply.status == "withheld" and reply.issues[-1].rule == "too_many_steps"


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_unfinished_answers_raise(reason):
    with pytest.raises(AgentError):
        Conversation(FakeClaude([stop(reason)]).client).ask("Hi")


@pytest.mark.parametrize("question", ["  ", "x" * 5000])
def test_question_limits(question):
    with pytest.raises(ValueError):
        Conversation(FakeClaude([]).client).ask(question)
