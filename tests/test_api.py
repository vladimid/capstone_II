import pytest
from fake_claude import FakeClaude, review, text
from fastapi.testclient import TestClient

from lottery import api
from lottery.agent import Conversation

AUTH = {"Authorization": "Bearer secret"}


@pytest.fixture
def http(monkeypatch):
    monkeypatch.setenv("LOTTERY_API_TOKEN", "secret")
    monkeypatch.setattr(api, "conversations", api._Store())
    return TestClient(api.app)


def script(monkeypatch, agent, reviewer=()):
    fake = FakeClaude(agent, reviewer)
    monkeypatch.setattr(api, "_new_conversation", lambda: Conversation(fake.client))
    return fake


def test_token_is_required(http, monkeypatch):
    assert http.get("/health").status_code == 200
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic secret"}):
        assert http.get("/v1/tools", headers=headers).status_code == 401
        assert http.post("/v1/tools/calculate_odds", json={}, headers=headers).status_code == 401
        assert http.post("/v1/chat", json={"message": "Hi"}, headers=headers).status_code == 401
    monkeypatch.delenv("LOTTERY_API_TOKEN")
    assert http.get("/v1/tools", headers=AUTH).status_code == 503


def test_tools_without_ai(http):
    assert len(http.get("/v1/tools", headers=AUTH).json()) == 13
    r = http.post("/v1/tools/calculate_odds", json={"lines": 2}, headers=AUTH)
    assert r.status_code == 200 and r.json()["all_lines"]["cost"] == 4
    assert http.post("/v1/tools/calculate_odds", json={"lines": 0}, headers=AUTH).status_code == 422
    assert http.post("/v1/tools/nothing", json={}, headers=AUTH).status_code == 404


def test_chat_remembers_the_conversation(http, monkeypatch):
    fake = script(monkeypatch, [text("Hello."), text("Still here.")], [review(), review()])
    first = http.post("/v1/chat", json={"message": "Hi"}, headers=AUTH).json()
    assert (first["status"], first["answer"]) == ("passed", "Hello.")
    second = http.post("/v1/chat", json={"message": "And?", "conversation_id": first["conversation_id"]}, headers=AUTH)
    assert second.json()["answer"] == "Still here."
    assert len(fake.agent_requests[1]["messages"]) == 3


def test_chat_errors(http, monkeypatch):
    unknown = {"message": "Hi", "conversation_id": "x"}
    assert http.post("/v1/chat", json=unknown, headers=AUTH).status_code == 404
    assert http.post("/v1/chat", json={"message": ""}, headers=AUTH).status_code == 422
    for status, expected in ((401, 503), (429, 503), (500, 502)):
        script(monkeypatch, [status])
        assert http.post("/v1/chat", json={"message": "Hi"}, headers=AUTH).status_code == expected


def test_one_question_at_a_time(http):
    lock = api.conversations.add("busy", Conversation(FakeClaude([]).client))
    with lock:
        r = http.post("/v1/chat", json={"message": "Hi", "conversation_id": "busy"}, headers=AUTH)
    assert r.status_code == 409


def test_old_conversations_are_dropped(monkeypatch):
    monkeypatch.setattr(api, "MAX_CONVERSATIONS", 2)
    store = api._Store()
    store.add("a", None), store.add("b", None)
    store.get("a")
    store.add("c", None)
    assert store.get("b") is None and store.get("a") and store.get("c")
