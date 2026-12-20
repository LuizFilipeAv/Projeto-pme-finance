"""LLM-as-judge: scores the explanation of one answer from 1 to 5 against the golden rubric.

The judge sees the question, the rubric, the final answer and the tool outputs of that
conversation. It never sees the evaluated model's reasoning.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import typer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from evals.golden import GoldenItem
from evals.harness import Trace
from evals.llm import get_provider
from evals.llm.base import (
    DailyLimitReachedError,
    Message,
    Provider,
    ProviderError,
    ProviderUnavailableError,
    RequestRejectedError,
)

JUDGE_PROVIDER = "gemini"
# Bump when JUDGE_SYSTEM or judge_prompt change: it invalidates every cached score.
JUDGE_PROMPT_VERSION = "1"  # the retry/structured output do not change what is scored
JUDGE_CACHE_DIR = Path(__file__).parent / ".cache" / "judge"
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
    input_tokens = output_tokens = 0
    for attempt in range(2):
        try:
            response = await provider.chat(
                messages,
                [],
                max_tokens=MAX_TOKENS,
                response_schema=JudgeVerdict.model_json_schema(),
            )
        except ProviderUnavailableError as exc:
            typer.echo(f"Warning: judge skipped: {exc}")
            return None
        input_tokens += response.usage.input_tokens
        output_tokens += response.usage.output_tokens
        try:
            verdict = _parse_verdict(response.text)
        except (ValueError, ValidationError) as exc:
            if attempt == 0:
                messages = [
                    *messages,
                    Message(role="assistant", content=response.text),
                    Message(role="user", content=_retry_message(exc)),
                ]
                continue
            typer.echo(f"Warning: judge reply could not be parsed: {exc}")
            return None
        return JudgeResult(
            verdict=verdict,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd="0",
        )
    return None  # unreachable: the second attempt always returns above


def _retry_message(error: Exception) -> str:
    return (
        f"Your reply was rejected: {str(error)[:500]}\n"
        "Reply again with a single valid JSON object with exactly these keys and no others: "
        "score (integer 1-5), rationale (string), unsupported_claims (list of strings)."
    )


def judge_cache_key(item: GoldenItem, trace: Trace, judge_model: str) -> str:
    """Hash of the trace identity, what the judge sees, the judge model and prompt version."""
    payload = json.dumps(
        [
            JUDGE_PROMPT_VERSION,
            judge_model,
            [trace.question_id, trace.provider, trace.model, trace.mode, trace.repeat],
            JUDGE_SYSTEM,
            judge_prompt(item, trace),
        ],
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


class JudgeBatch(BaseModel):
    """Outcome of judging many traces."""

    results: list[JudgeResult | None]
    eligible: int
    judged: int
    daily_limit_reached: bool = False
    stop_reason: str | None = None  # one line: the provider error that ended the run
    cached: int = 0  # scores read from the judge cache: no provider call
    requested: int = 0  # traces sent to the judge provider (each may fail or be retried once)


def _one_line(error: Exception) -> str:
    return " ".join(str(error).split())[:200]


async def judge_all(
    provider: Provider,
    pairs: list[tuple[GoldenItem, Trace]],
    cache_dir: Path = JUDGE_CACHE_DIR,
) -> JudgeBatch:
    """Judge each trace once, in order; scores already cached cost no call.

    Traces with a provider error are not judged. A reply that cannot be parsed gives None for
    that trace (and is not cached, so a later run retries it). When the daily limit is reached
    the scores obtained so far are kept and the rest stay None. A rejected request (HTTP 4xx
    except 429, which would fail again) stops the run the same way and is returned as
    ``stop_reason``. Temporary errors (5xx after the retries, network, timeout) only leave that
    trace unscored, with a warning.
    """
    results: list[JudgeResult | None] = []
    eligible = judged = cached = requested = 0
    limited = False
    stop_reason: str | None = None
    for item, trace in pairs:
        if trace.error is not None:
            results.append(None)
            continue
        eligible += 1
        if limited or stop_reason is not None:
            results.append(None)
            continue
        path = cache_dir / f"{judge_cache_key(item, trace, provider.model)}.json"
        if path.is_file():
            result: JudgeResult | None = JudgeResult.model_validate_json(path.read_text("utf-8"))
            cached += 1
        else:
            requested += 1
            try:
                result = await judge(provider, item, trace)
            except DailyLimitReachedError:
                limited = True
                results.append(None)
                continue
            except RequestRejectedError as exc:
                stop_reason = _one_line(exc)
                results.append(None)
                continue
            except ProviderError as exc:
                # temporary (5xx after retries, network, timeout) or one bad reply: only this
                # trace stays unscored and uncached; the run goes on
                typer.echo(f"Warning: judge call failed for {trace.question_id}: {_one_line(exc)}")
                results.append(None)
                continue
            if result is not None:
                cache_dir.mkdir(parents=True, exist_ok=True)
                path.write_text(result.model_dump_json(indent=2), encoding="utf-8", newline="\n")
        judged += result is not None
        results.append(result)
    return JudgeBatch(
        results=results,
        eligible=eligible,
        judged=judged,
        daily_limit_reached=limited,
        stop_reason=stop_reason,
        cached=cached,
        requested=requested,
    )
