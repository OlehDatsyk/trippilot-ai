"""
TripPilot AI - FastAPI Application
======================================
Main entry point. Exposes the REST API consumed by the vanilla JS
frontend, serves the frontend itself, and wires together the database,
AI provider router, travel agent, and tools.

Run locally with:
    uvicorn app:app --host 127.0.0.1 --port 8000

In production (Render/Railway):
    uvicorn app:app --host 0.0.0.0 --port $PORT
"""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

import demo_data
import memory
import models
import tools as tool_registry
import travel_tools
from config import get_settings
from database import get_db, init_db
from provider_router import get_router
from schemas import (
    CurrencyConvertRequest,
    ExportRequest,
    PlanTripRequest,
    RegenerateSectionRequest,
    SettingsUpdateRequest,
    TripCreateRequest,
    TripUpdateRequest,
)
from travel_agent import TravelAgent

# ---------------------------------------------------------------------------
# Logging - structured, and explicitly never logs secrets.
# ---------------------------------------------------------------------------
settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("trippilot.app")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    on_startup()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="TripPilot AI",
    description="An autonomous AI travel planning agent that researches destinations, builds itineraries, and estimates budgets.",
    version=settings.app_version,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if not settings.is_production else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    duration_ms = int((time.monotonic() - start) * 1000)
    logger.info("%s %s -> %s (%dms)", request.method, request.url.path, response.status_code, duration_ms)
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Never leak internal error detail (which could include stack traces or
    # provider error text) to the client - log it server-side instead.
    logger.error("Unhandled exception on %s %s: %s", request.method, request.url.path, exc, exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "An unexpected server error occurred."})


# ---------------------------------------------------------------------------
# Startup: create tables + seed one example trip
# ---------------------------------------------------------------------------
def on_startup() -> None:
    init_db()
    _seed_demo_trip()
    logger.info("TripPilot AI started.")


def _seed_demo_trip() -> None:
    from database import db_session

    with db_session() as db:
        existing_demo = db.query(models.Trip).filter(models.Trip.is_demo == True).first()  # noqa: E712
        if existing_demo:
            return
        data = demo_data.build_demo_trip()
        trip = models.Trip(**data["trip"])
        db.add(trip)
        db.flush()

        for day in data["itinerary"]:
            db.add(models.ItineraryDay(trip_id=trip.id, **day))
        for item in data["budget"]:
            db.add(models.BudgetItem(trip_id=trip.id, **item))
        for activity in data["activities"]:
            db.add(models.Activity(trip_id=trip.id, **activity))
        db.add(models.ResearchSession(trip_id=trip.id, **data["research"]))
        logger.info("Seeded one example demo trip (is_demo=True).")


# ===========================================================================
# Health & Providers
# ===========================================================================
@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.query(func.count(models.Trip.id)).scalar()
        db_status = "connected"
    except Exception:
        db_status = "error"
    return {
        "status": "ok",
        "application": settings.app_name,
        "version": settings.app_version,
        "database": db_status,
        "ai_providers": settings.masked_status(),
        "data_providers": settings.data_provider_status(),
    }


@app.get("/api/providers")
def list_providers():
    router = get_router()
    return {
        "providers": settings.masked_status(),
        "primary": settings.primary_ai_provider,
        "fallback": settings.fallback_ai_provider,
        "secondary_fallback": settings.secondary_fallback_ai_provider,
        "configured": router.configured_providers(),
        "preferred": router.user_preferred_provider,
        "task_routing": {
            "requirements": settings.task_provider_requirements,
            "planning": settings.task_provider_planning,
            "destination_analysis": settings.task_provider_destination_analysis,
            "itinerary": settings.task_provider_itinerary,
            "review": settings.task_provider_review,
        },
        "data_providers": settings.data_provider_status(),
    }


@app.get("/api/tools")
def list_tools():
    return {"tools": tool_registry.TOOL_DEFINITIONS}


# ===========================================================================
# Trips - CRUD
# ===========================================================================
@app.post("/api/trips")
def create_trip(payload: TripCreateRequest, db: Session = Depends(get_db)):
    trip = models.Trip(**payload.model_dump())
    if not trip.title:
        trip.title = trip.destination or "New Trip"
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return trip.to_dict()


@app.get("/api/trips")
def list_trips(status: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(models.Trip)
    if status:
        q = q.filter(models.Trip.status == status)
    rows = q.order_by(models.Trip.created_at.desc()).all()
    return {"trips": [t.to_dict() for t in rows]}


@app.get("/api/trips/{trip_id}")
def get_trip(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    return trip.to_dict()


@app.put("/api/trips/{trip_id}")
def update_trip_endpoint(trip_id: str, payload: TripUpdateRequest, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    updates = payload.model_dump(exclude_none=True)
    for key, value in updates.items():
        setattr(trip, key, value)
    db.commit()
    db.refresh(trip)
    return trip.to_dict()


@app.delete("/api/trips/{trip_id}")
def delete_trip(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    db.delete(trip)
    db.commit()
    return {"deleted": True, "id": trip_id}


@app.post("/api/trips/{trip_id}/duplicate")
def duplicate_trip(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    data = trip.to_dict()
    for field_name in ("id", "created_at", "updated_at", "travellers"):
        data.pop(field_name, None)
    data["title"] = f"{data.get('title') or data.get('destination')} (copy)"
    data["is_demo"] = False
    new_trip = models.Trip(**data)
    db.add(new_trip)
    db.commit()
    db.refresh(new_trip)

    for day in trip.itinerary_days:
        d = day.to_dict()
        for f in ("id", "trip_id"):
            d.pop(f, None)
        db.add(models.ItineraryDay(trip_id=new_trip.id, **d))
    for item in trip.budget_items:
        b = item.to_dict()
        for f in ("id", "trip_id"):
            b.pop(f, None)
        db.add(models.BudgetItem(trip_id=new_trip.id, **b))
    for activity in trip.activities:
        a = activity.to_dict()
        for f in ("id", "trip_id", "itinerary_day_id"):
            a.pop(f, None)
        db.add(models.Activity(trip_id=new_trip.id, **a))
    db.commit()
    db.refresh(new_trip)
    return new_trip.to_dict()


# ===========================================================================
# Trip sub-resources
# ===========================================================================
@app.get("/api/trips/{trip_id}/itinerary")
def get_itinerary(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    return {"itinerary": [d.to_dict() for d in trip.itinerary_days]}


@app.get("/api/trips/{trip_id}/budget")
def get_budget(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    items = trip.budget_items
    total = sum(i.amount for i in items)
    breakdown = {i.category: i.amount for i in items}
    return {
        "items": [i.to_dict() for i in items],
        "total": total,
        "currency": trip.currency,
        "stated_budget": trip.budget,
        "remaining": round(trip.budget - total, 2) if trip.budget else None,
        "per_person": round(total / trip.travellers, 2) if trip.travellers else total,
        "percentage_by_category": {k: round((v / total) * 100, 1) if total else 0 for k, v in breakdown.items()},
    }


@app.get("/api/trips/{trip_id}/activities")
def get_activities(trip_id: str, category: Optional[str] = None, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    activities = trip.activities
    if category:
        activities = [a for a in activities if a.category == category]
    return {"activities": [a.to_dict() for a in activities]}


@app.post("/api/trips/{trip_id}/activities")
def add_activity(trip_id: str, payload: dict, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    activity = models.Activity(
        trip_id=trip_id,
        name=payload.get("name", ""), category=payload.get("category", "other"),
        description=payload.get("description", ""), estimated_cost=payload.get("estimated_cost", 0.0),
        duration=payload.get("duration", ""), location=payload.get("location", ""),
        time_of_day=payload.get("time_of_day", ""), itinerary_day_id=payload.get("itinerary_day_id"),
        source="manual",
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return activity.to_dict()


@app.patch("/api/activities/{activity_id}")
def update_activity(activity_id: str, payload: dict, db: Session = Depends(get_db)):
    activity = db.get(models.Activity, activity_id)
    if not activity:
        raise HTTPException(404, "Activity not found")
    for field_name in ("name", "category", "description", "estimated_cost", "duration", "location", "time_of_day", "itinerary_day_id"):
        if field_name in payload:
            setattr(activity, field_name, payload[field_name])
    db.commit()
    db.refresh(activity)
    return activity.to_dict()


@app.delete("/api/activities/{activity_id}")
def delete_activity(activity_id: str, db: Session = Depends(get_db)):
    activity = db.get(models.Activity, activity_id)
    if not activity:
        raise HTTPException(404, "Activity not found")
    db.delete(activity)
    db.commit()
    return {"deleted": True, "id": activity_id}


@app.patch("/api/itinerary/{day_id}")
def update_itinerary_day(day_id: str, payload: dict, db: Session = Depends(get_db)):
    day = db.get(models.ItineraryDay, day_id)
    if not day:
        raise HTTPException(404, "Itinerary day not found")
    for field_name in ("morning", "afternoon", "evening", "estimated_cost", "transport_notes", "food_recommendations", "notes", "date"):
        if field_name in payload:
            setattr(day, field_name, payload[field_name])
    db.commit()
    db.refresh(day)
    return day.to_dict()


@app.get("/api/trips/{trip_id}/research")
def get_research(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    sessions = sorted(trip.research_sessions, key=lambda r: r.created_at, reverse=True)
    return {"research": [r.to_dict() for r in sessions]}


# ===========================================================================
# Trip planning actions
# ===========================================================================
@app.post("/api/trips/{trip_id}/plan")
def plan_trip(trip_id: str, payload: PlanTripRequest, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    agent = TravelAgent(db)
    return agent.run(trip.raw_request or f"Plan a trip to {trip.destination}", trip_id=trip_id)


@app.post("/api/trips/{trip_id}/research")
def research_trip(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    if not trip.destination:
        raise HTTPException(400, "Trip has no destination yet.")
    result = travel_tools.search_destination(db, trip_id)
    if "error" in result:
        raise HTTPException(502, result["error"])
    return result


@app.post("/api/trips/{trip_id}/itinerary")
def generate_itinerary_endpoint(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    result = travel_tools.generate_itinerary(db, trip_id)
    if "error" in result:
        raise HTTPException(502, result["error"])
    return result


@app.post("/api/trips/{trip_id}/budget")
def calculate_budget_endpoint(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    result = travel_tools.calculate_budget(db, trip_id)
    if "error" in result:
        raise HTTPException(502, result["error"])
    return result


@app.post("/api/trips/{trip_id}/review")
def review_trip_endpoint(trip_id: str, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")
    result = travel_tools.review_trip(db, trip_id)
    if "error" in result:
        raise HTTPException(502, result["error"])
    return result


@app.post("/api/trips/{trip_id}/regenerate")
def regenerate_section(trip_id: str, payload: RegenerateSectionRequest, db: Session = Depends(get_db)):
    trip = db.get(models.Trip, trip_id)
    if not trip:
        raise HTTPException(404, "Trip not found")

    if payload.section == "research":
        result = travel_tools.search_destination(db, trip_id)
    elif payload.section == "activities":
        result = travel_tools.search_activities(db, trip_id)
    elif payload.section == "budget":
        result = travel_tools.calculate_budget(db, trip_id)
    elif payload.section == "itinerary":
        result = travel_tools.generate_itinerary(db, trip_id)
    else:  # full re-plan
        agent = TravelAgent(db)
        return agent.run(trip.raw_request or f"Plan a trip to {trip.destination}", trip_id=trip_id)

    if "error" in result:
        raise HTTPException(502, result["error"])
    return result


# ===========================================================================
# Agent - main entry point (create-or-continue a trip from free text)
# ===========================================================================
@app.post("/api/agent/run")
def run_agent(payload: dict, db: Session = Depends(get_db)):
    raw_request = (payload or {}).get("request", "").strip()
    trip_id = (payload or {}).get("trip_id")
    if not raw_request and not trip_id:
        raise HTTPException(400, "Provide a trip request or an existing trip_id.")
    agent = TravelAgent(db)
    return agent.run(raw_request, trip_id=trip_id)


@app.get("/api/agent/executions")
def list_agent_executions(limit: int = 20, db: Session = Depends(get_db)):
    rows = db.query(models.AgentExecution).order_by(models.AgentExecution.created_at.desc()).limit(limit).all()
    return {"executions": [r.to_dict() for r in rows]}


@app.get("/api/agent/executions/{execution_id}")
def get_agent_execution(execution_id: str, db: Session = Depends(get_db)):
    row = db.get(models.AgentExecution, execution_id)
    if not row:
        raise HTTPException(404, "Execution not found")
    return row.to_dict()


# ===========================================================================
# Direct tool endpoints (weather / currency / search) - useful standalone
# ===========================================================================
@app.get("/api/weather")
def weather_endpoint(destination: str, month: Optional[int] = None):
    return travel_tools.get_weather(destination, month)


@app.post("/api/currency/convert")
def currency_convert_endpoint(payload: CurrencyConvertRequest):
    result = travel_tools.convert_currency(payload.amount, payload.from_currency, payload.to_currency)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@app.get("/api/search")
def search_endpoint(query: str, max_results: int = 5):
    return travel_tools.search_places(query, max_results)


# ===========================================================================
# Settings / Memory
# ===========================================================================
@app.get("/api/settings")
def get_settings_endpoint(db: Session = Depends(get_db)):
    return {"preferences": memory.get_all(db), "providers": settings.masked_status(), "data_providers": settings.data_provider_status()}


@app.post("/api/settings")
def update_settings_endpoint(payload: SettingsUpdateRequest, db: Session = Depends(get_db)):
    values = payload.model_dump(exclude_none=True)
    router = get_router()
    if "preferred_provider" in values:
        router.set_preferred_provider(values["preferred_provider"] or None)
    updated = memory.set_many(db, values)
    return {"preferences": updated}


@app.post("/api/settings/clear")
def clear_settings(db: Session = Depends(get_db)):
    memory.clear_all(db)
    return {"cleared": True}


# ===========================================================================
# Dashboard / Activity
# ===========================================================================
@app.get("/api/dashboard/stats")
def dashboard_stats(db: Session = Depends(get_db)):
    trips = db.query(models.Trip).filter(models.Trip.is_demo == False).all()  # noqa: E712
    total_trips = len(trips)
    ready = len([t for t in trips if t.status == "ready"])
    planning = len([t for t in trips if t.status in ("planning", "draft")])
    needs_info = len([t for t in trips if t.status == "needs_info"])
    total_budget_planned = sum(t.estimated_total or 0 for t in trips)
    provider_counts: dict[str, int] = {}
    for t in trips:
        if t.ai_provider_used:
            provider_counts[t.ai_provider_used] = provider_counts.get(t.ai_provider_used, 0) + 1
    return {
        "total_trips": total_trips,
        "ready": ready,
        "planning": planning,
        "needs_info": needs_info,
        "total_budget_planned": round(total_budget_planned, 2),
        "provider_usage": provider_counts,
    }


@app.get("/api/activity")
def activity(limit: int = 30, db: Session = Depends(get_db)):
    executions = db.query(models.AgentExecution).order_by(models.AgentExecution.created_at.desc()).limit(limit).all()
    usage = db.query(models.AIUsage).order_by(models.AIUsage.created_at.desc()).limit(limit).all()
    return {
        "executions": [e.to_dict() for e in executions],
        "ai_usage": [u.to_dict() for u in usage],
    }


# ===========================================================================
# Export
# ===========================================================================
@app.post("/api/trips/{trip_id}/export")
def export_trip(trip_id: str, payload: ExportRequest, db: Session = Depends(get_db)):
    result = travel_tools.export_itinerary(db, trip_id, payload.format)
    if "error" in result:
        raise HTTPException(404, result["error"])
    return result


# ===========================================================================
# Frontend page routes
# ===========================================================================
def _render(request: Request, name: str, **context):
    return templates.TemplateResponse(request, name, context)


@app.get("/")
def page_landing(request: Request):
    return _render(request, "landing.html")

@app.get("/planner")
def page_planner(request: Request):
    return _render(request, "planner.html")

@app.get("/dashboard")
def page_dashboard(request: Request):
    return _render(request, "dashboard.html")

@app.get("/trip/{trip_id}")
def page_trip_details(request: Request, trip_id: str):
    return _render(request, "trip_details.html", trip_id=trip_id)

@app.get("/trip/{trip_id}/itinerary")
def page_itinerary(request: Request, trip_id: str):
    return _render(request, "itinerary.html", trip_id=trip_id)

@app.get("/trip/{trip_id}/budget")
def page_budget(request: Request, trip_id: str):
    return _render(request, "budget.html", trip_id=trip_id)

@app.get("/trip/{trip_id}/research")
def page_research(request: Request, trip_id: str):
    return _render(request, "research.html", trip_id=trip_id)

@app.get("/trips")
def page_saved_trips(request: Request):
    return _render(request, "saved_trips.html")

@app.get("/settings")
def page_settings(request: Request):
    return _render(request, "settings.html")

@app.get("/providers")
def page_providers(request: Request):
    return _render(request, "providers.html")

@app.get("/about")
def page_about(request: Request):
    return _render(request, "about.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host=settings.host, port=settings.port, reload=True)
