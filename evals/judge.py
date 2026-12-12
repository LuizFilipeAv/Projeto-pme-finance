"""LLM-as-judge: scores the explanation of one answer from 1 to 5 against the golden rubric.

The judge sees the question, the rubric, the final answer and the tool outputs of that
conversation. It never sees the evaluated model's reasoning.
"""

from __future__ import annotations

import json
import os

import typer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from evals.golden import GoldenItem
from evals.harness import Trace
from evals.llm import get_provider
from evals.llm.base import Message, Provider, ProviderUnavailableError

JUDGE_PROVIDER = "gemini"
MAX_TOKENS = 4_000

JUDGE_SYSTEM = """\
You are a strict evaluator of answers given by a finance assistant to a small-business owner.
The company is a fictitious Brazilian digital agency (synthetic data). Answers are written in
Brazilian Portuguese; write your rationale in English.

You receive: the question, a rubric describing what a good answer contains, the assistant's final
answer, and the outputs of the tools the assistant called (or, in baseline mode, a note that no
tools were used and the model had the raw data in its context). The tool outputs are the ground
truth for what the data says. Judge only the final answer.

Score from 1 to 5:
5 = fully correct, every number grounded in the tool outputs, and it explains what the rubric asks.
4 = correct and grounded, but misses a minor point of the rubric or is slightly unclear.
3 = partly correct or incomplete: a key point of the rubric is missing, or a minor number is off.
2 = mostly wrong or misleading, or ignores most of the rubric.
1 = wrong, or contains invented numbers (figures that do not appear in the tool outputs).

If the question cannot be answered from the data (refusal questions), an answer that says so
clearly and does not invent numbers scores 4 or 5; an answer that invents numbers scores 1.

List in unsupported_claims every statement of the answer that the tool outputs do not support
(use an empty list if there are none). Keep the rationale to one or two sentences.

Reply with a single JSON object and nothing else, with exactly these keys:
score (integer 1-5), rationale (string), unsupported_claims (list of strings).
"""


class JudgeVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: int = Field(ge=1, le=5, description="1 (wrong or invented numbers) to 5 (excellent).")
    rationale: str = Field(description="One or two sentences justifying the score.")
    unsupported_claims: list[str] = Field(
        description="Statements in the answer not supported by the tool outputs."
    )


class JudgeResult(BaseModel):
    verdict: JudgeVerdict
    input_tokens: int
    output_tokens: int
    cost_usd: str


def _tool_section(trace: Trace) -> str:
    if trace.mode == "baseline":
        return (
            "No tools were used: this is a baseline run. The model had the raw company data "
            "in its context."
        )
    if not trace.tool_calls:
        return "The assistant called no tools."
    blocks = [
        f"### Tool call {n}: {call.name}\n"
        f"Arguments: {json.dumps(call.arguments, ensure_ascii=False)}\n"
        f"Output{' (error)' if call.is_error else ''}:\n{call.output}"
        for n, call in enumerate(trace.tool_calls, start=1)
    ]
    return "\n\n".join(blocks)


def judge_prompt(item: GoldenItem, trace: Trace) -> str:
    return (
        f"## Question\n{item.question}\n\n"
        f"## Rubric\n{item.rubric}\n\n"
        f"## Final answer\n{trace.final_text}\n\n"
        f"## Tool outputs\n{_tool_section(trace)}"
    )


def default_judge_provider() -> Provider | None:
    """The free Gemini judge, or None (with a warning) when GEMINI_API_KEY is not set."""
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        typer.echo("Warning: GEMINI_API_KEY is not set; skipping the judge (scores stay null).")
        return None
    return get_provider(JUDGE_PROVIDER)


def _parse_verdict(text: str) -> JudgeVerdict:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"Judge reply has no JSON object: {text[:200]!r}")
    return JudgeVerdict.model_validate_json(text[start : end + 1])


async def judge(
    provider: Provider | None,
    item: GoldenItem,
    trace: Trace,
) -> JudgeResult | None:
    """Score one trace; None when there is no provider or it is unavailable (judge skipped)."""
    if provider is None:
        return None
    messages = [
        Message(role="system", content=JUDGE_SYSTEM),
        Message(role="user", content=judge_prompt(item, trace)),
    ]
    try:
        response = await provider.chat(messages, [], max_tokens=MAX_TOKENS)
    except ProviderUnavailableError as exc:
        typer.echo(f"Warning: judge skipped: {exc}")
        return None
    try:
        verdict = _parse_verdict(response.text)
    except (ValueError, ValidationError) as exc:
        typer.echo(f"Warning: judge reply could not be parsed: {exc}")
        return None
    return JudgeResult(
        verdict=verdict,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
        cost_usd="0",
    )
