"""
TripPilot AI - OpenAI Provider
==================================
Thin adapter around the official `openai` SDK implementing the AIProvider
interface. Raises typed ProviderError subclasses so provider_router.py can
decide when to fall back to another provider.
"""
from __future__ import annotations

import logging

from ai_provider import (
    AIProvider,
    ProviderAPIError,
    ProviderRateLimitError,
    ProviderResponse,
    ProviderTimeoutError,
)

logger = logging.getLogger("trippilot.openai_provider")


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self, api_key: str | None, model: str):
        super().__init__(api_key, model)
        self._client = None

    def _get_client(self):
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.api_key, timeout=30.0)
        return self._client

    def _call(self, system_prompt: str, user_prompt: str, *, temperature: float, max_tokens: int) -> ProviderResponse:
        try:
            import openai as openai_sdk
        except ImportError as exc:  # pragma: no cover
            raise ProviderAPIError(self.name, "openai package not installed") from exc

        client = self._get_client()
        try:
            completion = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        except openai_sdk.RateLimitError as exc:
            raise ProviderRateLimitError(self.name) from exc
        except openai_sdk.APITimeoutError as exc:
            raise ProviderTimeoutError(self.name) from exc
        except openai_sdk.APIStatusError as exc:
            raise ProviderAPIError(self.name, f"status {exc.status_code}") from exc
        except openai_sdk.APIError as exc:
            raise ProviderAPIError(self.name, str(exc)) from exc

        choice = completion.choices[0]
        text = choice.message.content or ""
        usage = completion.usage
        return ProviderResponse(
            text=text,
            provider=self.name,
            model=self.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            raw=completion,
        )
