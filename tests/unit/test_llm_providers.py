"""Provider request/response mapping with httpx.MockTransport; no real API calls."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from evals.llm import _LimitedProvider, estimate_tokens, get_provider, load_config
from evals.llm.base import (
    DailyLimitReachedError,
    Message,
    ProviderError,
    ProviderUnavailableError,
    RateLimitedError,
    RequestRejectedError,
    ToolCall,
    ToolSpec,
    TransientProviderError,
)
from evals.llm.gemini import GeminiProvider, to_gemini_schema
from evals.llm.ollama import OllamaProvider
from evals.llm.ratelimit import RateLimiter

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

MCP_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "$defs": {
        "Change": {
            "type": "object",
            "title": "Change",
            "properties": {
                "category": {"type": "string", "description": "Category."},
                "pct": {
                    "anyOf": [{"type": "number"}, {"type": "null"}],
                    "description": "Percent.",
                    "default": None,
                },
            },
            "required": ["category"],
            "additionalProperties": False,
        }
    },
    "type": "object",
    "title": "simulate_scenario input",
    "properties": {
        "start": {"type": "string", "description": "Start month."},
        "since": {"type": "string", "format": "date-time", "description": "When."},
        "uri": {"type": "string", "format": "uri", "description": "Ignored format."},
        "changes": {
            "type": "array",
            "items": {"$ref": "#/$defs/Change"},
            "description": "Changes.",
        },
        "price_change_pct": {
            "anyOf": [{"type": "number"}, {"type": "null"}],
            "description": "Percent.",
        },
    },
    "required": ["start"],
    "additionalProperties": False,
}

GEMINI_SCHEMA = {
    "type": "object",
    "properties": {
        "start": {"type": "string", "description": "Start month."},
        "since": {"type": "string", "description": "When.", "format": "date-time"},
        "uri": {"type": "string", "description": "Ignored format."},
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "Category."},
                    "pct": {
                        "type": "number",
                        "description": "Percent.",
                        "nullable": True,
                    },
                },
                "required": ["category"],
            },
            "description": "Changes.",
        },
        "price_change_pct": {
            "type": "number",
            "description": "Percent.",
            "nullable": True,
        },
    },
    "required": ["start"],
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


async def _ollama_body(provider_kwargs: dict[str, Any], max_tokens: int) -> dict[str, Any]:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": "ok"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(client=client, **provider_kwargs)
    await provider.chat([Message(role="user", content="q?")], [], max_tokens=max_tokens)
    await client.aclose()
    return bodies[0]


@pytest.mark.anyio
async def test_ollama_sends_think_false_by_default_and_when_configured() -> None:
    assert (await _ollama_body({}, 100))["think"] is False
    assert (await _ollama_body({"think": False}, 100))["think"] is False
    assert (await _ollama_body({"think": True}, 100))["think"] is True


@pytest.mark.anyio
async def test_ollama_num_predict_is_capped_by_the_configured_limit() -> None:
    assert (await _ollama_body({"num_predict": 1024}, 4096))["options"]["num_predict"] == 1024
    assert (await _ollama_body({"num_predict": 1024}, 300))["options"]["num_predict"] == 300
    assert (await _ollama_body({}, 4096))["options"]["num_predict"] == 4096


@pytest.mark.anyio
async def test_ollama_timeout_is_an_explicit_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(model="qwen3:4b-instruct", timeout_s=600, client=client)
    with pytest.raises(ProviderError, match=r"timed out.*timeout_s=600.*qwen3:4b-instruct"):
        await provider.chat([Message(role="user", content="q?")], [], max_tokens=10)
    await client.aclose()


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


def test_to_gemini_schema_inlines_refs_and_drops_unsupported_keys() -> None:
    assert to_gemini_schema(MCP_SCHEMA) == GEMINI_SCHEMA


def test_to_gemini_schema_rejects_unsupported_unions() -> None:
    schema = {"type": "object", "anyOf": [{"type": "object"}, {"type": "number"}]}
    with pytest.raises(ProviderError, match="anyOf"):
        to_gemini_schema(schema)


@pytest.mark.anyio
async def test_gemini_request_mapping_key_header_and_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/v1beta/models/gemini-3.5-flash-lite:generateContent"
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "test-key" not in str(request.url)
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {"text": "Done."},
                                {
                                    "functionCall": {
                                        "id": "fc-1",
                                        "name": "get_cash_flow",
                                        "args": {"start": "2026-01"},
                                    }
                                },
                            ],
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {"promptTokenCount": 900, "candidatesTokenCount": 30},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = GeminiProvider(client=client)
    messages = [
        Message(role="system", content="rules"),
        Message(role="user", content="q?"),
        Message(
            role="assistant",
            content="",
            tool_calls=[ToolCall(id="fc-0", name="get_dre", arguments={"month": "2026-01"})],
        ),
        Message(role="tool", content='{"revenue":12345}', name="get_dre", tool_call_id="fc-0"),
    ]
    tools = [
        ToolSpec(name="simulate_scenario", description="What-if simulation.", parameters=MCP_SCHEMA)
    ]

    response = await provider.chat(messages, tools, max_tokens=777)
    await client.aclose()

    assert bodies == [
        {
            "contents": [
                {"role": "user", "parts": [{"text": "q?"}]},
                {
                    "role": "model",
                    "parts": [
                        {
                            "functionCall": {
                                "name": "get_dre",
                                "args": {"month": "2026-01"},
                                "id": "fc-0",
                            }
                        }
                    ],
                },
                {
                    "role": "user",
                    "parts": [
                        {
                            "functionResponse": {
                                "name": "get_dre",
                                "response": {"output": '{"revenue":12345}'},
                                "id": "fc-0",
                            }
                        }
                    ],
                },
            ],
            "generationConfig": {"maxOutputTokens": 777, "temperature": 0},
            "systemInstruction": {"parts": [{"text": "rules"}]},
            "tools": [
                {
                    "functionDeclarations": [
                        {
                            "name": "simulate_scenario",
                            "description": "What-if simulation.",
                            "parameters": GEMINI_SCHEMA,
                        }
                    ]
                }
            ],
        }
    ]
    assert response.text == "Done."
    assert response.stop == "tool_calls"
    assert (response.usage.input_tokens, response.usage.output_tokens) == (900, 30)
    assert response.tool_calls == [
        ToolCall(
            id="fc-1",
            name="get_cash_flow",
            arguments={"start": "2026-01"},
        )
    ]
    assert response.latency_s >= 0


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout(""),
        httpx.ConnectError(
            "failed to reach https://generativelanguage.googleapis.com/v1beta/models/m"
            ":generateContent?key=SECRET-VALUE&alt=json"
        ),
    ],
)
async def test_gemini_transport_failure_is_transient_and_never_shows_the_key(
    monkeypatch: pytest.MonkeyPatch, failure: httpx.HTTPError
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def handler(request: httpx.Request) -> httpx.Response:
        raise failure

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = GeminiProvider(client=client)
    with pytest.raises(TransientProviderError) as raised:
        await provider.chat([Message(role="user", content="q?")], [], max_tokens=10)
    await client.aclose()
    message = str(raised.value)
    assert message.startswith("Gemini request failed: ")
    assert "key=" not in message
    assert "SECRET-VALUE" not in message
    assert "test-key" not in message


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "expected"),
    [(400, RequestRejectedError), (404, RequestRejectedError), (503, TransientProviderError)],
)
async def test_gemini_error_status_maps_to_rejected_or_transient(
    monkeypatch: pytest.MonkeyPatch, status: int, expected: type[Exception]
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(status, json={"error": {}}))
    )
    provider = GeminiProvider(client=client)
    with pytest.raises(expected):
        await provider.chat([Message(role="user", content="q?")], [], max_tokens=10)
    await client.aclose()


@pytest.mark.anyio
async def test_gemini_429_reports_retry_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={
                "error": {
                    "code": 429,
                    "message": "Quota exceeded",
                    "status": "RESOURCE_EXHAUSTED",
                    "details": [{"@type": "google.rpc.RetryInfo", "retryDelay": "12s"}],
                }
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = GeminiProvider(client=client)
    with pytest.raises(RateLimitedError) as raised:
        await provider.chat([Message(role="user", content="q?")], [], max_tokens=10)
    await client.aclose()

    assert raised.value.retry_after_s == 12.0


@pytest.mark.anyio
async def test_gemini_without_key_explains_how_to_set_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    provider = GeminiProvider()
    with pytest.raises(ProviderUnavailableError) as raised:
        await provider.chat([Message(role="user", content="q?")], [], max_tokens=10)

    message = str(raised.value)
    assert "GEMINI_API_KEY" in message
    assert "Google AI Studio" in message


def _config_file(tmp_path: Path, *, gemini_enabled: bool = True) -> Path:
    path = tmp_path / "providers.yaml"
    enabled = str(gemini_enabled).lower()
    path.write_text(
        "\n".join(
            [
                'ollama: {model: "qwen3:4b"}',
                f"gemini: {{enabled: {enabled}, model: gemini-3.5-flash-lite, rpm: 15, rpd: 500}}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def test_load_config_reads_committed_defaults() -> None:
    config = load_config()

    assert config.ollama.model == "qwen3:4b-instruct"
    assert config.ollama.timeout_s == 900
    assert config.ollama.think is False
    assert config.ollama.num_predict == 1024
    assert config.ollama.num_ctx == 16384
    assert config.ollama.keep_alive == "10m"
    assert config.ollama.baseline_context_tokens == 8000
    assert config.gemini.model == "gemini-3.5-flash-lite"
    assert (config.gemini.rpm, config.gemini.rpd, config.gemini.tpm) == (14, 500, 150000)
    assert config.gemini.baseline_context_tokens is None
    assert set(type(config).model_fields) == {"ollama", "gemini"}


def test_load_config_rejects_unknown_key(tmp_path: Path) -> None:
    path = _config_file(tmp_path)
    path.write_text(
        path.read_text(encoding="utf-8") + "unexpected: {model: 'x'}\n", encoding="utf-8"
    )

    with pytest.raises(ProviderError, match="Invalid provider config"):
        load_config(path)


def test_get_provider_wraps_free_tier_provider_with_limiter() -> None:
    provider = get_provider("ollama")

    assert isinstance(provider, _LimitedProvider)
    assert isinstance(provider.provider, OllamaProvider)
    assert (provider.name, provider.model) == ("ollama", "qwen3:4b-instruct")
    assert provider.provider.think is False
    assert provider.provider.num_predict == 1024
    assert isinstance(provider.limiter, RateLimiter)
    assert (provider.limiter.rpm, provider.limiter.rpd) == (None, None)
    assert provider.limiter.state_path.name == "ollama.json"


def test_get_provider_uses_gemini_free_tier_limits() -> None:
    provider = get_provider("gemini", model="gemini-3.5-flash-lite")

    assert isinstance(provider, _LimitedProvider)
    assert isinstance(provider.provider, GeminiProvider)
    assert (provider.limiter.rpm, provider.limiter.rpd) == (14, 500)
    assert provider.limiter.tpm == 150000
    assert provider.limiter.state_path.name == "gemini.json"


def test_get_provider_rejects_disabled_and_unknown_providers(tmp_path: Path) -> None:
    with pytest.raises(ProviderUnavailableError, match="disabled"):
        get_provider("gemini", config_path=_config_file(tmp_path, gemini_enabled=False))
    with pytest.raises(ProviderError, match="Unknown provider"):
        get_provider("nonexistent")


def _quota_429(quota_id: str) -> httpx.Response:
    return httpx.Response(
        429,
        json={
            "error": {
                "code": 429,
                "status": "RESOURCE_EXHAUSTED",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [
                            {
                                "quotaMetric": "generativelanguage.googleapis.com/generate_content",
                                "quotaId": quota_id,
                            }
                        ],
                    },
                    {"@type": "google.rpc.RetryInfo", "retryDelay": "30s"},
                ],
            }
        },
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "quota_id", ["GenerateRequestsPerDayPerProjectPerModel-FreeTier", "requests_per_day"]
)
async def test_gemini_daily_quota_429_is_a_daily_limit(
    monkeypatch: pytest.MonkeyPatch, quota_id: str
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: _quota_429(quota_id)))
    with pytest.raises(DailyLimitReachedError):
        await GeminiProvider(client=client).chat(
            [Message(role="user", content="q?")], [], max_tokens=10
        )
    await client.aclose()


@pytest.mark.anyio
async def test_gemini_per_minute_quota_429_stays_retryable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    quota_id = "GenerateContentInputTokensPerModelPerMinute-FreeTier"
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _: _quota_429(quota_id)))
    with pytest.raises(RateLimitedError) as raised:
        await GeminiProvider(client=client).chat(
            [Message(role="user", content="q?")], [], max_tokens=10
        )
    await client.aclose()
    assert raised.value.retry_after_s == 30.0


def test_estimate_tokens_uses_two_characters_per_token() -> None:
    messages = [
        Message(role="system", content="a" * 100),
        Message(
            role="assistant",
            content="b" * 50,
            tool_calls=[ToolCall(id="1", name="t", arguments={})],
        ),
        Message(role="tool", content="c" * 30, tool_call_id="1", name="t"),
    ]
    tools = [ToolSpec(name="t", description="d" * 20, parameters={})]
    # 100+2 (empty call list "[]") + 50+4 ("[{}]") + 30+2 + 20+2 (schema "{}") = 210 characters
    assert estimate_tokens(messages, tools) == 210 // 2 + 1


@pytest.mark.anyio
async def test_gemini_request_carries_the_response_schema_only_when_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"parts": [{"text": "{}"}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = GeminiProvider(client=client)
    schema = {
        "type": "object",
        "title": "Verdict",
        "additionalProperties": False,
        "properties": {
            "score": {"type": "integer", "minimum": 1, "title": "Score"},
            "claims": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["score", "claims"],
    }
    messages = [Message(role="user", content="q?")]
    await provider.chat(messages, [], max_tokens=10)
    await provider.chat(messages, [], max_tokens=10, response_schema=schema)
    await client.aclose()

    assert "responseSchema" not in bodies[0]["generationConfig"]
    assert "responseMimeType" not in bodies[0]["generationConfig"]
    config = bodies[1]["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseSchema"] == {
        "type": "object",
        "properties": {
            "score": {"type": "integer"},
            "claims": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["score", "claims"],
    }
