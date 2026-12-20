"""Provider-neutral chat and tool-calling types for the zero-cost eval providers."""

from __future__ import annotations

from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True)


class ToolSpec(_FrozenModel):
    name: str
    description: str
    parameters: dict[str, Any]


class ToolCall(_FrozenModel):
    id: str
    name: str
    arguments: dict[str, Any]
    signature: str | None = None


class Message(_FrozenModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None


class Usage(_FrozenModel):
    input_tokens: int
    output_tokens: int


class ChatResponse(_FrozenModel):
    text: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
    stop: Literal["end", "tool_calls", "length"]
    usage: Usage
    latency_s: float


class ProviderError(RuntimeError):
    """Base class for provider failures."""


class ProviderUnavailableError(ProviderError):
    """The provider cannot be used in this environment."""


class TransientProviderError(ProviderError):
    """A failure that may not repeat: network or timeout, HTTP 5xx or 429 after the retries."""


class RequestRejectedError(ProviderError):
    """The API rejected the request itself (HTTP 4xx except 429); sending it again will fail."""


class RateLimitedError(TransientProviderError):
    def __init__(self, retry_after_s: float) -> None:
        self.retry_after_s = retry_after_s
        super().__init__(f"Rate limited; retry after {retry_after_s:g} s")


class ServerError(TransientProviderError):
    """A transient server failure (HTTP 5xx) that is worth retrying."""

    def __init__(self, status: int) -> None:
        self.status = status
        super().__init__(f"Gemini returned HTTP {status}")


class DailyLimitReachedError(ProviderError):
    def __init__(self, message: str = "Daily request limit reached; resume tomorrow.") -> None:
        super().__init__(message)


class Provider(Protocol):
    name: str
    model: str

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolSpec],
        *,
        max_tokens: int,
        response_schema: dict[str, Any] | None = None,
    ) -> ChatResponse: ...
