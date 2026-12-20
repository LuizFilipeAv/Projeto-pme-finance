"""Judge request/response handling with a scripted fake provider."""

from pathlib import Path
from typing import Any

import pytest

from evals.golden import GoldenItem, load_golden
from evals.harness import ToolCall, Trace
from evals.judge import JudgeVerdict, default_judge_provider, judge, judge_all, judge_cache_key
from evals.llm.base import (
    ChatResponse,
    DailyLimitReachedError,
    Message,
    ProviderError,
    ProviderUnavailableError,
    RequestRejectedError,
    ServerError,
    ToolSpec,
    TransientProviderError,
    Usage,
)

VERDICT = (
    '{"score": 4, "rationale": "Correct and grounded, misses the tax effect.",'
    ' "unsupported_claims": ["Receita cresceu 10%"]}'
)


class FakeProvider:
    name = "fake"
    model = "fake-judge"

    def __init__(self, text: str, *, unavailable: bool = False) -> None:
        self.text = text
        self.unavailable = unavailable
        self.requests: list[tuple[list[Message], list[ToolSpec], int]] = []
        self.schemas: list[dict[str, Any] | None] = []

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        self.requests.append((messages, tools, max_tokens))
        self.schemas.append(response_schema)
        if self.unavailable:
            raise ProviderUnavailableError("no key")
        return ChatResponse(
            text=self.text,
            stop="end",
            usage=Usage(input_tokens=2_000, output_tokens=100),
            latency_s=0.1,
        )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _trace(mode: str = "tools") -> Trace:
    item = load_golden()[0]
    return Trace(
        question_id=item.id,
        model="m",
        mode=mode,
        repeat=0,
        final_text="A receita foi R$ 123,45.",
        tool_calls=[
            ToolCall(
                name="get_dre",
                arguments={"month": "2026-01"},
                output='{"revenue": 12345}',
                is_error=False,
            )
        ]
        if mode == "tools"
        else [],
    )


@pytest.mark.anyio
async def test_judge_sends_rubric_and_tool_outputs_and_parses_verdict() -> None:
    item = load_golden()[0]
    fake = FakeProvider(f"```json\n{VERDICT}\n```")
    result = await judge(fake, item, _trace())
    assert result is not None
    assert result.verdict == JudgeVerdict(
        score=4,
        rationale="Correct and grounded, misses the tax effect.",
        unsupported_claims=["Receita cresceu 10%"],
    )
    assert (result.input_tokens, result.output_tokens, result.cost_usd) == (2_000, 100, "0")
    messages, tools, max_tokens = fake.requests[0]
    assert tools == []
    assert max_tokens == 4_000
    assert [m.role for m in messages] == ["system", "user"]
    prompt = messages[1].content
    assert item.rubric in prompt
    assert item.question in prompt
    assert '{"revenue": 12345}' in prompt
    assert "get_dre" in prompt
    assert "A receita foi R$ 123,45." in prompt
    assert "thinking" not in prompt.lower()


@pytest.mark.anyio
async def test_judge_baseline_says_no_tools_were_used() -> None:
    item = load_golden()[0]
    fake = FakeProvider(VERDICT)
    await judge(fake, item, _trace("baseline"))
    prompt = fake.requests[0][0][1].content
    assert "No tools were used" in prompt
    assert "raw company data" in prompt


@pytest.mark.anyio
async def test_judge_is_skipped_without_provider_or_when_unavailable() -> None:
    item = load_golden()[0]
    assert await judge(None, item, _trace()) is None
    assert await judge(FakeProvider("", unavailable=True), item, _trace()) is None


@pytest.mark.anyio
async def test_judge_returns_none_on_unparseable_or_out_of_range_reply() -> None:
    item = load_golden()[0]
    assert await judge(FakeProvider("not json"), item, _trace()) is None
    bad = '{"score": 9, "rationale": "", "unsupported_claims": []}'
    assert await judge(FakeProvider(bad), item, _trace()) is None


def test_default_judge_provider_skips_without_gemini_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert default_judge_provider() is None
    assert "GEMINI_API_KEY" in capsys.readouterr().out


def test_verdict_rejects_out_of_range_score() -> None:
    with pytest.raises(ValueError, match="score"):
        JudgeVerdict.model_validate_json('{"score": 6, "rationale": "", "unsupported_claims": []}')


class ScriptedJudge:
    """Fake judge: one scripted reply per call; DailyLimitReachedError after `limit` calls."""

    name = "gemini"
    model = "fake-judge"

    def __init__(self, replies: list[str], limit: int | None = None) -> None:
        self.replies = replies
        self.limit = limit
        self.calls = 0
        self.requests: list[list[Message]] = []

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        if self.limit is not None and self.calls >= self.limit:
            raise DailyLimitReachedError()
        self.requests.append(messages)
        reply = self.replies[self.calls]
        self.calls += 1
        return ChatResponse(
            text=reply, stop="end", usage=Usage(input_tokens=10, output_tokens=2), latency_s=0
        )


def _reply(score: int) -> str:
    return f'{{"score": {score}, "rationale": "r{score}", "unsupported_claims": []}}'


def _pairs(n: int) -> list[tuple[GoldenItem, Trace]]:
    item = load_golden()[0]
    return [(item, _trace().model_copy(update={"repeat": r})) for r in range(n)]


@pytest.mark.anyio
async def test_judge_all_scores_in_order_and_caches(tmp_path: Path) -> None:
    pairs = _pairs(3)
    first = ScriptedJudge([_reply(4), _reply(5), _reply(3)])
    batch = await judge_all(first, pairs, tmp_path)
    assert [r.verdict.score for r in batch.results if r] == [4, 5, 3]
    assert (batch.eligible, batch.judged, batch.daily_limit_reached) == (3, 3, False)
    assert first.calls == 3
    assert (batch.cached, batch.requested) == (0, 3)
    second = ScriptedJudge([])
    again = await judge_all(second, pairs, tmp_path)
    assert second.calls == 0
    assert (again.cached, again.requested) == (3, 0)
    assert [r.verdict.score for r in again.results if r] == [4, 5, 3]


@pytest.mark.anyio
async def test_judge_all_daily_limit_keeps_partial_scores(tmp_path: Path) -> None:
    pairs = _pairs(4)
    limited = ScriptedJudge([_reply(2), _reply(3)], limit=2)
    batch = await judge_all(limited, pairs, tmp_path)
    assert batch.daily_limit_reached
    assert (batch.eligible, batch.judged) == (4, 2)
    assert [r is not None for r in batch.results] == [True, True, False, False]
    assert limited.calls == 2
    # Tomorrow: the 2 scores are cached, only the 2 missing ones are asked.
    tomorrow = ScriptedJudge([_reply(5), _reply(1)])
    done = await judge_all(tomorrow, pairs, tmp_path)
    assert tomorrow.calls == 2
    assert [r.verdict.score for r in done.results if r] == [2, 3, 5, 1]


@pytest.mark.anyio
async def test_judge_all_provider_error_stops_the_run_and_keeps_the_scores(
    tmp_path: Path,
) -> None:
    class Rejecting(ScriptedJudge):
        async def chat(
            self,
            messages: list[Message],
            tools: list[ToolSpec],
            *,
            max_tokens: int,
            response_schema: dict[str, Any] | None = None,
        ) -> ChatResponse:
            if self.calls == 2:
                self.calls += 1
                raise RequestRejectedError(
                    "Gemini returned HTTP 400: INVALID_ARGUMENT:\n bad schema"
                )
            return await super().chat(messages, tools, max_tokens=max_tokens)

    fake = Rejecting([_reply(4), _reply(2), _reply(5), _reply(5)])
    batch = await judge_all(fake, _pairs(4), tmp_path)
    assert fake.calls == 3
    assert (batch.judged, batch.eligible) == (2, 4)
    assert batch.stop_reason == "Gemini returned HTTP 400: INVALID_ARGUMENT: bad schema"
    assert not batch.daily_limit_reached
    assert [r is not None for r in batch.results] == [True, True, False, False]
    assert len(list(tmp_path.glob("*.json"))) == 2


@pytest.mark.anyio
@pytest.mark.parametrize(
    "error",
    [
        ServerError(503),
        TransientProviderError("Gemini request failed: ReadTimeout"),
        ProviderError("Gemini returned no candidates"),
    ],
)
async def test_judge_all_temporary_error_only_skips_that_trace(
    tmp_path: Path, error: ProviderError, capsys: pytest.CaptureFixture[str]
) -> None:
    class FailsOnce(ScriptedJudge):
        async def chat(
            self,
            messages: list[Message],
            tools: list[ToolSpec],
            *,
            max_tokens: int,
            response_schema: dict[str, Any] | None = None,
        ) -> ChatResponse:
            if self.calls == 0:
                self.calls += 1
                raise error
            return await super().chat(messages, tools, max_tokens=max_tokens)

    fake = FailsOnce([_reply(9), _reply(4), _reply(2), _reply(5), _reply(3)])
    batch = await judge_all(fake, _pairs(5), tmp_path)
    assert batch.stop_reason is None
    assert (batch.judged, batch.eligible) == (4, 5)
    assert [r is not None for r in batch.results] == [False, True, True, True, True]
    assert len(list(tmp_path.glob("*.json"))) == 4  # the failed trace is not cached
    assert "Warning: judge call failed" in capsys.readouterr().out


@pytest.mark.anyio
async def test_judge_all_invalid_reply_is_null_and_not_cached(tmp_path: Path) -> None:
    pairs = _pairs(2)
    bad = ScriptedJudge(["nonsense", "still nonsense", _reply(4)])
    batch = await judge_all(bad, pairs, tmp_path)
    assert [r is not None for r in batch.results] == [False, True]
    assert (batch.eligible, batch.judged) == (2, 1)
    assert bad.calls == 3  # the first trace was asked twice (one retry), the second once
    retry = ScriptedJudge([_reply(3)])
    again = await judge_all(retry, pairs, tmp_path)
    assert retry.calls == 1  # only the failed one is asked again
    assert [r.verdict.score for r in again.results if r] == [3, 4]


@pytest.mark.anyio
async def test_judge_all_skips_error_traces(tmp_path: Path) -> None:
    item = load_golden()[0]
    broken = _trace().model_copy(update={"error": "boom"})
    fake = ScriptedJudge([_reply(5)])
    batch = await judge_all(fake, [(item, broken), (item, _trace())], tmp_path)
    assert fake.calls == 1
    assert (batch.eligible, batch.judged) == (1, 1)
    assert batch.results[0] is None


def test_cache_key_changes_with_judge_model_and_answer() -> None:
    item = load_golden()[0]
    base = judge_cache_key(item, _trace(), "judge-a")
    assert base == judge_cache_key(item, _trace(), "judge-a")
    assert base != judge_cache_key(item, _trace(), "judge-b")
    other = _trace().model_copy(update={"final_text": "Outra resposta."})
    assert base != judge_cache_key(item, other, "judge-a")


@pytest.mark.anyio
async def test_judge_asks_for_structured_output_with_the_verdict_schema() -> None:
    fake = FakeProvider(VERDICT)
    await judge(fake, load_golden()[0], _trace())
    assert fake.schemas == [JudgeVerdict.model_json_schema()]


@pytest.mark.anyio
async def test_judge_extra_key_is_retried_with_the_error_and_then_succeeds() -> None:
    extra = '{"score": 4, "rufus": 1, "rufus_rationale": "x", "unsupported_claims": []}'
    fake = ScriptedJudge([extra, _reply(4)])
    result = await judge(fake, load_golden()[0], _trace())
    assert result is not None
    assert (result.verdict.score, fake.calls) == (4, 2)
    assert (result.input_tokens, result.output_tokens) == (20, 4)  # both calls are counted
    retry_messages = fake.requests[1]
    assert [m.role for m in retry_messages[-2:]] == ["assistant", "user"]
    assert retry_messages[-2].content == extra
    assert "Extra inputs are not permitted" in retry_messages[-1].content
    assert "exactly these keys" in retry_messages[-1].content


@pytest.mark.anyio
async def test_judge_invalid_json_twice_is_a_failure_and_is_not_cached(tmp_path: Path) -> None:
    fake = ScriptedJudge(['{"score": 4, "rationale": "r" "unsupported_claims": []}', "{oops}"])
    batch = await judge_all(fake, _pairs(1), tmp_path)
    assert fake.calls == 2  # one retry, then give up
    assert (batch.results, batch.judged, batch.eligible) == ([None], 0, 1)
    assert list(tmp_path.glob("*.json")) == []
