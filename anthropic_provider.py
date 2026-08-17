"""
TripPilot AI - Anthropic Claude Provider
============================================
Thin adapter around the official `anthropic` SDK implementing the
AIProvider interface.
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

logger = logging.getLogger("trippilot.anthropic_provider")


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self, api_key: str | None, model: str):
        super().__init__(api_key, model)
        self._client = None

    def _get_client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic(api_key=self.api_key, timeout=30.0)
        return self._client

    def _call(self, system_prompt: str, user_prompt: str, *, temperature: float, max_tokens: int) -> ProviderResponse:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise ProviderAPIError(self.name, "anthropic package not installed") from exc

        client = self._get_client()
        # Claude responds most reliably in strict JSON mode when nudged to
        # start its answer with an opening brace.
        try:
            message = client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "content": "{"},
                ],
            )
        except anthropic.RateLimitError as exc:
            raise ProviderRateLimitError(self.name) from exc
        except anthropic.APITimeoutError as exc:
            raise ProviderTimeoutError(self.name) from exc
        except anthropic.APIStatusError as exc:
            raise ProviderAPIError(self.name, f"status {exc.status_code}") from exc
        except anthropic.APIError as exc:
            raise ProviderAPIError(self.name, str(exc)) from exc

        text_parts = [block.text for block in message.content if getattr(block, "type", "") == "text"]
        text = "{" + "".join(text_parts) if text_parts else "{}"
        usage = message.usage
        return ProviderResponse(
            text=text,
            provider=self.name,
            model=self.model,
            prompt_tokens=getattr(usage, "input_tokens", 0) or 0,
            completion_tokens=getattr(usage, "output_tokens", 0) or 0,
            raw=message,
        )
