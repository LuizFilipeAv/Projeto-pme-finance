"""Judge request/response handling with a scripted fake client, and calibration metrics."""

from typing import Any

import pytest
from anthropic.types import Message

from evals.golden import load_golden
from evals.harness import ToolCall, Trace
from evals.judge import JUDGE_MODEL, JudgeVerdict, judge

VERDICT = (
    '{"score": 4, "rationale": "Correct and grounded, misses the tax effect.",'
    ' "unsupported_claims": ["Receita cresceu 10%"]}'
)


class FakeMessages:
    def __init__(self, text: str) -> None:
        self.text = text
        self.requests: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Message:
        self.requests.append(kwargs)
        return Message.model_validate(
            {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": JUDGE_MODEL,
                "content": [{"type": "text", "text": self.text}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 2_000, "output_tokens": 100},
            }
        )


class FakeAnthropic:
    def __init__(self, text: str) -> None:
        self.messages = FakeMessages(text)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_judge_sends_rubric_and_tool_outputs_and_parses_verdict() -> None:
    item = load_golden()[0]
    trace = Trace(
        question_id=item.id,
        model="claude-haiku-5-5",
        mode="tools",
        repeat=0,
        final_text="A receita foi R$ 123,45.",
        tool_calls=[
            ToolCall(
                name="get_dre",
                arguments={"month": "2026-01"},
                output='{"revenue": 12345}',
                is_error=False,
            )
        ],
    )
    fake = FakeAnthropic(VERDICT)
    result = await judge(fake, item, trace)  # type: ignore[arg-type]
    assert result.verdict == JudgeVerdict(
        score=4,
        rationale="Correct and grounded, misses the tax effect.",
        unsupported_claims=["Receita cresceu 10%"],
    )
    # opus: 2,000 x $4 + 100 x $20 per million = $0.010000
    assert (result.input_tokens, result.output_tokens) == (2_000, 100)
    assert result.cost_usd == "0.010000"
    request = fake.messages.requests[0]
    assert request["model"] == JUDGE_MODEL
    assert request["max_tokens"] == 4_000
    assert "thinking" not in request
    assert "temperature" not in request
    fmt = request["output_config"]["format"]
    assert fmt["type"] == "json_schema"
    assert fmt["schema"]["additionalProperties"] is False
    prompt = request["messages"][0]["content"]
    assert item.rubric in prompt
    assert item.question in prompt
    assert '{"revenue": 12345}' in prompt
    assert "get_dre" in prompt
    assert "A receita foi R$ 123,45." in prompt
    assert "thinking" not in prompt.lower()


@pytest.mark.anyio
async def test_judge_baseline_says_no_tools_were_used() -> None:
    item = load_golden()[0]
    trace = Trace(question_id=item.id, model="m", mode="baseline", repeat=0, final_text="x")
    fake = FakeAnthropic(VERDICT)
    await judge(fake, item, trace)  # type: ignore[arg-type]
    prompt = fake.messages.requests[0]["messages"][0]["content"]
    assert "No tools were used" in prompt
    assert "raw company data" in prompt


def test_verdict_rejects_out_of_range_score() -> None:
    with pytest.raises(ValueError, match="score"):
        JudgeVerdict.model_validate_json('{"score": 6, "rationale": "", "unsupported_claims": []}')
