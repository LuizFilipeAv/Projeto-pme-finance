"""Gemini free-tier provider over the REST API, with an OpenAPI subset schema sanitizer."""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field, ValidationError

from evals.llm.base import (
    ChatResponse,
    DailyLimitReachedError,
    Message,
    ProviderError,
    ProviderUnavailableError,
    RateLimitedError,
    RequestRejectedError,
    ServerError,
    ToolCall,
    ToolSpec,
    TransientProviderError,
    Usage,
)

_ALLOWED_FORMATS = {"date", "date-time"}
_SCHEMA_KEYS = ("type", "description", "enum", "properties", "required", "items", "nullable")
_Cleaner = Callable[[Any, frozenset[str]], dict[str, Any]]


def _resolve_reference(
    node: dict[str, Any], definitions: dict[str, Any], clean: _Cleaner, seen: frozenset[str]
) -> dict[str, Any]:
    reference = node["$ref"]
    if not isinstance(reference, str) or not reference.startswith("#/$defs/"):
        raise ProviderError(f"Unsupported Gemini schema reference: {reference!r}")
    name = reference.removeprefix("#/$defs/")
    if name in seen or name not in definitions:
        raise ProviderError(f"Unsupported Gemini schema reference: {reference}")
    result = clean(definitions[name], seen | {name})
    result.update(clean({k: v for k, v in node.items() if k != "$ref"}, seen))
    return result


_SCALAR_TYPES = ("number", "integer", "boolean", "string")


def _merge_union(options: list[dict[str, Any]]) -> dict[str, Any]:
    """Collapse a union of scalar types into one type Gemini accepts.

    Gemini has no anyOf. A number-or-string union (a Decimal field) becomes number: the
    server parses a number the same way as the string. Other scalar mixes become string.
    """
    types = [option.get("type") for option in options]
    if not all(t in _SCALAR_TYPES for t in types):
        raise ProviderError("Gemini supports anyOf only for nullable fields and scalar unions")
    if "number" in types:
        merged = "number"
    elif len(set(types)) == 1:
        merged = str(types[0])
    else:
        merged = "string"
    return {"type": merged}


def _clean_nullable(node: dict[str, Any], clean: _Cleaner, seen: frozenset[str]) -> dict[str, Any]:
    options = node["anyOf"]
    if not isinstance(options, list):
        raise ProviderError("Gemini schema anyOf must be a list")
    non_null = [
        option for option in options if isinstance(option, dict) and option.get("type") != "null"
    ]
    if not non_null or not all(isinstance(option, dict) for option in options):
        raise ProviderError("Gemini schema anyOf has invalid options")
    cleaned = [clean(option, seen) for option in non_null]
    result = cleaned[0] if len(cleaned) == 1 else _merge_union(cleaned)
    if len(non_null) != len(options):
        result["nullable"] = True
    result.update(clean({k: v for k, v in node.items() if k != "anyOf"}, seen))
    return result


def _clean_fields(node: dict[str, Any], clean: _Cleaner, seen: frozenset[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in _SCHEMA_KEYS:
        if key not in node:
            continue
        value = node[key]
        if key == "properties":
            if not isinstance(value, dict):
                raise ProviderError("Gemini schema properties must be an object")
            result[key] = {name: clean(sub, seen) for name, sub in value.items()}
        elif key == "items":
            result[key] = clean(value, seen)
        else:
            result[key] = value
    if node.get("format") in _ALLOWED_FORMATS:
        result["format"] = node["format"]
    return result


def to_gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert a JSON Schema tool input into Gemini's supported OpenAPI subset."""
    definitions = schema.get("$defs", {})
    if not isinstance(definitions, dict):
        raise ProviderError("Gemini schema $defs must be an object")

    def clean(node: Any, seen: frozenset[str]) -> dict[str, Any]:
        if not isinstance(node, dict):
            raise ProviderError("Gemini schema nodes must be objects")
        if "$ref" in node:
            return _resolve_reference(node, definitions, clean, seen)
        if "anyOf" in node:
            return _clean_nullable(node, clean, seen)
        return _clean_fields(node, clean, seen)

    return clean(schema, frozenset())


class _FunctionCallPayload(BaseModel):
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    id: str | None = None


class _PartPayload(BaseModel):
    text: str | None = None
    function_call: _FunctionCallPayload | None = Field(default=None, alias="functionCall")
    thought_signature: str | None = Field(default=None, alias="thoughtSignature")


class _ContentPayload(BaseModel):
    parts: list[_PartPayload] = Field(default_factory=list)


class _CandidatePayload(BaseModel):
    content: _ContentPayload = Field(default_factory=_ContentPayload)
    finish_reason: str | None = Field(default=None, alias="finishReason")


class _UsagePayload(BaseModel):
    prompt_token_count: int = Field(default=0, alias="promptTokenCount")
    candidates_token_count: int = Field(default=0, alias="candidatesTokenCount")


class _ResponsePayload(BaseModel):
    candidates: list[_CandidatePayload] = Field(default_factory=list)
    usage_metadata: _UsagePayload = Field(default_factory=_UsagePayload, alias="usageMetadata")


def _content_payload(message: Message) -> dict[str, Any]:
    parts: list[dict[str, Any]] = []
    if message.content and message.role != "tool":
        parts.append({"text": message.content})
    if message.role == "assistant":
        for call in message.tool_calls:
            function_call: dict[str, Any] = {"name": call.name, "args": call.arguments}
            if call.id:
                function_call["id"] = call.id
            part: dict[str, Any] = {"functionCall": function_call}
            if call.signature:
                part["thoughtSignature"] = call.signature
            parts.append(part)
        role = "model"
    elif message.role == "tool":
        name = message.name or message.tool_call_id
        if name is None:
            raise ProviderError("A tool result message needs a name or tool_call_id")
        function_response: dict[str, Any] = {"name": name, "response": {"output": message.content}}
        if message.tool_call_id:
            function_response["id"] = message.tool_call_id
        parts.append({"functionResponse": function_response})
        role = "user"
    else:
        role = "user"
    return {"role": role, "parts": parts or [{"text": ""}]}


def _contents(messages: list[Message]) -> list[dict[str, Any]]:
    """Map messages to contents; results of parallel calls share one user turn."""
    contents: list[dict[str, Any]] = []
    previous_was_tool = False
    for message in messages:
        if message.role == "system":
            continue
        content = _content_payload(message)
        if message.role == "tool" and previous_was_tool:
            contents[-1]["parts"].extend(content["parts"])
        else:
            contents.append(content)
        previous_was_tool = message.role == "tool"
    return contents


def _request_payload(
    messages: list[Message], tools: list[ToolSpec], max_tokens: int
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "contents": _contents(messages),
        "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0},
    }
    system_texts = [message.content for message in messages if message.role == "system"]
    if system_texts:
        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_texts)}]}
    if tools:
        payload["tools"] = [
            {
                "functionDeclarations": [
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": to_gemini_schema(tool.parameters),
                    }
                    for tool in tools
                ]
            }
        ]
    return payload


def _is_daily_quota(response: httpx.Response) -> bool:
    """True when the 429 says the exhausted quota is per day (QuotaFailure violations)."""
    try:
        body: Any = response.json()
    except ValueError:
        return False
    details = body.get("error", {}).get("details", []) if isinstance(body, dict) else []
    if not isinstance(details, list):
        return False
    for detail in details:
        violations = detail.get("violations", []) if isinstance(detail, dict) else []
        if not isinstance(violations, list):
            continue
        for violation in violations:
            if not isinstance(violation, dict):
                continue
            for field in ("quotaId", "quotaMetric"):
                value = violation.get(field)
                if isinstance(value, str) and re.search(r"per_?day", value, re.IGNORECASE):
                    return True
    return False


def _retry_after(response: httpx.Response) -> float:
    header = response.headers.get("retry-after")
    if header is not None:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass
    try:
        body: Any = response.json()
    except ValueError:
        body = {}
    details = body.get("error", {}).get("details", []) if isinstance(body, dict) else []
    if isinstance(details, list):
        for detail in details:
            if isinstance(detail, dict) and isinstance(detail.get("retryDelay"), str):
                match = re.fullmatch(r"(\d+(?:\.\d+)?)s", detail["retryDelay"].strip())
                if match is not None:
                    return float(match.group(1))
    return 60.0


def _stop(
    candidate: _CandidatePayload, calls: list[ToolCall]
) -> Literal["end", "tool_calls", "length"]:
    if calls:
        return "tool_calls"
    reason = candidate.finish_reason
    if reason in (None, "", "STOP", "FINISH_REASON_UNSPECIFIED"):
        return "end"
    if reason == "MAX_TOKENS":
        return "length"
    raise ProviderError(f"Gemini stopped with {reason}")


def _error_text(response: httpx.Response) -> str:
    """Describe a 4xx reply with the API's own status and message, never the key."""
    text = f"Gemini returned HTTP {response.status_code}"
    try:
        body: Any = response.json()
    except ValueError:
        return text
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return text
    detail = " ".join(
        str(error[key]) for key in ("status", "message") if isinstance(error.get(key), str)
    )
    detail = re.sub(r"(?i)(key=)[^\s&\"']+", r"\1REDACTED", detail)
    if len(detail) > 300:
        detail = detail[:300] + "..."
    return f"{text}: {detail}" if detail else text


def _chat_response(response: httpx.Response, latency: float) -> ChatResponse:
    if response.status_code == 429:
        if _is_daily_quota(response):
            raise DailyLimitReachedError(
                "Gemini reported the free-tier daily quota is exhausted; resume after the "
                "midnight Pacific reset."
            )
        raise RateLimitedError(_retry_after(response))
    if response.status_code >= 500:
        raise ServerError(response.status_code)
    if response.status_code >= 400:
        raise RequestRejectedError(_error_text(response))
    try:
        parsed = _ResponsePayload.model_validate(response.json())
    except (ValueError, ValidationError) as exc:
        raise ProviderError("Gemini returned an invalid chat response") from exc
    if not parsed.candidates:
        raise ProviderError("Gemini returned no candidates")

    candidate = parsed.candidates[0]
    calls: list[ToolCall] = []
    texts: list[str] = []
    for index, part in enumerate(candidate.content.parts):
        if part.text:
            texts.append(part.text)
        if part.function_call is None:
            continue
        function_call = part.function_call
        calls.append(
            ToolCall(
                id=function_call.id or f"call_{index}",
                name=function_call.name,
                arguments=function_call.args,
                signature=part.thought_signature,
            )
        )
    return ChatResponse(
        text="".join(texts),
        tool_calls=calls,
        stop=_stop(candidate, calls),
        usage=Usage(
            input_tokens=parsed.usage_metadata.prompt_token_count,
            output_tokens=parsed.usage_metadata.candidates_token_count,
        ),
        latency_s=latency,
    )


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        model: str = "gemini-3.5-flash-lite",
        *,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_s: float = 120,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self._client = client

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise ProviderUnavailableError(
                "GEMINI_API_KEY is not set. Create a free key in Google AI Studio "
                "and set it in the environment before using the Gemini provider."
            )

        payload = _request_payload(messages, tools, max_tokens)
        if response_schema is not None:
            # Structured output: the reply is JSON that follows this (flattened) schema.
            payload["generationConfig"]["responseMimeType"] = "application/json"
            payload["generationConfig"]["responseSchema"] = to_gemini_schema(response_schema)
        url = f"{self.base_url}/models/{self.model}:generateContent"
        headers = {"x-goog-api-key": api_key}
        started = time.perf_counter()
        try:
            if self._client is not None:
                response = await self._client.post(url, json=payload, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                    response = await client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            detail = re.sub(r"(?i)key=[^\s&\"']+", "[redacted]", str(exc))
            raise TransientProviderError(
                f"Gemini request failed: {type(exc).__name__}{': ' + detail if detail else ''}"
            ) from exc
        return _chat_response(response, time.perf_counter() - started)
