"""
TripPilot AI - SQLAlchemy ORM Models
=======================================
Stores trips, extracted requirements, itinerary days, activities, budget
items, user preferences, research sessions, agent execution logs, and AI
usage metrics.
"""
from __future__ import annotations

import datetime
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime.datetime:
    # Naive UTC, as datetime.utcnow() returned (deprecated in Python 3.12),
    # so stored values and their JSON form are unchanged.
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class Trip(Base):
    """A single trip: requirements, status, and rollup fields."""

    __tablename__ = "trips"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(200), default="")
    raw_request: Mapped[str] = mapped_column(Text, default="")

    origin: Mapped[str] = mapped_column(String(120), default="")
    destination: Mapped[str] = mapped_column(String(120), default="")
    start_date: Mapped[str] = mapped_column(String(20), default="")
    end_date: Mapped[str] = mapped_column(String(20), default="")
    duration_days: Mapped[int] = mapped_column(Integer, default=0)

    adults: Mapped[int] = mapped_column(Integer, default=1)
    children: Mapped[int] = mapped_column(Integer, default=0)

    budget: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(10), default="GBP")
    travel_style: Mapped[str] = mapped_column(String(30), default="mid-range")

    interests: Mapped[list] = mapped_column(JSON, default=list)
    dietary_preferences: Mapped[list] = mapped_column(JSON, default=list)
    accommodation_preference: Mapped[str] = mapped_column(String(50), default="")
    transportation_preference: Mapped[str] = mapped_column(String(50), default="")
    activity_preferences: Mapped[list] = mapped_column(JSON, default=list)
    accessibility_requirements: Mapped[str] = mapped_column(Text, default="")
    special_requests: Mapped[str] = mapped_column(Text, default="")

    status: Mapped[str] = mapped_column(String(20), default="draft")
    # draft | needs_info | planning | ready | error

    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    # True only for the illustrative example trip(s) seeded on first run -
    # always clearly labeled as an example in the UI, never real AI output
    # presented as something the user created.

    summary: Mapped[str] = mapped_column(Text, default="")
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    estimated_total: Mapped[float] = mapped_column(Float, default=0.0)
    ai_provider_used: Mapped[str] = mapped_column(String(20), default="")

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    itinerary_days: Mapped[list["ItineraryDay"]] = relationship(
        back_populates="trip", cascade="all, delete-orphan", order_by="ItineraryDay.day_number"
    )
    activities: Mapped[list["Activity"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    budget_items: Mapped[list["BudgetItem"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    requirements: Mapped[list["TripRequirement"]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    research_sessions: Mapped[list["ResearchSession"]] = relationship(back_populates="trip", cascade="all, delete-orphan")

    @property
    def travellers(self) -> int:
        return (self.adults or 0) + (self.children or 0)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "raw_request": self.raw_request,
            "origin": self.origin,
            "destination": self.destination,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "duration_days": self.duration_days,
            "adults": self.adults,
            "children": self.children,
            "travellers": self.travellers,
            "budget": self.budget,
            "currency": self.currency,
            "travel_style": self.travel_style,
            "interests": self.interests or [],
            "dietary_preferences": self.dietary_preferences or [],
            "accommodation_preference": self.accommodation_preference,
            "transportation_preference": self.transportation_preference,
            "activity_preferences": self.activity_preferences or [],
            "accessibility_requirements": self.accessibility_requirements,
            "special_requests": self.special_requests,
            "status": self.status,
            "is_demo": self.is_demo,
            "summary": self.summary,
            "assumptions": self.assumptions or [],
            "estimated_total": self.estimated_total,
            "ai_provider_used": self.ai_provider_used,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class TripRequirement(Base):
    """The result of running requirement-extraction AI over the user's raw request."""

    __tablename__ = "trip_requirements"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id"), index=True)

    raw_request: Mapped[str] = mapped_column(Text, default="")
    extracted: Mapped[dict] = mapped_column(JSON, default=dict)
    missing_fields: Mapped[list] = mapped_column(JSON, default=list)
    clarification_question: Mapped[str] = mapped_column(Text, default="")
    assumptions_used: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    provider_used: Mapped[str] = mapped_column(String(20), default="")

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    trip: Mapped["Trip"] = relationship(back_populates="requirements")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trip_id": self.trip_id,
            "extracted": self.extracted or {},
            "missing_fields": self.missing_fields or [],
            "clarification_question": self.clarification_question,
            "assumptions_used": self.assumptions_used or [],
            "confidence": self.confidence,
            "provider_used": self.provider_used,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class ItineraryDay(Base):
    """One day of a trip's itinerary."""

    __tablename__ = "itinerary_days"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id"), index=True)

    day_number: Mapped[int] = mapped_column(Integer, default=1)
    date: Mapped[str] = mapped_column(String(20), default="")

    morning: Mapped[list] = mapped_column(JSON, default=list)
    afternoon: Mapped[list] = mapped_column(JSON, default=list)
    evening: Mapped[list] = mapped_column(JSON, default=list)

    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    transport_notes: Mapped[str] = mapped_column(Text, default="")
    food_recommendations: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    trip: Mapped["Trip"] = relationship(back_populates="itinerary_days")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trip_id": self.trip_id,
            "day_number": self.day_number,
            "date": self.date,
            "morning": self.morning or [],
            "afternoon": self.afternoon or [],
            "evening": self.evening or [],
            "estimated_cost": self.estimated_cost,
            "transport_notes": self.transport_notes,
            "food_recommendations": self.food_recommendations or [],
            "notes": self.notes,
        }


class Activity(Base):
    """A single recommended activity/place, optionally linked to an itinerary day."""

    __tablename__ = "activities"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id"), index=True)
    itinerary_day_id: Mapped[str | None] = mapped_column(ForeignKey("itinerary_days.id"), nullable=True)

    name: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(40), default="")
    # museum | landmark | restaurant | park | tour | beach | shopping | nightlife | family | historical | nature
    description: Mapped[str] = mapped_column(Text, default="")
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    duration: Mapped[str] = mapped_column(String(50), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    time_of_day: Mapped[str] = mapped_column(String(20), default="")

    source: Mapped[str] = mapped_column(String(20), default="ai_suggestion")
    # ai_suggestion | demo_data | live_data

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    trip: Mapped["Trip"] = relationship(back_populates="activities")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trip_id": self.trip_id,
            "itinerary_day_id": self.itinerary_day_id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "estimated_cost": self.estimated_cost,
            "duration": self.duration,
            "location": self.location,
            "time_of_day": self.time_of_day,
            "source": self.source,
        }


class BudgetItem(Base):
    """A single line item in a trip's budget breakdown."""

    __tablename__ = "budget_items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id"), index=True)

    category: Mapped[str] = mapped_column(String(30), default="other")
    # transport | accommodation | food | activities | local_transport | shopping | emergency | other
    amount: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(10), default="GBP")
    notes: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    trip: Mapped["Trip"] = relationship(back_populates="budget_items")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trip_id": self.trip_id,
            "category": self.category,
            "amount": self.amount,
            "currency": self.currency,
            "notes": self.notes,
        }


class UserPreference(Base):
    """Lightweight key/value store for user preferences (single-user app)."""

    __tablename__ = "user_preferences"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    def to_dict(self) -> dict:
        return {"key": self.key, "value": self.value}


class ResearchSession(Base):
    """A destination-research result (overview, attractions, weather, costs, tips)."""

    __tablename__ = "research_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(ForeignKey("trips.id"), index=True)

    destination: Mapped[str] = mapped_column(String(120), default="")
    overview: Mapped[str] = mapped_column(Text, default="")
    best_time_to_visit: Mapped[str] = mapped_column(Text, default="")
    weather_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    attractions: Mapped[list] = mapped_column(JSON, default=list)
    local_transport: Mapped[str] = mapped_column(Text, default="")
    food: Mapped[str] = mapped_column(Text, default="")
    culture: Mapped[str] = mapped_column(Text, default="")
    safety: Mapped[str] = mapped_column(Text, default="")
    typical_costs: Mapped[dict] = mapped_column(JSON, default=dict)
    neighborhoods: Mapped[list] = mapped_column(JSON, default=list)
    tips: Mapped[list] = mapped_column(JSON, default=list)
    disadvantages: Mapped[list] = mapped_column(JSON, default=list)

    data_mode: Mapped[str] = mapped_column(String(10), default="demo")  # demo | live
    provider_used: Mapped[str] = mapped_column(String(20), default="")

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    trip: Mapped["Trip"] = relationship(back_populates="research_sessions")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trip_id": self.trip_id,
            "destination": self.destination,
            "overview": self.overview,
            "best_time_to_visit": self.best_time_to_visit,
            "weather_summary": self.weather_summary or {},
            "attractions": self.attractions or [],
            "local_transport": self.local_transport,
            "food": self.food,
            "culture": self.culture,
            "safety": self.safety,
            "typical_costs": self.typical_costs or {},
            "neighborhoods": self.neighborhoods or [],
            "tips": self.tips or [],
            "disadvantages": self.disadvantages or [],
            "data_mode": self.data_mode,
            "provider_used": self.provider_used,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AgentExecution(Base):
    """One record per agent run - what it did, not its private reasoning."""

    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    trip_id: Mapped[str | None] = mapped_column(ForeignKey("trips.id"), nullable=True, index=True)
    task_description: Mapped[str] = mapped_column(Text, default="")
    provider_used: Mapped[str] = mapped_column(String(20), default="")
    tools_used: Mapped[list] = mapped_column(JSON, default=list)
    plan: Mapped[list] = mapped_column(JSON, default=list)
    steps: Mapped[list] = mapped_column(JSON, default=list)  # high-level progress steps, no chain-of-thought
    iterations: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | completed | failed
    fallback_events: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    result_summary: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "trip_id": self.trip_id,
            "task_description": self.task_description,
            "provider_used": self.provider_used,
            "tools_used": self.tools_used or [],
            "plan": self.plan or [],
            "steps": self.steps or [],
            "iterations": self.iterations,
            "status": self.status,
            "fallback_events": self.fallback_events or [],
            "error": self.error,
            "result_summary": self.result_summary,
            "duration_ms": self.duration_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AIUsage(Base):
    """Tracks every AI provider call for observability. Never stores API keys."""

    __tablename__ = "ai_usage"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(60), default="")
    operation: Mapped[str] = mapped_column(String(50), default="")
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error_type: Mapped[str] = mapped_column(String(100), default="")

    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, default=_now)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "provider": self.provider,
            "model": self.model,
            "operation": self.operation,
            "success": self.success,
            "fallback_used": self.fallback_used,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "duration_ms": self.duration_ms,
            "error_type": self.error_type,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
