"""
TripPilot AI - Tool Registry
===============================
Declares every tool available to the travel agent, in a provider-agnostic
schema (name, description, parameters). travel_agent.py uses this registry
to decide which tool to call for a given plan step, and to enforce the
MAX_TOOL_CALLS safety limit. The registry also gives the frontend/API a
place to list "what the agent can do" (see GET /api/tools, used by About).
"""
from __future__ import annotations

from typing import Any, Callable

from sqlalchemy.orm import Session

import travel_tools

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_destination",
        "description": "Research a destination (overview, best time to visit, attractions, costs, tips) using AI general knowledge.",
        "parameters": {"trip_id": "string, required"},
    },
    {
        "name": "search_places",
        "description": "Run a general web/travel search for a free-text query (uses a live provider if configured, otherwise clearly-labeled demo results).",
        "parameters": {"query": "string, required", "max_results": "integer, optional"},
    },
    {
        "name": "search_activities",
        "description": "Generate AI-suggested activities (museums, landmarks, tours, etc.) for a trip's destination and interests.",
        "parameters": {"trip_id": "string, required"},
    },
    {
        "name": "search_restaurants",
        "description": "Generate AI-suggested restaurants for a trip's destination, cuisine, and dietary preferences.",
        "parameters": {"trip_id": "string, required"},
    },
    {
        "name": "search_transport",
        "description": "Get an estimated cost/duration for a transport mode (flight, train, bus, car, walking, public_transport).",
        "parameters": {"mode": "string, required", "travel_style": "string, optional"},
    },
    {
        "name": "search_accommodation",
        "description": "Get an estimated nightly/total cost for an accommodation type (hostel, hotel, apartment, guesthouse).",
        "parameters": {"accommodation_type": "string, required", "travel_style": "string, optional", "nights": "integer, optional"},
    },
    {
        "name": "calculate_budget",
        "description": "Generate a full AI-estimated budget breakdown for a trip and persist it.",
        "parameters": {"trip_id": "string, required"},
    },
    {
        "name": "calculate_trip_duration",
        "description": "Calculate trip duration in days/nights from start and end dates.",
        "parameters": {"start_date": "string YYYY-MM-DD, required", "end_date": "string YYYY-MM-DD, required"},
    },
    {
        "name": "convert_currency",
        "description": "Convert an amount between supported currencies (GBP, EUR, USD, CAD, AUD, UAH, CHF, JPY).",
        "parameters": {"amount": "number, required", "from_currency": "string, required", "to_currency": "string, required"},
    },
    {
        "name": "get_weather",
        "description": "Get destination weather - live if WEATHER_API_KEY is configured, otherwise a clearly-labeled seasonal estimate.",
        "parameters": {"destination": "string, required", "month": "integer 1-12, optional"},
    },
    {
        "name": "get_current_date",
        "description": "Return the current date/time, useful for resolving relative travel dates.",
        "parameters": {},
    },
    {
        "name": "save_trip",
        "description": "Create a new trip record.",
        "parameters": {"trip_data": "object, required"},
    },
    {
        "name": "load_trip",
        "description": "Load a trip record by ID.",
        "parameters": {"trip_id": "string, required"},
    },
    {
        "name": "update_trip",
        "description": "Update fields on an existing trip.",
        "parameters": {"trip_id": "string, required", "updates": "object, required"},
    },
    {
        "name": "export_itinerary",
        "description": "Export a trip's itinerary and budget as markdown/html/txt/json.",
        "parameters": {"trip_id": "string, required", "format": "string, optional"},
    },
]

TOOL_NAMES = {t["name"] for t in TOOL_DEFINITIONS}


def dispatch(db: Session, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute a tool by name with the given arguments. Raises ValueError if unknown."""
    args = args or {}
    handlers: dict[str, Callable[..., dict[str, Any]]] = {
        "search_destination": lambda: travel_tools.search_destination(db, args["trip_id"]),
        "search_places": lambda: travel_tools.search_places(args["query"], args.get("max_results", 5)),
        "search_activities": lambda: travel_tools.search_activities(db, args["trip_id"]),
        "search_restaurants": lambda: travel_tools.search_restaurants(db, args["trip_id"]),
        "search_transport": lambda: travel_tools.search_transport(args.get("mode", "flight"), args.get("travel_style", "mid-range")),
        "search_accommodation": lambda: travel_tools.search_accommodation(
            args.get("accommodation_type", "hotel"), args.get("travel_style", "mid-range"), args.get("nights", 1)
        ),
        "calculate_budget": lambda: travel_tools.calculate_budget(db, args["trip_id"]),
        "calculate_trip_duration": lambda: travel_tools.calculate_trip_duration(args["start_date"], args["end_date"]),
        "convert_currency": lambda: travel_tools.convert_currency(args["amount"], args["from_currency"], args["to_currency"]),
        "get_weather": lambda: travel_tools.get_weather(args["destination"], args.get("month")),
        "get_current_date": lambda: travel_tools.get_current_date(),
        "save_trip": lambda: travel_tools.save_trip(db, args.get("trip_data", {})),
        "load_trip": lambda: travel_tools.load_trip(db, args["trip_id"]),
        "update_trip": lambda: travel_tools.update_trip(db, args["trip_id"], args.get("updates", {})),
        "export_itinerary": lambda: travel_tools.export_itinerary(db, args["trip_id"], args.get("format", "markdown")),
    }
    if tool_name not in handlers:
        raise ValueError(f"Unknown tool: {tool_name}")
    return handlers[tool_name]()
