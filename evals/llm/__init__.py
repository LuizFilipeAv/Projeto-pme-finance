"""Provider configuration and factory for the zero-cost eval layer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from evals.llm.base import (
    ChatResponse,
    Message,
    Provider,
    ProviderError,
    ProviderUnavailableError,
    ToolSpec,
)
from evals.llm.gemini import GeminiProvider
from evals.llm.ollama import OllamaProvider
from evals.llm.optional import AnthropicProvider, OpenAIProvider
from evals.llm.ratelimit import RateLimiter

_DEFAULT_CONFIG = Path(__file__).parents[1] / "providers.yaml"
_CACHE_DIR = Path(__file__).parents[1] / ".cache" / "ratelimit"


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    model: str = ""
    base_url: str | None = None
    timeout_s: float = 120
    num_ctx: int = 16384
    keep_alive: str = "10m"
    rpm: int | None = None
    rpd: int | None = None
    estimate_price_as: str | None = None
    baseline_context_tokens: int | None = None


class ProvidersConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ollama: ProviderConfig
    gemini: ProviderConfig
    anthropic: ProviderConfig
    openai: ProviderConfig


def load_config(path: Path | None = None) -> ProvidersConfig:
    target = path or _DEFAULT_CONFIG
    try:
        raw: Any = yaml.safe_load(target.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ProviderError(f"Cannot read provider config at {target}: {exc}") from exc
    try:
        return ProvidersConfig.model_validate(raw)
    except ValidationError as exc:
        raise ProviderError(f"Invalid provider config at {target}: {exc}") from exc


class _LimitedProvider:
    def __init__(self, provider: Provider, limiter: RateLimiter) -> None:
        self.provider = provider
        self.limiter = limiter
        self.name = provider.name
        self.model = provider.model

    async def chat(
        self, messages: list[Message], tools: list[ToolSpec], *, max_tokens: int
    ) -> ChatResponse:
        await self.limiter.acquire()
        return await self.provider.chat(messages, tools, max_tokens=max_tokens)


def _build_provider(name: str, config: ProviderConfig, model: str) -> Provider:
    if name == "ollama":
        return OllamaProvider(
            model,
            base_url=config.base_url or "http://localhost:11434",
            timeout_s=config.timeout_s,
            num_ctx=config.num_ctx,
            keep_alive=config.keep_alive,
        )
    if name == "gemini":
        return GeminiProvider(
            model,
            base_url=config.base_url or "https://generativelanguage.googleapis.com/v1beta",
            timeout_s=config.timeout_s,
        )
    if name == "anthropic":
        return AnthropicProvider(model, timeout_s=config.timeout_s)
    if name == "openai":
        return OpenAIProvider(model, timeout_s=config.timeout_s)
    raise ProviderError(f"Unknown provider: {name}")


def get_provider(name: str, model: str | None = None, config_path: Path | None = None) -> Provider:
    config = load_config(config_path)
    entry = getattr(config, name, None)
    if not isinstance(entry, ProviderConfig):
        raise ProviderError(f"Unknown provider: {name}")
    if not entry.enabled:
        raise ProviderUnavailableError(
            f"Provider '{name}' is disabled in providers.yaml; set enabled: true to use it."
        )
    selected_model = model or entry.model
    if not selected_model:
        raise ProviderError(f"Provider '{name}' is enabled but has no model configured")
    provider = _build_provider(name, entry, selected_model)
    limiter = RateLimiter(entry.rpm, entry.rpd, _CACHE_DIR / f"{name}.json")
    return _LimitedProvider(provider, limiter)
