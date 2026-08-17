"""
TripPilot AI - Provider Router
==================================
Central place that:
  1. Instantiates the three built-in providers (OpenAI, Anthropic, Gemini).
  2. Routes each task type ("requirements", "planning", "destination_analysis",
     "itinerary", "review") to a preferred provider, configurable via
     environment variables or user Settings.
  3. Implements automatic fallback: if the preferred provider fails with a
     retryable error (rate limit, timeout, API error, unavailable model),
     it transparently tries the next provider in the chain.
  4. Records every call to the AIUsage table for observability.

Adding a new provider later (Mistral, Groq, DeepSeek, OpenRouter, ...) only
requires implementing AIProvider and registering it in `_build_providers`.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

from ai_provider import AIProvider, ProviderError, ProviderNotConfiguredError
from anthropic_provider import AnthropicProvider
from config import Settings, get_settings
from gemini_provider import GeminiProvider
from openai_provider import OpenAIProvider
from schemas import AIResult

logger = logging.getLogger("trippilot.provider_router")

TASK_TYPES = (
    "requirements",
    "planning",
    "destination_analysis",
    "activities",
    "itinerary",
    "budget",
    "review",
)


class ProviderRouter:
    """Owns provider instances and executes calls with fallback + logging."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.providers: dict[str, AIProvider] = self._build_providers()
        self.user_preferred_provider: Optional[str] = None  # set from Settings UI at runtime

    def _build_providers(self) -> dict[str, AIProvider]:
        s = self.settings
        return {
            "openai": OpenAIProvider(s.openai_api_key, s.openai_model),
            "anthropic": AnthropicProvider(s.anthropic_api_key, s.anthropic_model),
            "gemini": GeminiProvider(s.gemini_api_key, s.gemini_model),
        }

    # ------------------------------------------------------------------
    # Routing configuration
    # ------------------------------------------------------------------
    def set_preferred_provider(self, provider: Optional[str]) -> None:
        """Called from Settings when the user picks a preferred provider."""
        if provider in self.providers or provider is None:
            self.user_preferred_provider = provider

    def _task_preferred_provider(self, task: str) -> Optional[str]:
        s = self.settings
        mapping = {
            "requirements": s.task_provider_requirements,
            "planning": s.task_provider_planning,
            "destination_analysis": s.task_provider_destination_analysis,
            "itinerary": s.task_provider_itinerary,
            "review": s.task_provider_review,
        }
        return mapping.get(task)

    def fallback_chain(self, task: str) -> list[str]:
        """Build the ordered list of providers to try for a given task."""
        chain: list[str] = []
        if self.user_preferred_provider:
            chain.append(self.user_preferred_provider)
        task_pref = self._task_preferred_provider(task)
        if task_pref:
            chain.append(task_pref)
        chain.append(self.settings.primary_ai_provider)
        chain.append(self.settings.fallback_ai_provider)
        chain.append(self.settings.secondary_fallback_ai_provider)
        # De-duplicate while preserving order, drop unknown provider names.
        seen = set()
        ordered = []
        for name in chain:
            if name and name in self.providers and name not in seen:
                ordered.append(name)
                seen.add(name)
        return ordered

    def configured_providers(self) -> list[str]:
        return [name for name, p in self.providers.items() if p.is_configured()]

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------
    def run_json_task(
        self,
        task: str,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.3,
        max_tokens: int = 1500,
        db_session=None,
    ) -> AIResult:
        """
        Try each provider in the fallback chain for `task` until one
        succeeds. Returns a uniform AIResult. Logs each attempt to the
        AIUsage table if a db_session is provided.
        """
        chain = self.fallback_chain(task)
        if not chain:
            return AIResult(success=False, error="No AI provider is configured. Add an API key in .env.")

        last_error = ""
        fallback_used = False
        max_attempts_per_provider = max(1, self.settings.max_retries)

        for index, provider_name in enumerate(chain):
            provider = self.providers[provider_name]
            for attempt in range(max_attempts_per_provider):
                start = time.monotonic()
                try:
                    data, response = provider.complete_json(
                        system_prompt, user_prompt, temperature=temperature, max_tokens=max_tokens
                    )
                    duration_ms = int((time.monotonic() - start) * 1000)
                    self._log_usage(
                        db_session, provider_name, response.model, task,
                        success=True, fallback_used=fallback_used,
                        prompt_tokens=response.prompt_tokens,
                        completion_tokens=response.completion_tokens,
                        duration_ms=duration_ms,
                    )
                    return AIResult(
                        success=True,
                        provider=provider_name,
                        model=response.model,
                        data=data,
                        raw_text=response.text,
                        fallback_used=fallback_used,
                        duration_ms=duration_ms,
                    )
                except ProviderError as exc:
                    duration_ms = int((time.monotonic() - start) * 1000)
                    last_error = str(exc)
                    is_not_configured = isinstance(exc, ProviderNotConfiguredError)
                    self._log_usage(
                        db_session, provider_name, provider.model, task,
                        success=False, fallback_used=fallback_used,
                        duration_ms=duration_ms, error_type=exc.error_type,
                    )
                    retrying_same_provider = exc.retryable and attempt < max_attempts_per_provider - 1
                    logger.warning(
                        "Provider '%s' failed for task '%s' (%s), attempt %d/%d. %s",
                        provider_name, task, exc.error_type, attempt + 1, max_attempts_per_provider,
                        "Retrying same provider." if retrying_same_provider else (
                            "Trying next provider." if index < len(chain) - 1 else "No providers left."
                        ),
                    )
                    if not is_not_configured:
                        fallback_used = True
                    if not exc.retryable:
                        break  # non-retryable (e.g. not configured) - move straight to next provider
                    if not retrying_same_provider:
                        break  # exhausted retries for this provider - move to next provider
                    continue  # retry the same provider

        return AIResult(
            success=False,
            error="All configured AI providers are currently unavailable. Please try again shortly.",
            fallback_used=fallback_used,
            data=None,
            raw_text="",
        ) if last_error else AIResult(
            success=False,
            error="No AI provider is configured. Add at least one API key in .env.",
        )

    def _log_usage(
        self, db_session, provider: str, model: str, operation: str, *,
        success: bool, fallback_used: bool, duration_ms: int,
        prompt_tokens: int = 0, completion_tokens: int = 0, error_type: str = "",
    ) -> None:
        if db_session is None:
            return
        try:
            from models import AIUsage
            record = AIUsage(
                provider=provider, model=model or "", operation=operation,
                success=success, fallback_used=fallback_used,
                prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
                duration_ms=duration_ms, error_type=error_type,
            )
            db_session.add(record)
            db_session.commit()
        except Exception:  # pragma: no cover - never let logging break the request
            logger.exception("Failed to write AIUsage record")
            db_session.rollback()


_router_singleton: Optional[ProviderRouter] = None


def get_router() -> ProviderRouter:
    global _router_singleton
    if _router_singleton is None:
        _router_singleton = ProviderRouter()
    return _router_singleton
