"""
TripPilot AI - Pydantic Schemas
==================================
Structured output contracts used by both the AI provider layer (to parse
and validate model responses) and the FastAPI layer (request/response
bodies).
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# ---------------------------------------------------------------------------
# Enums (as Literals for lightweight validation + easy JSON schema export)
# ---------------------------------------------------------------------------

TravelStyle = Literal[
    "budget", "backpacker", "mid-range", "luxury", "family", "romantic",
    "business", "adventure", "cultural", "relaxed", "food-focused", "custom",
]
BudgetCategory = Literal[
    "transport", "accommodation", "food", "activities", "local_transport",
    "shopping", "emergency", "other",
]
ActivityCategory = Literal[
    "museum", "landmark", "restaurant", "park", "tour", "beach", "shopping",
    "nightlife", "family", "historical", "nature", "other",
]
TransportMode = Literal["flight", "train", "bus", "car", "walking", "public_transport"]
DataMode = Literal["demo", "live", "ai_estimate"]

# ---------------------------------------------------------------------------
# AI structured outputs
# ---------------------------------------------------------------------------

class ExtractedRequirements(BaseModel):
    origin: str = ""
    destination: str = ""
    start_date: str = ""
    end_date: str = ""
    duration_days: int = 0
    adults: int = 1
    children: int = 0
    budget: float = 0.0
    currency: str = "GBP"
    travel_style: TravelStyle = "mid-range"
    interests: list[str] = Field(default_factory=list)
    dietary_preferences: list[str] = Field(default_factory=list)
    accommodation_preference: str = ""
    transportation_preference: str = ""
    activity_preferences: list[str] = Field(default_factory=list)
    accessibility_requirements: str = ""
    special_requests: str = ""
    missing_fields: list[str] = Field(default_factory=list)
    clarification_question: str = ""
    assumptions_used: list[str] = Field(default_factory=list)
    confidence: float = 0.0


class DestinationResearch(BaseModel):
    overview: str = ""
    best_time_to_visit: str = ""
    popular_attractions: list[str] = Field(default_factory=list)
    local_transport: str = ""
    food: str = ""
    culture: str = ""
    safety_considerations: str = ""
    typical_costs: dict[str, str] = Field(default_factory=dict)
    neighborhood_suggestions: list[str] = Field(default_factory=list)
    useful_tips: list[str] = Field(default_factory=list)
    potential_disadvantages: list[str] = Field(default_factory=list)


class ActivitySuggestion(BaseModel):
    name: str = ""
    category: ActivityCategory = "other"
    description: str = ""
    estimated_cost: float = 0.0
    duration: str = ""
    time_of_day: Literal["morning", "afternoon", "evening", "any"] = "any"


class ActivityRecommendations(BaseModel):
    activities: list[ActivitySuggestion] = Field(default_factory=list)
    restaurants: list[ActivitySuggestion] = Field(default_factory=list)


class ItineraryDayPlan(BaseModel):
    day_number: int = 1
    date: str = ""
    morning: list[str] = Field(default_factory=list)
    afternoon: list[str] = Field(default_factory=list)
    evening: list[str] = Field(default_factory=list)
    estimated_cost: float = 0.0
    transport_notes: str = ""
    food_recommendations: list[str] = Field(default_factory=list)
    notes: str = ""


class ItineraryPlan(BaseModel):
    days: list[ItineraryDayPlan] = Field(default_factory=list)
    overall_notes: str = ""


class BudgetBreakdown(BaseModel):
    transport: float = 0.0
    accommodation: float = 0.0
    food: float = 0.0
    activities: float = 0.0
    local_transport: float = 0.0
    shopping: float = 0.0
    emergency: float = 0.0
    other: float = 0.0
    total: float = 0.0
    currency: str = "GBP"
    notes: str = ""


class TripReview(BaseModel):
    budget_consistent: bool = True
    dates_consistent: bool = True
    duration_realistic: bool = True
    has_impossible_schedule: bool = False
    has_duplicate_activities: bool = False
    excessive_travel_time: bool = False
    missing_meals_or_rest: bool = False
    unrealistic_assumptions: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    overall_feedback: str = ""
    approved: bool = True


class TripPlan(BaseModel):
    """Final structured trip plan combining all agent outputs."""
    destination: str = ""
    duration_days: int = 0
    summary: str = ""
    estimated_budget: dict[str, Any] = Field(default_factory=dict)
    itinerary: list[dict] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class PlanStep(BaseModel):
    step: int
    action: str
    tool: Optional[str] = None
    status: Literal["pending", "in_progress", "done", "skipped"] = "pending"


class AgentPlan(BaseModel):
    goal: str
    steps: list[PlanStep] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API request bodies
# ---------------------------------------------------------------------------

class TripCreateRequest(BaseModel):
    raw_request: str = Field(default="", description="Free-text trip description, e.g. 'I want to go from Manchester to Rome...'")
    title: str = ""
    origin: str = ""
    destination: str = ""
    start_date: str = ""
    end_date: str = ""
    duration_days: int = 0
    adults: int = 1
    children: int = 0
    budget: float = 0.0
    currency: str = "GBP"
    travel_style: TravelStyle = "mid-range"
    interests: list[str] = Field(default_factory=list)
    dietary_preferences: list[str] = Field(default_factory=list)
    accommodation_preference: str = ""
    transportation_preference: str = ""
    activity_preferences: list[str] = Field(default_factory=list)
    accessibility_requirements: str = ""
    special_requests: str = ""


class TripUpdateRequest(BaseModel):
    title: Optional[str] = None
    origin: Optional[str] = None
    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: Optional[int] = None
    adults: Optional[int] = None
    children: Optional[int] = None
    budget: Optional[float] = None
    currency: Optional[str] = None
    travel_style: Optional[TravelStyle] = None
    interests: Optional[list[str]] = None
    dietary_preferences: Optional[list[str]] = None
    accommodation_preference: Optional[str] = None
    transportation_preference: Optional[str] = None
    activity_preferences: Optional[list[str]] = None
    accessibility_requirements: Optional[str] = None
    special_requests: Optional[str] = None
    status: Optional[str] = None


class PlanTripRequest(BaseModel):
    regenerate: bool = False


class RegenerateSectionRequest(BaseModel):
    section: Literal["itinerary", "budget", "research", "activities", "full"] = "full"
    instructions: str = ""


class SettingsUpdateRequest(BaseModel):
    preferred_provider: Optional[str] = None
    preferred_currency: Optional[str] = None
    preferred_travel_style: Optional[str] = None
    preferred_pace: Optional[str] = None
    favourite_destinations: Optional[str] = None
    favourite_activities: Optional[str] = None
    preferred_accommodation_type: Optional[str] = None
    preferred_airlines: Optional[str] = None
    default_budget: Optional[str] = None

    model_config = ConfigDict(extra="allow")


class ExportRequest(BaseModel):
    format: Literal["markdown", "html", "txt", "json"] = "markdown"


class CurrencyConvertRequest(BaseModel):
    # Same defaults the endpoint applied before; a non-numeric or infinite
    # amount is now a 422 instead of an unhandled TypeError (HTTP 500).
    amount: float = Field(default=0, allow_inf_nan=False)
    from_currency: str = "GBP"
    to_currency: str = "GBP"


# ---------------------------------------------------------------------------
# Generic AI provider result wrapper
# ---------------------------------------------------------------------------

class AIResult(BaseModel):
    """Uniform return type from any provider call, used internally by the router."""
    success: bool
    provider: str = ""
    model: str = ""
    data: Any = None
    raw_text: str = ""
    error: str = ""
    fallback_used: bool = False
    duration_ms: int = 0
