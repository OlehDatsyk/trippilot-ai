"""
TripPilot AI - AI Provider Abstraction Layer
================================================
Defines the common interface every AI provider (OpenAI, Anthropic, Gemini,
and any future provider such as Mistral/Groq/DeepSeek/OpenRouter) must
implement. This is the seam that makes the rest of the application
provider-agnostic.
"""
from __future__ import annotations

import abc
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Optional

logger = logging.getLogger("trippilot.ai_provider")


class ProviderError(Exception):
    """Base class for all provider-related failures."""

    def __init__(self, message: str, *, retryable: bool = False, error_type: str = "unknown"):
        super().__init__(message)
        self.retryable = retryable
        self.error_type = error_type


class ProviderNotConfiguredError(ProviderError):
    def __init__(self, provider: str):
        super().__init__(f"{provider} is not configured", retryable=False, error_type="not_configured")


class ProviderRateLimitError(ProviderError):
    def __init__(self, provider: str):
        super().__init__(f"{provider} rate limit exceeded", retryable=True, error_type="rate_limit")


class ProviderTimeoutError(ProviderError):
    def __init__(self, provider: str):
        super().__init__(f"{provider} timed out", retryable=True, error_type="timeout")


class ProviderAPIError(ProviderError):
    def __init__(self, provider: str, detail: str = ""):
        super().__init__(f"{provider} API error: {detail}", retryable=True, error_type="api_error")


@dataclass
class ProviderResponse:
    """Raw response from a provider, before JSON parsing/validation."""
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    duration_ms: int = 0
    raw: Any = field(default=None, repr=False)


class AIProvider(abc.ABC):
    """Abstract base class every AI provider implementation must extend."""

    name: str = "base"

    def __init__(self, api_key: Optional[str], model: str):
        self.api_key = api_key
        self.model = model

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    @abc.abstractmethod
    def _call(self, system_prompt: str, user_prompt: str, *, temperature: float, max_tokens: int) -> ProviderResponse:
        """Provider-specific implementation. Must raise a ProviderError subclass on failure."""
        raise NotImplementedError

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.4,
        max_tokens: int = 1500,
    ) -> ProviderResponse:
        """Call the underlying model. Raises ProviderError subclasses on failure."""
        if not self.is_configured():
            raise ProviderNotConfiguredError(self.name)
        start = time.monotonic()
        try:
            response = self._call(system_prompt, user_prompt, temperature=temperature, max_tokens=max_tokens)
        except ProviderError:
            raise
        except Exception as exc:  # pragma: no cover - defensive catch-all
            # Never leak raw SDK internals/keys to the caller; log full detail server-side only.
            logger.error("Unhandled error calling %s: %s", self.name, exc, exc_info=True)
            raise ProviderAPIError(self.name, "unexpected error") from exc
        response.duration_ms = int((time.monotonic() - start) * 1000)
        return response

    def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1500,
    ) -> tuple[dict, ProviderResponse]:
        """Call the model and parse a JSON object out of the response text."""
        response = self.complete(system_prompt, user_prompt, temperature=temperature, max_tokens=max_tokens)
        data = extract_json(response.text)
        if data is None:
            raise ProviderAPIError(self.name, "model did not return valid JSON")
        return data, response


def extract_json(text: str) -> Optional[dict]:
    """Best-effort extraction of a JSON object from a model's raw text output."""
    if not text:
        return None
    text = text.strip()
    # Strip markdown code fences if present.
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Fall back to locating the first {...} block.
    brace_match = re.search(r"\{.*\}", text, re.DOTALL)
    if brace_match:
        try:
            return json.loads(brace_match.group(0))
        except json.JSONDecodeError:
            return None
    return None
