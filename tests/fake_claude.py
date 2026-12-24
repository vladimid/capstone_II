"""A stand-in for the Claude API: the real SDK, with scripted replies and no network."""

import json

import anthropic
import httpx2


def text(words):
    return {"stop_reason": "end_turn", "content": [{"type": "text", "text": words}]}


def use(*calls):
    return {"stop_reason": "tool_use", "content": [
        {"type": "tool_use", "id": f"tu_{i}_{name}", "name": name, "input": args}
        for i, (name, args) in enumerate(calls)]}


def review(problems=(), guarantees=()):
    return text(json.dumps({
        "problems": [{"rule": r, "quote": q, "reason": "test"} for r, q in problems],
        "guarantees": [{"quote": "g", "match": m, "if_drawn": d, "evidence_id": e} for m, d, e in guarantees]}))


def stop(reason):
    return {"stop_reason": reason, "content": []}


class FakeClaude:
    """``agent`` and ``reviewer`` are the replies each gives, in order."""

    def __init__(self, agent, reviewer=()):
        self.agent, self.reviewer = list(agent), list(reviewer)
        self.agent_requests, self.review_requests = [], []
        self.client = anthropic.Anthropic(api_key="test", max_retries=0, http_client=anthropic.DefaultHttpxClient(
            transport=httpx2.MockTransport(self._handle)))

    def _handle(self, request):
        body = json.loads(request.content)
        is_agent = "tools" in body
        (self.agent_requests if is_agent else self.review_requests).append(body)
        reply = (self.agent if is_agent else self.reviewer).pop(0)
        if isinstance(reply, int):
            return httpx2.Response(reply, json={"type": "error", "error": {"type": "api_error", "message": "no"}})
        return httpx2.Response(200, json={
            "id": "msg", "type": "message", "role": "assistant", "model": body["model"], "stop_sequence": None,
            "usage": {"input_tokens": 100, "output_tokens": 10}, **reply})
