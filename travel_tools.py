"""
TripPilot AI - Travel Tool Implementations
==============================================
Concrete implementations of every tool the travel agent can call. Tools
that need AI reasoning (destination research, activity suggestions,
itinerary generation, budget planning) call `provider_router.run_json_task`.
Tools that need external live data (search, weather, currency) go through
the relevant provider abstraction, which transparently falls back to
clearly-labeled demo/estimate data when unconfigured. Deterministic tools
(date math, currency, current date) never touch an AI provider at all.

Every function returns a plain JSON-serializable dict so results can be
logged in AgentExecution.steps and returned directly to the frontend.
"""
from __future__ import annotations

import datetime
import os
from typing import Any, Optional

from sqlalchemy.orm import Session

import models
from currency_provider import CurrencyProviderError, get_currency_provider
from prompts import (
    activity_recommendation_prompt,
    budget_planning_prompt,
    destination_research_prompt,
    itinerary_generation_prompt,
    requirement_extraction_prompt,
    trip_review_prompt,
)
from provider_router import get_router
from schemas import (
    ActivityRecommendations,
    BudgetBreakdown,
    DestinationResearch,
    ExtractedRequirements,
    ItineraryPlan,
    TripReview,
)
from search_provider import SearchProviderError, get_search_provider
from weather_provider import WeatherProviderError, get_weather_provider


def _utc_now() -> datetime.datetime:
    """Naive UTC "now", as the deprecated datetime.utcnow() returned."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Deterministic estimate tables for transport/accommodation (NOT live data -
# always returned with data_mode="estimate"). These are simple, documented
# heuristics, not fabricated live prices.
# ---------------------------------------------------------------------------
_TRANSPORT_BASE_COST = {
    "flight": {"budget": 60, "mid-range": 150, "luxury": 450},
    "train": {"budget": 30, "mid-range": 70, "luxury": 180},
    "bus": {"budget": 15, "mid-range": 30, "luxury": 60},
    "car": {"budget": 40, "mid-range": 70, "luxury": 120},
    "walking": {"budget": 0, "mid-range": 0, "luxury": 0},
    "public_transport": {"budget": 5, "mid-range": 8, "luxury": 15},
}
_TRANSPORT_DURATION_HINT = {
    "flight": "1.5-4 hours (excluding airport time)",
    "train": "3-8 hours depending on distance",
    "bus": "5-12 hours depending on distance",
    "car": "varies with distance and traffic",
    "walking": "local distances only",
    "public_transport": "20-60 minutes for local trips",
}
_ACCOMMODATION_NIGHTLY = {
    "hostel": {"budget": 20, "mid-range": 35, "luxury": 60},
    "hotel": {"budget": 45, "mid-range": 110, "luxury": 320},
    "apartment": {"budget": 40, "mid-range": 90, "luxury": 250},
    "guesthouse": {"budget": 30, "mid-range": 65, "luxury": 150},
}


# ---------------------------------------------------------------------------
# extract_requirements (AI) - understands the raw request and updates the trip
# ---------------------------------------------------------------------------
def extract_requirements(db: Session, trip: models.Trip, raw_request: str) -> dict[str, Any]:
    existing = {
        "origin": trip.origin, "destination": trip.destination, "start_date": trip.start_date,
        "end_date": trip.end_date, "duration_days": trip.duration_days, "budget": trip.budget,
        "currency": trip.currency, "travel_style": trip.travel_style, "interests": trip.interests,
    }
    router = get_router()
    system, user = requirement_extraction_prompt(raw_request, existing)
    result = router.run_json_task("requirements", system, user, db_session=db, max_tokens=900)
    if not result.success:
        return {"error": result.error}

    try:
        extracted = ExtractedRequirements(**result.data)
    except Exception:
        return {"error": "The AI response could not be parsed as trip requirements."}

    record = models.TripRequirement(
        trip_id=trip.id, raw_request=raw_request, extracted=extracted.model_dump(),
        missing_fields=extracted.missing_fields, clarification_question=extracted.clarification_question,
        assumptions_used=extracted.assumptions_used, confidence=extracted.confidence,
        provider_used=result.provider,
    )
    db.add(record)

    if extracted.origin:
        trip.origin = extracted.origin
    if extracted.destination:
        trip.destination = extracted.destination
    if extracted.start_date:
        trip.start_date = extracted.start_date
    if extracted.end_date:
        trip.end_date = extracted.end_date
    assumptions = list(extracted.assumptions_used)
    if extracted.duration_days:
        trip.duration_days = extracted.duration_days
    elif not trip.duration_days:
        trip.duration_days = 3
        assumptions.append("Assumed a 3-day trip since no duration was specified.")
    trip.adults = extracted.adults or trip.adults or 1
    trip.children = extracted.children or trip.children
    if extracted.budget:
        trip.budget = extracted.budget
    if extracted.currency:
        trip.currency = extracted.currency
    if extracted.travel_style:
        trip.travel_style = extracted.travel_style
    if extracted.interests:
        trip.interests = extracted.interests
    if extracted.dietary_preferences:
        trip.dietary_preferences = extracted.dietary_preferences
    if extracted.accommodation_preference:
        trip.accommodation_preference = extracted.accommodation_preference
    if extracted.transportation_preference:
        trip.transportation_preference = extracted.transportation_preference
    if extracted.activity_preferences:
        trip.activity_preferences = extracted.activity_preferences
    if extracted.accessibility_requirements:
        trip.accessibility_requirements = extracted.accessibility_requirements
    if extracted.special_requests:
        trip.special_requests = extracted.special_requests

    trip.assumptions = assumptions
    trip.raw_request = trip.raw_request or raw_request
    trip.ai_provider_used = result.provider

    if not trip.destination:
        trip.status = "needs_info"
        trip.summary = extracted.clarification_question or "Which destination would you like to travel to, and roughly when?"
    else:
        trip.status = "planning"

    db.commit()
    db.refresh(trip)
    return {"trip": trip.to_dict(), "requirement": record.to_dict(), "provider": result.provider, "fallback_used": result.fallback_used}


# ---------------------------------------------------------------------------
# generate_itinerary (AI) - builds/regenerates the day-by-day plan
# ---------------------------------------------------------------------------
def generate_itinerary(db: Session, trip_id: str) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}

    activity_pool = [
        {"name": a.name, "category": a.category, "estimated_cost": a.estimated_cost, "time_of_day": a.time_of_day}
        for a in trip.activities
    ]
    router = get_router()
    system, user = itinerary_generation_prompt(
        trip.destination, trip.duration_days or 3, trip.interests or [], trip.travel_style,
        activity_pool, trip.start_date, "moderate",
    )
    result = router.run_json_task("itinerary", system, user, db_session=db, max_tokens=2200)
    if not result.success:
        return {"error": result.error}
    try:
        itinerary = ItineraryPlan(**result.data)
    except Exception:
        return {"error": "The AI response could not be parsed as an itinerary."}

    db.query(models.ItineraryDay).filter(models.ItineraryDay.trip_id == trip_id).delete()
    created = []
    for day in itinerary.days:
        record = models.ItineraryDay(
            trip_id=trip_id, day_number=day.day_number, date=day.date,
            morning=day.morning, afternoon=day.afternoon, evening=day.evening,
            estimated_cost=day.estimated_cost, transport_notes=day.transport_notes,
            food_recommendations=day.food_recommendations, notes=day.notes,
        )
        db.add(record)
        created.append(record)
    db.commit()
    for r in created:
        db.refresh(r)
    return {
        "itinerary": [r.to_dict() for r in created],
        "overall_notes": itinerary.overall_notes,
        "provider": result.provider,
        "fallback_used": result.fallback_used,
    }


# ---------------------------------------------------------------------------
# review_trip (AI) - checks internal consistency of the current plan
# ---------------------------------------------------------------------------
def review_trip(db: Session, trip_id: str) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}

    trip_summary = {
        "destination": trip.destination,
        "duration_days": trip.duration_days,
        "budget": trip.budget,
        "currency": trip.currency,
        "itinerary_days": len(trip.itinerary_days),
        "budget_total": sum(b.amount for b in trip.budget_items),
        "days": [d.to_dict() for d in trip.itinerary_days],
    }
    router = get_router()
    system, user = trip_review_prompt(trip_summary)
    result = router.run_json_task("review", system, user, db_session=db, max_tokens=800)
    if not result.success:
        return {"error": result.error}
    try:
        review = TripReview(**result.data)
    except Exception:
        return {"error": "The AI response could not be parsed as a review."}
    return {"review": review.model_dump(), "provider": result.provider, "fallback_used": result.fallback_used}


# ---------------------------------------------------------------------------
# search_destination (AI)
# ---------------------------------------------------------------------------
def search_destination(db: Session, trip_id: str) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}

    router = get_router()
    system, user = destination_research_prompt(
        trip.destination, trip.origin, trip.interests or [], trip.travel_style,
    )
    result = router.run_json_task("destination_analysis", system, user, db_session=db, max_tokens=1600)
    if not result.success:
        return {"error": result.error}

    try:
        research = DestinationResearch(**result.data)
    except Exception:
        research = DestinationResearch()

    record = models.ResearchSession(
        trip_id=trip_id,
        destination=trip.destination,
        overview=research.overview,
        best_time_to_visit=research.best_time_to_visit,
        attractions=research.popular_attractions,
        local_transport=research.local_transport,
        food=research.food,
        culture=research.culture,
        safety=research.safety_considerations,
        typical_costs=research.typical_costs,
        neighborhoods=research.neighborhood_suggestions,
        tips=research.useful_tips,
        disadvantages=research.potential_disadvantages,
        data_mode="ai_estimate",
        provider_used=result.provider,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"research": record.to_dict(), "provider": result.provider, "fallback_used": result.fallback_used}


# ---------------------------------------------------------------------------
# search_places (generic web/travel search via SearchProvider)
# ---------------------------------------------------------------------------
def search_places(query: str, max_results: int = 5) -> dict[str, Any]:
    from config import get_settings
    settings = get_settings()
    max_results = max(1, min(int(max_results or 5), settings.max_search_results))
    provider = get_search_provider()
    try:
        results = provider.search(query, max_results=max_results)
    except SearchProviderError as exc:
        return {"error": str(exc)}
    return {"query": query, "data_mode": provider.data_mode, "provider": provider.name, "results": results}


# ---------------------------------------------------------------------------
# search_activities / search_restaurants (AI, shared underlying call)
# ---------------------------------------------------------------------------
def _generate_activity_recommendations(db: Session, trip: models.Trip) -> tuple[Optional[ActivityRecommendations], Any]:
    router = get_router()
    budget_hint = f"total trip budget is {trip.budget} {trip.currency} for {trip.travellers} traveller(s)" if trip.budget else "no specific budget stated"
    system, user = activity_recommendation_prompt(
        trip.destination, trip.interests or [], trip.travel_style, trip.dietary_preferences or [], budget_hint,
    )
    result = router.run_json_task("destination_analysis", system, user, db_session=db, max_tokens=1800)
    if not result.success:
        return None, result
    try:
        return ActivityRecommendations(**result.data), result
    except Exception:
        return ActivityRecommendations(), result


def search_activities(db: Session, trip_id: str) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}
    recs, result = _generate_activity_recommendations(db, trip)
    if recs is None:
        return {"error": result.error}

    created = []
    for a in recs.activities:
        record = models.Activity(
            trip_id=trip_id, name=a.name, category=a.category, description=a.description,
            estimated_cost=a.estimated_cost, duration=a.duration, time_of_day=a.time_of_day,
            source="ai_suggestion",
        )
        db.add(record)
        created.append(record)
    db.commit()
    for r in created:
        db.refresh(r)
    return {"activities": [r.to_dict() for r in created], "provider": result.provider, "fallback_used": result.fallback_used}


def search_restaurants(db: Session, trip_id: str) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}
    recs, result = _generate_activity_recommendations(db, trip)
    if recs is None:
        return {"error": result.error}

    created = []
    for r_item in recs.restaurants:
        record = models.Activity(
            trip_id=trip_id, name=r_item.name, category="restaurant", description=r_item.description,
            estimated_cost=r_item.estimated_cost, duration=r_item.duration, time_of_day=r_item.time_of_day,
            source="ai_suggestion",
        )
        db.add(record)
        created.append(record)
    db.commit()
    for r in created:
        db.refresh(r)
    return {"restaurants": [r.to_dict() for r in created], "provider": result.provider, "fallback_used": result.fallback_used}


# ---------------------------------------------------------------------------
# search_transport (deterministic estimate, not live)
# ---------------------------------------------------------------------------
def search_transport(mode: str, travel_style: str = "mid-range") -> dict[str, Any]:
    mode = (mode or "flight").lower()
    travel_style = travel_style if travel_style in ("budget", "mid-range", "luxury") else "mid-range"
    if mode not in _TRANSPORT_BASE_COST:
        return {"error": f"Unknown transport mode '{mode}'. Supported: {list(_TRANSPORT_BASE_COST)}"}
    base = _TRANSPORT_BASE_COST[mode][travel_style]
    return {
        "mode": mode,
        "travel_style": travel_style,
        "estimated_cost_per_person": base,
        "estimated_duration": _TRANSPORT_DURATION_HINT[mode],
        "data_mode": "estimate",
        "note": "Estimated cost based on typical fares for this travel style - not a live fare lookup.",
    }


# ---------------------------------------------------------------------------
# search_accommodation (deterministic estimate, not live)
# ---------------------------------------------------------------------------
def search_accommodation(accommodation_type: str, travel_style: str = "mid-range", nights: int = 1) -> dict[str, Any]:
    accommodation_type = (accommodation_type or "hotel").lower()
    travel_style = travel_style if travel_style in ("budget", "mid-range", "luxury") else "mid-range"
    if accommodation_type not in _ACCOMMODATION_NIGHTLY:
        accommodation_type = "hotel"
    nightly = _ACCOMMODATION_NIGHTLY[accommodation_type][travel_style]
    nights = max(1, int(nights or 1))
    return {
        "accommodation_type": accommodation_type,
        "travel_style": travel_style,
        "estimated_nightly_cost": nightly,
        "nights": nights,
        "estimated_total_cost": round(nightly * nights, 2),
        "data_mode": "estimate",
        "note": "Estimated nightly rate based on typical prices for this category - not a live availability check.",
    }


# ---------------------------------------------------------------------------
# calculate_budget (AI)
# ---------------------------------------------------------------------------
def calculate_budget(db: Session, trip_id: str) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}

    daily_costs = [d.estimated_cost for d in trip.itinerary_days] if trip.itinerary_days else []

    router = get_router()
    system, user = budget_planning_prompt(
        trip.destination, trip.origin, trip.duration_days, trip.travellers,
        trip.budget, trip.currency, trip.travel_style, daily_costs,
    )
    result = router.run_json_task("budget", system, user, db_session=db, max_tokens=900)
    if not result.success:
        return {"error": result.error}

    try:
        budget = BudgetBreakdown(**result.data)
    except Exception:
        budget = BudgetBreakdown(currency=trip.currency)

    # Replace any previous budget items for this trip with the fresh breakdown.
    db.query(models.BudgetItem).filter(models.BudgetItem.trip_id == trip_id).delete()
    categories = {
        "transport": budget.transport, "accommodation": budget.accommodation, "food": budget.food,
        "activities": budget.activities, "local_transport": budget.local_transport,
        "shopping": budget.shopping, "emergency": budget.emergency, "other": budget.other,
    }
    for category, amount in categories.items():
        db.add(models.BudgetItem(trip_id=trip_id, category=category, amount=amount, currency=budget.currency, notes=budget.notes if category == "other" else ""))

    trip.estimated_total = budget.total or sum(categories.values())
    db.commit()

    items = db.query(models.BudgetItem).filter(models.BudgetItem.trip_id == trip_id).all()
    return {
        "budget": budget.model_dump(),
        "items": [i.to_dict() for i in items],
        "provider": result.provider,
        "fallback_used": result.fallback_used,
    }


# ---------------------------------------------------------------------------
# calculate_trip_duration (deterministic)
# ---------------------------------------------------------------------------
def calculate_trip_duration(start_date: str, end_date: str) -> dict[str, Any]:
    try:
        start = datetime.date.fromisoformat(start_date)
        end = datetime.date.fromisoformat(end_date)
    except (ValueError, TypeError):
        return {"error": "Dates must be in YYYY-MM-DD format."}
    if end < start:
        return {"error": "End date must be on or after start date."}
    duration_days = (end - start).days + 1
    return {"start_date": start_date, "end_date": end_date, "duration_days": duration_days, "nights": duration_days - 1}


# ---------------------------------------------------------------------------
# convert_currency
# ---------------------------------------------------------------------------
def convert_currency(amount: float, from_currency: str, to_currency: str) -> dict[str, Any]:
    provider = get_currency_provider()
    try:
        return provider.convert(amount, from_currency, to_currency)
    except CurrencyProviderError as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# get_weather
# ---------------------------------------------------------------------------
def get_weather(destination: str, month: Optional[int] = None) -> dict[str, Any]:
    provider = get_weather_provider()
    try:
        return provider.get_weather(destination, month)
    except WeatherProviderError as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# get_current_date
# ---------------------------------------------------------------------------
def get_current_date() -> dict[str, Any]:
    now = _utc_now()
    return {"iso_date": now.date().isoformat(), "iso_datetime": now.isoformat(), "weekday": now.strftime("%A")}


# ---------------------------------------------------------------------------
# save_trip / load_trip / update_trip
# ---------------------------------------------------------------------------
def save_trip(db: Session, trip_data: dict) -> dict[str, Any]:
    trip = models.Trip(**{k: v for k, v in trip_data.items() if hasattr(models.Trip, k)})
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return {"trip": trip.to_dict()}


def load_trip(db: Session, trip_id: str) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}
    return {"trip": trip.to_dict()}


def update_trip(db: Session, trip_id: str, updates: dict) -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}
    for key, value in updates.items():
        if hasattr(models.Trip, key) and value is not None:
            setattr(trip, key, value)
    db.commit()
    db.refresh(trip)
    return {"trip": trip.to_dict()}


# ---------------------------------------------------------------------------
# export_itinerary
# ---------------------------------------------------------------------------
def export_itinerary(db: Session, trip_id: str, fmt: str = "markdown") -> dict[str, Any]:
    trip = db.get(models.Trip, trip_id)
    if not trip:
        return {"error": "Trip not found"}

    days = sorted(trip.itinerary_days, key=lambda d: d.day_number)
    budget_items = trip.budget_items

    if fmt == "json":
        import json
        content = json.dumps({
            "trip": trip.to_dict(),
            "itinerary": [d.to_dict() for d in days],
            "budget": [b.to_dict() for b in budget_items],
        }, indent=2, default=str)
    elif fmt == "html":
        days_html = "".join(
            f"<h3>Day {d.day_number} ({d.date or 'date TBC'})</h3>"
            f"<p><b>Morning:</b> {', '.join(d.morning) or '-'}</p>"
            f"<p><b>Afternoon:</b> {', '.join(d.afternoon) or '-'}</p>"
            f"<p><b>Evening:</b> {', '.join(d.evening) or '-'}</p>"
            f"<p><i>Estimated cost: {d.estimated_cost} {trip.currency}</i></p>"
            for d in days
        )
        content = (
            f"<html><head><title>{trip.title or trip.destination} - TripPilot AI</title></head><body>"
            f"<h1>{trip.title or trip.destination}</h1>"
            f"<p>{trip.origin} -> {trip.destination} | {trip.duration_days} days | {trip.travellers} traveller(s)</p>"
            f"<p>{trip.summary}</p>{days_html}</body></html>"
        )
    elif fmt == "txt":
        lines = [f"{trip.title or trip.destination}", f"{trip.origin} -> {trip.destination}", f"{trip.duration_days} days, {trip.travellers} traveller(s)", ""]
        for d in days:
            lines.append(f"Day {d.day_number} ({d.date or 'TBC'})")
            lines.append(f"  Morning: {', '.join(d.morning) or '-'}")
            lines.append(f"  Afternoon: {', '.join(d.afternoon) or '-'}")
            lines.append(f"  Evening: {', '.join(d.evening) or '-'}")
            lines.append(f"  Estimated cost: {d.estimated_cost} {trip.currency}")
            lines.append("")
        content = "\n".join(lines)
    else:  # markdown
        lines = [f"# {trip.title or trip.destination}", "", f"**Route:** {trip.origin} -> {trip.destination}  ", f"**Duration:** {trip.duration_days} days  ", f"**Travellers:** {trip.travellers}  ", f"**Travel style:** {trip.travel_style}  ", "", f"{trip.summary}", ""]
        for d in days:
            lines.append(f"## Day {d.day_number} ({d.date or 'date TBC'})")
            lines.append(f"- **Morning:** {', '.join(d.morning) or '-'}")
            lines.append(f"- **Afternoon:** {', '.join(d.afternoon) or '-'}")
            lines.append(f"- **Evening:** {', '.join(d.evening) or '-'}")
            lines.append(f"- **Estimated cost:** {d.estimated_cost} {trip.currency}")
            if d.food_recommendations:
                lines.append(f"- **Food:** {', '.join(d.food_recommendations)}")
            lines.append("")
        if budget_items:
            lines.append("## Budget Breakdown")
            for b in budget_items:
                lines.append(f"- {b.category}: {b.amount} {b.currency}")
        content = "\n".join(lines)

    os.makedirs("data/exports", exist_ok=True)
    ext = {"markdown": "md", "html": "html", "txt": "txt", "json": "json"}.get(fmt, "md")
    filename = f"data/exports/trippilot_{trip_id[:8]}_{_utc_now().strftime('%Y%m%d_%H%M%S')}.{ext}"
    with open(filename, "w", encoding="utf-8") as fh:
        fh.write(content)

    return {"format": fmt, "path": filename, "content": content}
