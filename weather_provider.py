"""
TripPilot AI - Weather Provider Abstraction
===============================================
Wraps the OpenWeather API (https://openweathermap.org/api) when
WEATHER_API_KEY is configured, and otherwise returns clearly-labeled
seasonal estimate data so the app works with zero configuration. The
application never presents an estimate as a live forecast.
"""
from __future__ import annotations

import abc
import logging
from typing import Any

import httpx

from config import get_settings

logger = logging.getLogger("trippilot.weather_provider")

# Very rough Northern-Hemisphere-biased seasonal averages used ONLY for the
# demo/estimate fallback. Explicitly documented as non-live in every
# response - this is intentionally coarse, not a forecasting model.
_SEASON_ESTIMATES = {
    "winter": {"temperature_c": "2-9", "conditions": "cold, possible rain/snow", "rain_probability": "moderate-high"},
    "spring": {"temperature_c": "10-18", "conditions": "mild, changeable", "rain_probability": "moderate"},
    "summer": {"temperature_c": "20-32", "conditions": "warm to hot, mostly dry", "rain_probability": "low-moderate"},
    "autumn": {"temperature_c": "9-17", "conditions": "cool, changeable", "rain_probability": "moderate"},
}

_MONTH_TO_SEASON = {
    12: "winter", 1: "winter", 2: "winter",
    3: "spring", 4: "spring", 5: "spring",
    6: "summer", 7: "summer", 8: "summer",
    9: "autumn", 10: "autumn", 11: "autumn",
}


class WeatherProviderError(Exception):
    pass


class WeatherProvider(abc.ABC):
    name: str = "base"
    data_mode: str = "demo"

    @abc.abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def get_weather(self, destination: str, month: int | None = None) -> dict[str, Any]:
        raise NotImplementedError


class EstimateWeatherProvider(WeatherProvider):
    """
    Zero-configuration fallback based on generic seasonal patterns. Clearly
    labeled as an estimate, never presented as a live forecast.
    """

    name = "estimate"
    data_mode = "demo"

    def is_configured(self) -> bool:
        return True

    def get_weather(self, destination: str, month: int | None = None) -> dict[str, Any]:
        season = _MONTH_TO_SEASON.get(month or 6, "summer")
        base = _SEASON_ESTIMATES[season]
        return {
            "destination": destination,
            "data_mode": "estimate",
            "season": season,
            "temperature_c_range": base["temperature_c"],
            "conditions": base["conditions"],
            "rain_probability": base["rain_probability"],
            "travel_advice": (
                f"This is a general seasonal ESTIMATE, not a live forecast (no WEATHER_API_KEY "
                f"configured). Typical {season} conditions for most temperate destinations are "
                f"shown; always check a live forecast closer to your travel date."
            ),
        }


class OpenWeatherProvider(WeatherProvider):
    """Real integration with the OpenWeather current-weather API."""

    name = "openweather"
    data_mode = "live"

    def __init__(self, api_key: str | None):
        self.api_key = api_key

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def get_weather(self, destination: str, month: int | None = None) -> dict[str, Any]:
        if not self.is_configured():
            raise WeatherProviderError("OpenWeather is not configured")
        try:
            response = httpx.get(
                "https://api.openweathermap.org/data/2.5/weather",
                params={"q": destination, "appid": self.api_key, "units": "metric"},
                timeout=15.0,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.HTTPError as exc:
            logger.error("OpenWeather request failed: %s", exc)
            raise WeatherProviderError("Live weather data is temporarily unavailable.") from exc

        main = data.get("main", {})
        weather_list = data.get("weather", [])
        conditions = weather_list[0].get("description", "") if weather_list else ""
        return {
            "destination": destination,
            "data_mode": "live",
            "temperature_c": main.get("temp"),
            "feels_like_c": main.get("feels_like"),
            "conditions": conditions,
            "humidity_percent": main.get("humidity"),
            "travel_advice": "Live current conditions from OpenWeather - not a multi-day forecast.",
        }


def get_weather_provider() -> WeatherProvider:
    settings = get_settings()
    if settings.weather_api_key:
        return OpenWeatherProvider(settings.weather_api_key)
    return EstimateWeatherProvider()
