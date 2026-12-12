"""Judge request/response handling with a scripted fake provider."""

import pytest

from evals.golden import load_golden
from evals.harness import ToolCall, Trace
from evals.judge import JudgeVerdict, default_judge_provider, judge
from evals.llm.base import ChatResponse, Message, ProviderUnavailableError, ToolSpec, Usage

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

    async def chat(
        self, messages: list[Message], tools: list[ToolSpec], *, max_tokens: int
    ) -> ChatResponse:
        self.requests.append((messages, tools, max_tokens))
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
