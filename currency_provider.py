"""
TripPilot AI - Currency Conversion Provider Abstraction
===========================================================
Wraps a keyed exchange-rate API (exchangerate-api.com's v6 endpoint, used
as the reference implementation) when CURRENCY_API_KEY is configured, and
otherwise uses a small, clearly-labeled static fallback rate table. The
fallback table is NOT live data and is documented as such everywhere it is
surfaced - this app never presents a static rate as a current market rate.
"""
from __future__ import annotations

import abc
import logging
from typing import Any

import httpx

from config import get_settings

logger = logging.getLogger("trippilot.currency_provider")

# Static, approximate fallback rates (relative to GBP) used ONLY when no
# live currency API is configured. These are illustrative only and will
# drift from real market rates over time - hence "STATIC_FALLBACK" mode.
_STATIC_RATES_GBP_BASE = {
    "GBP": 1.0,
    "EUR": 1.17,
    "USD": 1.36,
    "CAD": 1.88,
    "AUD": 1.90,
    "UAH": 61.51,
    "CHF": 1.10,
    "JPY": 215.83,
}

SUPPORTED_CURRENCIES = list(_STATIC_RATES_GBP_BASE.keys())


class CurrencyProviderError(Exception):
    pass


class CurrencyProvider(abc.ABC):
    name: str = "base"
    data_mode: str = "demo"

    @abc.abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def convert(self, amount: float, from_currency: str, to_currency: str) -> dict[str, Any]:
        raise NotImplementedError


class StaticFallbackCurrencyProvider(CurrencyProvider):
    """Zero-configuration fallback using a small static rate table."""

    name = "static_fallback"
    data_mode = "demo"

    def is_configured(self) -> bool:
        return True

    def convert(self, amount: float, from_currency: str, to_currency: str) -> dict[str, Any]:
        from_currency = (from_currency or "GBP").upper()
        to_currency = (to_currency or "GBP").upper()
        if from_currency not in _STATIC_RATES_GBP_BASE or to_currency not in _STATIC_RATES_GBP_BASE:
            raise CurrencyProviderError(
                f"Unsupported currency. Supported: {', '.join(SUPPORTED_CURRENCIES)}"
            )
        gbp_amount = amount / _STATIC_RATES_GBP_BASE[from_currency]
        converted = gbp_amount * _STATIC_RATES_GBP_BASE[to_currency]
        rate = _STATIC_RATES_GBP_BASE[to_currency] / _STATIC_RATES_GBP_BASE[from_currency]
        return {
            "amount": amount,
            "from_currency": from_currency,
            "to_currency": to_currency,
            "converted_amount": round(converted, 2),
            "rate": round(rate, 4),
            "data_mode": "static_fallback",
            "note": (
                "STATIC FALLBACK RATE - not a live exchange rate (no CURRENCY_API_KEY "
                "configured). Configure a live provider in .env for accurate current rates."
            ),
        }


class ExchangeRateAPIProvider(CurrencyProvider):
    """Real integration with exchangerate-api.com's v6 endpoint."""

    name = "exchangerate-api"
    data_mode = "live"

    def __init__(self, api_key: str | None):
        self.api_key = api_key

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def convert(self, amount: float, from_currency: str, to_currency: str) -> dict[str, Any]:
        if not self.is_configured():
            raise CurrencyProviderError("Live currency conversion is not configured")
        from_currency = (from_currency or "GBP").upper()
        to_currency = (to_currency or "GBP").upper()
        try:
            response = httpx.get(
                f"https://v6.exchangerate-api.com/v6/{self.api_key}/pair/{from_currency}/{to_currency}/{amount}",
                timeout=15.0,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            logger.error("Currency conversion request failed: %s", exc)
            raise CurrencyProviderError("Live currency conversion is temporarily unavailable.") from exc

        if data.get("result") != "success":
            raise CurrencyProviderError("Live currency conversion returned an error.")

        return {
            "amount": amount,
            "from_currency": from_currency,
            "to_currency": to_currency,
            "converted_amount": round(data.get("conversion_result", 0.0), 2),
            "rate": round(data.get("conversion_rate", 0.0), 4),
            "data_mode": "live",
            "note": "Live exchange rate from exchangerate-api.com.",
        }


def get_currency_provider() -> CurrencyProvider:
    settings = get_settings()
    if settings.currency_api_key:
        return ExchangeRateAPIProvider(settings.currency_api_key)
    return StaticFallbackCurrencyProvider()
