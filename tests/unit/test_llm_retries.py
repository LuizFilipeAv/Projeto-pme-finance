from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from mcp.client import Client

from evals.harness import tool_specs
from evals.llm import _LimitedProvider, estimate_tokens
from evals.llm.base import (
    ChatResponse,
    DailyLimitReachedError,
    Message,
    ProviderError,
    RateLimitedError,
    ServerError,
    ToolSpec,
    Usage,
)
from evals.llm.gemini import to_gemini_schema
from evals.llm.ratelimit import RateLimiter
from pme_finance_mcp.server.app import build_server


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


OK = ChatResponse(text="ok", stop="end", usage=Usage(input_tokens=1, output_tokens=1), latency_s=0)
MESSAGES = [Message(role="user", content="hi")]


class Scripted:
    name = "fake"
    model = "fake-1"

    def __init__(self, outcomes: list[Exception | ChatResponse]) -> None:
        self.outcomes = outcomes
        self.calls = 0
        self.schemas: list[dict[str, Any] | None] = []

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        self.schemas.append(response_schema)
        outcome = self.outcomes[min(self.calls, len(self.outcomes) - 1)]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def wrap(
    provider: Scripted,
    tmp_path: Path,
    sleeps: list[float],
    *,
    retries: int = 3,
    rpd: int | None = None,
) -> _LimitedProvider:
    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    limiter = RateLimiter(None, rpd, tmp_path / "state.json")
    return _LimitedProvider(
        provider, limiter, retries=retries, sleep=fake_sleep, jitter=lambda: 0.5
    )


@pytest.mark.anyio
async def test_rate_limit_waits_retry_after_then_succeeds(tmp_path: Path) -> None:
    provider = Scripted([RateLimitedError(38), RateLimitedError(10), OK])
    sleeps: list[float] = []

    result = await wrap(provider, tmp_path, sleeps).chat(MESSAGES, [], max_tokens=10)

    assert result.text == "ok"
    assert sleeps == [38.5, 10.5]
    assert provider.calls == 3


@pytest.mark.anyio
async def test_server_error_backs_off_exponentially_then_succeeds(tmp_path: Path) -> None:
    provider = Scripted([ServerError(503), ServerError(503), OK])
    sleeps: list[float] = []

    result = await wrap(provider, tmp_path, sleeps).chat(MESSAGES, [], max_tokens=10)

    assert result.text == "ok"
    assert sleeps == [2.5, 4.5]


@pytest.mark.anyio
async def test_retries_exhausted_raises_the_error(tmp_path: Path) -> None:
    provider = Scripted([RateLimitedError(5)])
    sleeps: list[float] = []

    with pytest.raises(RateLimitedError):
        await wrap(provider, tmp_path, sleeps, retries=2).chat(MESSAGES, [], max_tokens=10)

    assert provider.calls == 3
    assert len(sleeps) == 2


@pytest.mark.anyio
async def test_other_errors_are_not_retried(tmp_path: Path) -> None:
    provider = Scripted([ProviderError("bad request")])
    sleeps: list[float] = []

    with pytest.raises(ProviderError):
        await wrap(provider, tmp_path, sleeps).chat(MESSAGES, [], max_tokens=10)

    assert provider.calls == 1
    assert sleeps == []


@pytest.mark.anyio
async def test_daily_limit_stops_without_retry(tmp_path: Path) -> None:
    provider = Scripted([OK])
    sleeps: list[float] = []
    limiter_state = tmp_path / "state.json"
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
    limiter_state.write_text(json.dumps({"date": today, "count": 1}) + "\n", encoding="utf-8")

    with pytest.raises(DailyLimitReachedError):
        await wrap(provider, tmp_path, sleeps, rpd=1).chat(MESSAGES, [], max_tokens=10)

    assert provider.calls == 0
    assert sleeps == []


@pytest.mark.anyio
async def test_every_catalog_tool_schema_converts_for_gemini(demo_dir: Path) -> None:
    async with Client(build_server(demo_dir)) as mcp:
        specs = await tool_specs(mcp)

    assert specs
    for spec in specs:
        schema = to_gemini_schema(spec.parameters)
        assert "anyOf" not in str(schema), spec.name


def test_decimal_or_string_union_becomes_nullable_number() -> None:
    schema = {
        "type": "object",
        "properties": {
            "pct": {"anyOf": [{"type": "number"}, {"type": "string"}, {"type": "null"}]}
        },
    }

    assert to_gemini_schema(schema)["properties"]["pct"] == {"type": "number", "nullable": True}


@pytest.mark.anyio
async def test_limited_provider_forwards_response_schema_without_changing_the_estimate(
    tmp_path: Path,
) -> None:
    provider = Scripted([OK])
    tokens: list[int] = []

    class SpyLimiter(RateLimiter):
        async def acquire(self, tokens_used: int = 0) -> None:
            tokens.append(tokens_used)
            await super().acquire(tokens_used)

    wrapped = _LimitedProvider(provider, SpyLimiter(None, None, tmp_path / "state.json"))
    schema = {"type": "object", "properties": {"score": {"type": "integer"}}}

    await wrapped.chat(MESSAGES, [], max_tokens=10)
    await wrapped.chat(MESSAGES, [], max_tokens=10, response_schema=schema)

    assert provider.schemas == [None, schema]
    assert tokens[0] == tokens[1] == estimate_tokens(MESSAGES, [])
