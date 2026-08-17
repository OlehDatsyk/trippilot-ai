"""
TripPilot AI - Google Gemini Provider
=========================================
Thin adapter around the official `google-generativeai` SDK implementing
the AIProvider interface.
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

logger = logging.getLogger("trippilot.gemini_provider")


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, api_key: str | None, model: str):
        super().__init__(api_key, model)
        self._configured = False

    def _ensure_configured(self):
        import google.generativeai as genai
        if not self._configured:
            genai.configure(api_key=self.api_key)
            self._configured = True
        return genai

    def _call(self, system_prompt: str, user_prompt: str, *, temperature: float, max_tokens: int) -> ProviderResponse:
        try:
            import google.generativeai as genai
            from google.api_core import exceptions as google_exceptions
        except ImportError as exc:  # pragma: no cover
            raise ProviderAPIError(self.name, "google-generativeai package not installed") from exc

        genai = self._ensure_configured()
        model = genai.GenerativeModel(
            model_name=self.model,
            system_instruction=system_prompt,
            generation_config={
                "temperature": temperature,
                "max_output_tokens": max_tokens,
                "response_mime_type": "application/json",
            },
        )
        try:
            result = model.generate_content(user_prompt)
        except google_exceptions.ResourceExhausted as exc:
            raise ProviderRateLimitError(self.name) from exc
        except google_exceptions.DeadlineExceeded as exc:
            raise ProviderTimeoutError(self.name) from exc
        except google_exceptions.GoogleAPIError as exc:
            raise ProviderAPIError(self.name, str(exc)) from exc

        text = getattr(result, "text", "") or ""
        usage = getattr(result, "usage_metadata", None)
        prompt_tokens = getattr(usage, "prompt_token_count", 0) if usage else 0
        completion_tokens = getattr(usage, "candidates_token_count", 0) if usage else 0

        return ProviderResponse(
            text=text,
            provider=self.name,
            model=self.model,
            prompt_tokens=prompt_tokens or 0,
            completion_tokens=completion_tokens or 0,
            raw=result,
        )
