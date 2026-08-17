"""Tests for deterministic (non-AI) tool behavior - these must not require
any AI provider or external API credentials to pass."""
from travel_tools import (
    calculate_trip_duration,
    convert_currency,
    get_current_date,
    search_accommodation,
    search_transport,
)


def test_calculate_trip_duration_basic():
    result = calculate_trip_duration("2026-09-01", "2026-09-05")
    assert result["duration_days"] == 5
    assert result["nights"] == 4


def test_calculate_trip_duration_invalid_order():
    result = calculate_trip_duration("2026-09-05", "2026-09-01")
    assert "error" in result


def test_calculate_trip_duration_bad_format():
    result = calculate_trip_duration("not-a-date", "2026-09-05")
    assert "error" in result


def test_search_transport_returns_labeled_estimate():
    result = search_transport("flight", "mid-range")
    assert result["data_mode"] == "estimate"
    assert result["estimated_cost_per_person"] > 0
    assert "not a live fare lookup" in result["note"]


def test_search_transport_unknown_mode():
    result = search_transport("teleporter")
    assert "error" in result


def test_search_accommodation_returns_labeled_estimate():
    result = search_accommodation("hotel", "budget", nights=3)
    assert result["data_mode"] == "estimate"
    assert result["nights"] == 3
    assert result["estimated_total_cost"] == round(result["estimated_nightly_cost"] * 3, 2)


def test_convert_currency_static_fallback_without_api_key():
    result = convert_currency(100, "GBP", "EUR")
    assert "error" not in result
    assert result["data_mode"] in ("static_fallback", "live")
    assert result["converted_amount"] > 0


def test_convert_currency_unsupported_currency():
    result = convert_currency(100, "GBP", "XYZ")
    assert "error" in result


def test_get_current_date_shape():
    result = get_current_date()
    assert "iso_date" in result
    assert "weekday" in result
