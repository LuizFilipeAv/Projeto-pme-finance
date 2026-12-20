"""Ollama chat provider: local inference, no API key, default for evals."""

from __future__ import annotations

import json
import time
from typing import Any, Literal, cast

import httpx
from pydantic import BaseModel, Field, ValidationError

from evals.llm.base import (
    ChatResponse,
    Message,
    ProviderError,
    ProviderUnavailableError,
    ToolCall,
    ToolSpec,
    Usage,
)


class _FunctionCallPayload(BaseModel):
    name: str
    arguments: dict[str, Any] | str = Field(default_factory=dict)


class _ToolCallPayload(BaseModel):
    function: _FunctionCallPayload


class _MessagePayload(BaseModel):
    role: str
    content: str = ""
    tool_calls: list[_ToolCallPayload] = Field(default_factory=list)


class _ChatResponsePayload(BaseModel):
    message: _MessagePayload
    done_reason: str | None = None
    prompt_eval_count: int = 0
    eval_count: int = 0


def _message_payload(message: Message) -> dict[str, Any]:
    payload: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.role == "assistant" and message.tool_calls:
        payload["tool_calls"] = [
            {"function": {"name": call.name, "arguments": call.arguments}}
            for call in message.tool_calls
        ]
    if message.role == "tool":
        tool_name = message.name or message.tool_call_id
        if tool_name is None:
            raise ProviderError("A tool result message needs a name or tool_call_id")
        payload["tool_name"] = tool_name
    return payload


def _tool_payload(tool: ToolSpec) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


def _arguments(call: _FunctionCallPayload) -> dict[str, Any]:
    if isinstance(call.arguments, str):
        try:
            decoded = json.loads(call.arguments)
        except json.JSONDecodeError as exc:
            raise ProviderError("Ollama returned invalid tool arguments") from exc
        if not isinstance(decoded, dict):
            raise ProviderError("Ollama tool arguments are not an object")
        return cast(dict[str, Any], decoded)
    return call.arguments


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        model: str = "qwen3:4b-instruct",
        *,
        base_url: str = "http://localhost:11434",
        timeout_s: float = 900,
        num_ctx: int = 16384,
        keep_alive: str = "10m",
        think: bool = False,
        num_predict: int | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.think = think
        self.num_predict = num_predict
        self._client = client

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any]
        | None = None,  # accepted for the Provider protocol; Ollama ignores it
    ) -> ChatResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [_message_payload(message) for message in messages],
            "stream": False,
            "think": self.think,
            "tools": [_tool_payload(tool) for tool in tools],
            "options": {
                "num_ctx": self.num_ctx,
                "temperature": 0,
                "seed": 42,
                "num_predict": (
                    max_tokens if self.num_predict is None else min(max_tokens, self.num_predict)
                ),
            },
            "keep_alive": self.keep_alive,
        }
        url = f"{self.base_url}/api/chat"
        started = time.perf_counter()
        try:
            if self._client is not None:
                response = await self._client.post(url, json=payload)
            else:
                async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                    response = await client.post(url, json=payload)
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"Ollama is not running at {self.base_url}; start it with `ollama serve` "
                f"and pull the model with `ollama pull {self.model}`."
            ) from exc
        except httpx.TimeoutException as exc:
            raise ProviderError(
                f"Ollama request timed out after {time.perf_counter() - started:.0f}s "
                f"(timeout_s={self.timeout_s:g}, model {self.model}); "
                "the model is too slow for this machine or is generating without stopping."
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama request failed: {exc}") from exc
        latency = time.perf_counter() - started

        if response.status_code >= 400:
            raise ProviderError(
                f"Ollama returned HTTP {response.status_code}: {response.text[:200]}"
            )
        try:
            parsed = _ChatResponsePayload.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            raise ProviderError("Ollama returned an invalid chat response") from exc

        calls = [
            ToolCall(
                id=f"call_{index}",
                name=call.function.name,
                arguments=_arguments(call.function),
            )
            for index, call in enumerate(parsed.message.tool_calls)
        ]
        if calls:
            stop: Literal["end", "tool_calls", "length"] = "tool_calls"
        elif parsed.done_reason == "length":
            stop = "length"
        else:
            stop = "end"
        return ChatResponse(
            text=parsed.message.content,
            tool_calls=calls,
            stop=stop,
            usage=Usage(input_tokens=parsed.prompt_eval_count, output_tokens=parsed.eval_count),
            latency_s=latency,
        )
