"""Gemini thought signatures and 4xx error text, with a fake HTTP transport (no network)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from evals.llm.base import ChatResponse, Message, ProviderError, ToolCall
from evals.llm.gemini import GeminiProvider

pytestmark = pytest.mark.anyio

KEY = "AIzaSyFAKE-test-key-1234"


def _function_call_reply() -> dict[str, Any]:
    parts = [
        {
            "functionCall": {"name": "get_dre", "args": {"month": "2025-01"}},
            "thoughtSignature": "SIG-A",
        },
        {"functionCall": {"name": "get_cash_flow", "args": {"month": "2025-02"}}},
    ]
    return {
        "candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 2},
    }


def _final_reply() -> dict[str, Any]:
    return {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": "42"}]}, "finishReason": "STOP"}
        ],
        "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 1},
    }


def _server(seen: list[dict[str, Any]]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        model_turns = [c for c in body["contents"] if c["role"] == "model"]
        if not model_turns:
            return httpx.Response(200, json=_function_call_reply())
        first_call = next(p for p in model_turns[0]["parts"] if "functionCall" in p)
        if first_call.get("thoughtSignature") != "SIG-A":
            error = {
                "status": "INVALID_ARGUMENT",
                "message": "Function call is missing a thought_signature",
            }
            return httpx.Response(400, json={"error": error})
        return httpx.Response(200, json=_final_reply())

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_tool_loop_echoes_thought_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    seen: list[dict[str, Any]] = []
    provider = GeminiProvider(client=_server(seen))
    messages = [Message(role="user", content="q?")]

    first: ChatResponse = await provider.chat(messages, [], max_tokens=100)
    assert [call.signature for call in first.tool_calls] == ["SIG-A", None]

    messages.append(Message(role="assistant", content=first.text, tool_calls=first.tool_calls))
    for call in first.tool_calls:
        messages.append(Message(role="tool", content="{}", tool_call_id=call.id, name=call.name))
    second = await provider.chat(messages, [], max_tokens=100)

    assert second.text == "42"
    model_parts = next(c for c in seen[1]["contents"] if c["role"] == "model")["parts"]
    assert model_parts[0]["thoughtSignature"] == "SIG-A"
    assert "thoughtSignature" not in model_parts[1]


async def test_tool_loop_without_signature_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    provider = GeminiProvider(client=_server([]))
    messages = [
        Message(role="user", content="q?"),
        Message(
            role="assistant",
            content="",
            tool_calls=[ToolCall(id="call_0", name="get_dre", arguments={"month": "2025-01"})],
        ),
        Message(role="tool", content="{}", tool_call_id="call_0", name="get_dre"),
    ]
    with pytest.raises(ProviderError, match="INVALID_ARGUMENT Function call is missing"):
        await provider.chat(messages, [], max_tokens=100)


async def test_client_error_text_is_truncated_and_never_has_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    message = f"bad request https://x/y?key={KEY}&a=1 " + "x" * 500

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == KEY
        return httpx.Response(
            400, json={"error": {"status": "INVALID_ARGUMENT", "message": message}}
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as info:
        await GeminiProvider(client=client).chat(
            [Message(role="user", content="q")], [], max_tokens=5
        )
    text = str(info.value)
    assert text.startswith("Gemini returned HTTP 400: INVALID_ARGUMENT bad request")
    assert KEY not in text
    assert "key=REDACTED" in text
    assert len(text) < 360


async def test_client_error_without_json_body_keeps_short_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(403, text="nope"))
    )
    with pytest.raises(ProviderError, match=r"^Gemini returned HTTP 403$"):
        await GeminiProvider(client=client).chat(
            [Message(role="user", content="q")], [], max_tokens=5
        )


async def test_parallel_tool_results_share_one_user_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    seen: list[dict[str, Any]] = []
    provider = GeminiProvider(client=_server(seen))
    first = await provider.chat([Message(role="user", content="q?")], [], max_tokens=100)
    messages = [Message(role="user", content="q?")]
    messages.append(Message(role="assistant", content="", tool_calls=first.tool_calls))
    for call in first.tool_calls:
        messages.append(Message(role="tool", content="{}", tool_call_id=call.id, name=call.name))
    await provider.chat(messages, [], max_tokens=100)
    contents = seen[1]["contents"]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert len(contents[2]["parts"]) == 2
