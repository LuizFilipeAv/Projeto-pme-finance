"""Optional paid provider adapters; SDKs are imported only when a provider is used."""

from __future__ import annotations

import importlib
import json
import time
from typing import Any, Literal

from evals.llm.base import (
    ChatResponse,
    Message,
    ProviderError,
    ProviderUnavailableError,
    RateLimitedError,
    ToolCall,
    ToolSpec,
    Usage,
)

_SDK_HINTS = {
    "anthropic": "uv sync --group evals-paid",
    "openai": "uv sync --group evals-paid",
}


def _module(name: str) -> Any:
    try:
        return importlib.import_module(name)
    except ImportError as exc:
        raise ProviderUnavailableError(
            f"The {name} SDK is not installed; run `{_SDK_HINTS[name]}`."
        ) from exc


def _status(exc: Exception) -> int | None:
    status = getattr(exc, "status_code", None)
    return status if isinstance(status, int) else None


def _retry_after(exc: Exception) -> float:
    response = getattr(exc, "response", None)
    headers: Any = getattr(response, "headers", None)
    header = headers.get("retry-after") if headers is not None and hasattr(headers, "get") else None
    if header is not None:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            value = error.get("retry_after", error.get("retry-after"))
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return max(0.0, float(value))
    return 60.0


def _anthropic_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools
    ]


def _openai_tools(tools: list[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            },
        }
        for t in tools
    ]


def _anthropic_request(
    messages: list[Message], tools: list[ToolSpec]
) -> tuple[str, list[dict[str, Any]]]:
    system = "\n\n".join(m.content for m in messages if m.role == "system")
    result: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "system":
            continue
        if message.role == "tool":
            result.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": message.tool_call_id or message.name or "",
                            "content": message.content,
                        }
                    ],
                }
            )
        elif message.role == "assistant":
            content: list[dict[str, Any]] = []
            if message.content:
                content.append({"type": "text", "text": message.content})
            for call in message.tool_calls:
                content.append(
                    {
                        "type": "tool_use",
                        "id": call.id,
                        "name": call.name,
                        "input": call.arguments,
                    }
                )
            result.append(
                {"role": "assistant", "content": content or [{"type": "text", "text": ""}]}
            )
        else:
            result.append({"role": "user", "content": message.content})
    return system, result


def _decode_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ProviderError("OpenAI returned invalid tool arguments") from exc
        if isinstance(decoded, dict):
            return decoded
    raise ProviderError("OpenAI returned invalid tool arguments")


def _openai_request(messages: list[Message]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "assistant":
            result.append(
                {
                    "role": "assistant",
                    "content": message.content or None,
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "function": {
                                "name": call.name,
                                "arguments": json.dumps(call.arguments),
                            },
                        }
                        for call in message.tool_calls
                    ],
                }
            )
        elif message.role == "tool":
            result.append(
                {
                    "role": "tool",
                    "tool_call_id": message.tool_call_id or message.name or "",
                    "content": message.content,
                }
            )
        else:
            result.append({"role": message.role, "content": message.content})
    return result


def _stop(reason: str | None, tool_calls: list[ToolCall]) -> Literal["end", "tool_calls", "length"]:
    if tool_calls:
        return "tool_calls"
    if reason in (None, "", "end_turn", "stop"):
        return "end"
    if reason in ("max_tokens", "length"):
        return "length"
    raise ProviderError(f"Provider stopped with {reason}")


def _usage(input_tokens: Any, output_tokens: Any) -> Usage:
    if not isinstance(input_tokens, int) or not isinstance(output_tokens, int):
        raise ProviderError("Provider returned invalid usage")
    return Usage(input_tokens=input_tokens, output_tokens=output_tokens)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str = "claude-haiku-5-5", *, timeout_s: float = 120) -> None:
        self.model = model
        self.timeout_s = timeout_s
        self._client: Any | None = None

    def _client_or_load(self) -> Any:
        if self._client is None:
            sdk = _module("anthropic")
            self._client = sdk.AsyncAnthropic(timeout=self.timeout_s)
        return self._client

    async def chat(
        self, messages: list[Message], tools: list[ToolSpec], *, max_tokens: int
    ) -> ChatResponse:
        system, payload_messages = _anthropic_request(messages, tools)
        started = time.perf_counter()
        try:
            response = await self._client_or_load().messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                tools=_anthropic_tools(tools),
                messages=payload_messages,
            )
        except ProviderUnavailableError:
            raise
        except Exception as exc:
            if _status(exc) == 429:
                raise RateLimitedError(_retry_after(exc)) from exc
            raise ProviderError(f"Anthropic request failed: {exc}") from exc

        text: list[str] = []
        calls: list[ToolCall] = []
        for index, block in enumerate(response.content or []):
            block_type = getattr(block, "type", "")
            if block_type == "text":
                text.append(getattr(block, "text", ""))
            elif block_type == "tool_use":
                calls.append(
                    ToolCall(
                        id=getattr(block, "id", "") or f"call_{index}",
                        name=getattr(block, "name", ""),
                        arguments=dict(getattr(block, "input", {}) or {}),
                    )
                )
        usage = response.usage
        return ChatResponse(
            text="".join(text),
            tool_calls=calls,
            stop=_stop(getattr(response, "stop_reason", None), calls),
            usage=_usage(getattr(usage, "input_tokens", 0), getattr(usage, "output_tokens", 0)),
            latency_s=time.perf_counter() - started,
        )


class OpenAIProvider:
    name = "openai"

    def __init__(self, model: str, *, timeout_s: float = 120) -> None:
        self.model = model
        self.timeout_s = timeout_s
        self._client: Any | None = None

    def _client_or_load(self) -> Any:
        if self._client is None:
            sdk = _module("openai")
            self._client = sdk.AsyncOpenAI(timeout=self.timeout_s)
        return self._client

    async def chat(
        self, messages: list[Message], tools: list[ToolSpec], *, max_tokens: int
    ) -> ChatResponse:
        payload_messages = _openai_request(messages)
        started = time.perf_counter()
        try:
            response = await self._client_or_load().chat.completions.create(
                model=self.model,
                max_tokens=max_tokens,
                messages=payload_messages,
                tools=_openai_tools(tools),
            )
        except ProviderUnavailableError:
            raise
        except Exception as exc:
            if _status(exc) == 429:
                raise RateLimitedError(_retry_after(exc)) from exc
            raise ProviderError(f"OpenAI request failed: {exc}") from exc

        choice = response.choices[0]
        message = choice.message
        calls: list[ToolCall] = []
        for index, call in enumerate(getattr(message, "tool_calls", None) or []):
            function = getattr(call, "function", None)
            calls.append(
                ToolCall(
                    id=getattr(call, "id", "") or f"call_{index}",
                    name=getattr(function, "name", ""),
                    arguments=_decode_arguments(getattr(function, "arguments", "{}")),
                )
            )
        usage = response.usage
        return ChatResponse(
            text=getattr(message, "content", None) or "",
            tool_calls=calls,
            stop=_stop(getattr(choice, "finish_reason", None), calls),
            usage=_usage(
                getattr(usage, "prompt_tokens", 0), getattr(usage, "completion_tokens", 0)
            ),
            latency_s=time.perf_counter() - started,
        )
