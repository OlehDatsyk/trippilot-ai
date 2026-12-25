"""Tests for the FastAPI app's core endpoints."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient

from app import app


@pytest.fixture()
def client():
    # Using the context manager form ensures FastAPI's startup event
    # (which creates tables and seeds the demo trip) actually runs.
    with TestClient(app) as c:
        yield c


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["application"] == "TripPilot AI"
    assert "ai_providers" in data
    assert "data_providers" in data
    # Ensure no API keys are ever present in the health payload.
    payload_text = str(data)
    assert "sk-" not in payload_text


def test_providers_endpoint_never_exposes_keys(client):
    response = client.get("/api/providers")
    assert response.status_code == 200
    data = response.json()
    assert "sk-" not in str(data)
    assert "configured" in data
    assert "task_routing" in data


def test_trips_list_endpoint(client):
    response = client.get("/api/trips")
    assert response.status_code == 200
    data = response.json()
    assert "trips" in data
    assert isinstance(data["trips"], list)
    # The demo trip should be seeded on first startup.
    assert any(t.get("is_demo") for t in data["trips"])


def test_dashboard_stats_endpoint(client):
    response = client.get("/api/dashboard/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_trips" in data
    assert "ready" in data


def test_tools_endpoint_lists_all_tools(client):
    response = client.get("/api/tools")
    assert response.status_code == 200
    names = {t["name"] for t in response.json()["tools"]}
    for expected in ("search_destination", "calculate_budget", "get_weather", "convert_currency", "export_itinerary"):
        assert expected in names


def test_get_nonexistent_trip_returns_404(client):
    response = client.get("/api/trips/does-not-exist")
    assert response.status_code == 404


def test_create_and_fetch_trip(client):
    response = client.post("/api/trips", json={
        "raw_request": "A weekend trip to Paris",
        "origin": "London",
        "destination": "Paris",
        "adults": 1,
    })
    assert response.status_code == 200
    trip = response.json()
    assert trip["destination"] == "Paris"
    assert trip["is_demo"] is False

    fetched = client.get(f"/api/trips/{trip['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == trip["id"]


def test_delete_trip(client):
    created = client.post("/api/trips", json={"destination": "Berlin"}).json()
    response = client.delete(f"/api/trips/{created['id']}")
    assert response.status_code == 200
    assert client.get(f"/api/trips/{created['id']}").status_code == 404


def test_currency_convert_endpoint_works_without_api_key(client):
    response = client.post("/api/currency/convert", json={"amount": 100, "from_currency": "GBP", "to_currency": "EUR"})
    assert response.status_code == 200
    data = response.json()
    assert "converted_amount" in data
    assert data["data_mode"] in ("static_fallback", "live")


def test_currency_convert_rejects_non_numeric_amount(client):
    response = client.post("/api/currency/convert", json={"amount": "lots", "from_currency": "GBP", "to_currency": "EUR"})
    assert response.status_code == 422


def test_currency_convert_accepts_numeric_string_amount(client):
    response = client.post("/api/currency/convert", json={"amount": "100", "from_currency": "GBP", "to_currency": "EUR"})
    assert response.status_code == 200
    assert response.json()["amount"] == 100


def test_currency_convert_unsupported_currency_is_400(client):
    response = client.post("/api/currency/convert", json={"amount": 5, "from_currency": "XXX", "to_currency": "EUR"})
    assert response.status_code == 400


def test_weather_endpoint_returns_labeled_data_mode(client):
    response = client.get("/api/weather", params={"destination": "Lisbon", "month": 9})
    assert response.status_code == 200
    data = response.json()
    assert data["data_mode"] in ("estimate", "live")


def test_settings_get_and_clear(client):
    response = client.get("/api/settings")
    assert response.status_code == 200
    assert "preferences" in response.json()

    cleared = client.post("/api/settings/clear")
    assert cleared.status_code == 200
    assert cleared.json()["cleared"] is True
