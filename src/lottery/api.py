"""HTTP API. Run with ``uv run lottery serve``.

Every route except /health needs ``Authorization: Bearer <LOTTERY_API_TOKEN>``. The tool routes
use only the maths engine; /v1/chat calls Claude, which costs money.
"""

from __future__ import annotations

import os
import secrets
import threading
import uuid
from collections import OrderedDict
from dataclasses import asdict
from typing import Annotated, Any

import anthropic
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field

from lottery.agent import MAX_QUESTION, AgentError, Conversation, run_tool, tool_definitions

MAX_CONVERSATIONS = 100  # kept in memory; the least recently used is dropped

app = FastAPI(title="Lottery Strategy & Wheeling Assistant", version="0.1.0")


def require_token(
    given: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> None:
    expected = os.environ.get("LOTTERY_API_TOKEN", "")
    if not expected:
        raise HTTPException(503, "The server has no LOTTERY_API_TOKEN set")
    if given is None or not secrets.compare_digest(given.credentials.encode(), expected.encode()):
        raise HTTPException(401, "Missing or wrong token", headers={"WWW-Authenticate": "Bearer"})


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_QUESTION)
    conversation_id: str | None = Field(default=None, description="From an earlier reply, to continue that chat")


class SourceOut(BaseModel):
    id: str
    citation: str
    url: str


class IssueOut(BaseModel):
    rule: str
    quote: str
    reason: str


class ChatResponse(BaseModel):
    conversation_id: str
    status: str = Field(description='"passed", "revised" (corrected before being shown) or "withheld"')
    answer: str
    sources: list[SourceOut]
    costs: list[dict[str, Any]] = Field(description="Cost and average loss of the lines, from the tools")
    tools: list[str]
    issues: list[IssueOut] = Field(description="Problems found in drafts the player was not shown")
    input_tokens: int
    output_tokens: int


class _Store:
    def __init__(self) -> None:
        self._items: OrderedDict[str, tuple[Conversation, threading.Lock]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> tuple[Conversation, threading.Lock] | None:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            return self._items.get(key)

    def add(self, key: str, conversation: Conversation) -> threading.Lock:
        with self._lock:
            lock = threading.Lock()
            self._items[key] = (conversation, lock)
            while len(self._items) > MAX_CONVERSATIONS:
                self._items.popitem(last=False)
            return lock


conversations = _Store()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/tools", dependencies=[Depends(require_token)])
def list_tools() -> list[dict[str, Any]]:
    """The calculation tools and the arguments each one takes."""
    return tool_definitions()


@app.post("/v1/tools/{name}", dependencies=[Depends(require_token)])
def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Run one calculation directly, without AI."""
    if name not in {t["name"] for t in tool_definitions()}:
        raise HTTPException(404, f"No tool called {name}")
    try:
        return run_tool(name, arguments)
    except ToolError as e:
        raise HTTPException(422, str(e)) from None


@app.post("/v1/chat", dependencies=[Depends(require_token)])
def chat(request: ChatRequest) -> ChatResponse:
    """Ask the assistant. The answer has passed the checks, or is withheld."""
    if request.conversation_id is None:
        key, conversation = uuid.uuid4().hex, _new_conversation()
        lock = conversations.add(key, conversation)
    else:
        key = request.conversation_id
        found = conversations.get(key)
        if found is None:
            raise HTTPException(404, "Unknown or expired conversation")
        conversation, lock = found
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "This conversation is still answering the previous question")
    try:
        reply = conversation.ask(request.message)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    except AgentError as e:
        raise HTTPException(502, str(e)) from None
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise HTTPException(503, "The server's Claude credentials were not accepted") from None
    except anthropic.RateLimitError:
        raise HTTPException(503, "Claude is rate limited; try again shortly") from None
    except anthropic.APIStatusError as e:
        raise HTTPException(502, f"Claude returned an error ({e.status_code})") from None
    except anthropic.APIConnectionError:
        raise HTTPException(502, "Could not reach Claude") from None
    finally:
        lock.release()
    return ChatResponse(
        conversation_id=key, status=reply.status, answer=reply.answer,
        sources=[SourceOut(id=s.id, citation=s.citation, url=s.url) for s in reply.sources],
        costs=list(reply.costs), tools=list(reply.tools), issues=[IssueOut(**asdict(i)) for i in reply.issues],
        input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
    )


def _new_conversation() -> Conversation:
    return Conversation()
