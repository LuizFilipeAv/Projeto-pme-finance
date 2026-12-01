"""Provider request/response mapping with httpx.MockTransport; no real API calls."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from evals.llm.base import Message, ProviderUnavailableError, ToolCall, ToolSpec
from evals.llm.ollama import OllamaProvider

SCHEMA = {
    "type": "object",
    "properties": {
        "start": {"type": "string", "description": "First month (YYYY-MM)."},
        "end": {"type": "string", "description": "Last month (YYYY-MM)."},
        "price_change_pct": {
            "anyOf": [{"type": "number"}, {"type": "null"}],
            "description": "Change of all prices in percent.",
        },
    },
    "required": ["start", "end"],
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_ollama_request_body_and_response_mapping() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/chat"
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "simulate_scenario",
                                "arguments": {"start": "2026-01", "end": "2026-03"},
                            }
                        }
                    ],
                },
                "done_reason": "stop",
                "prompt_eval_count": 321,
                "eval_count": 45,
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(
        model="qwen3:4b",
        base_url="http://localhost:11434/",
        timeout_s=900,
        num_ctx=8192,
        keep_alive="5m",
        client=client,
    )
    messages = [
        Message(role="system", content="rules"),
        Message(role="user", content="q?"),
        Message(
            role="assistant",
            content="",
            tool_calls=[ToolCall(id="c1", name="get_dre", arguments={"month": "2026-01"})],
        ),
        Message(role="tool", content='{"revenue":12345}', name="get_dre", tool_call_id="c1"),
    ]
    tools = [
        ToolSpec(name="simulate_scenario", description="What-if simulation.", parameters=SCHEMA)
    ]

    response = await provider.chat(messages, tools, max_tokens=1234)
    await client.aclose()

    assert bodies == [
        {
            "model": "qwen3:4b",
            "messages": [
                {"role": "system", "content": "rules"},
                {"role": "user", "content": "q?"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"function": {"name": "get_dre", "arguments": {"month": "2026-01"}}}
                    ],
                },
                {
                    "role": "tool",
                    "content": '{"revenue":12345}',
                    "tool_name": "get_dre",
                },
            ],
            "stream": False,
            "think": False,
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "simulate_scenario",
                        "description": "What-if simulation.",
                        "parameters": SCHEMA,
                    },
                }
            ],
            "options": {
                "num_ctx": 8192,
                "temperature": 0,
                "seed": 42,
                "num_predict": 1234,
            },
            "keep_alive": "5m",
        }
    ]
    assert response.text == ""
    assert response.stop == "tool_calls"
    assert response.usage.input_tokens == 321
    assert response.usage.output_tokens == 45
    assert response.tool_calls == [
        ToolCall(
            id="call_0",
            name="simulate_scenario",
            arguments={"start": "2026-01", "end": "2026-03"},
        )
    ]
    assert response.latency_s >= 0


@pytest.mark.anyio
async def test_ollama_maps_text_and_length_stop() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"role": "assistant", "content": "partial"},
                "done_reason": "length",
                "prompt_eval_count": 7,
                "eval_count": 3,
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(client=client)
    response = await provider.chat([Message(role="user", content="q?")], [], max_tokens=3)
    await client.aclose()

    assert response.text == "partial"
    assert response.stop == "length"
    assert (response.usage.input_tokens, response.usage.output_tokens) == (7, 3)
    assert response.tool_calls == []


@pytest.mark.anyio
async def test_ollama_down_explains_how_to_start_it() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(base_url="http://localhost:11434", client=client)
    with pytest.raises(ProviderUnavailableError) as raised:
        await provider.chat([Message(role="user", content="q?")], [], max_tokens=10)
    await client.aclose()

    message = str(raised.value)
    assert "http://localhost:11434" in message
    assert "ollama serve" in message
    assert "ollama pull qwen3:4b" in message
