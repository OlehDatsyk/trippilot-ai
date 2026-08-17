"""
TripPilot AI - Agent Planner
===============================
Turns a natural-language trip request into a structured, ordered plan of
tool-backed steps. This is the "CREATE PLAN" stage of the agent workflow
described in ARCHITECTURE.md.
"""
from __future__ import annotations

import logging

from prompts import agent_planning_prompt
from provider_router import get_router
from schemas import AgentPlan, PlanStep

logger = logging.getLogger("trippilot.planner")

# Deterministic fallback plan used only when every AI provider is
# unavailable, so the agent workflow can still execute using tools alone
# rather than failing outright. This is a fixed workflow skeleton, not a
# fabricated AI response - no trip content is invented here.
_DEFAULT_STEPS = [
    {"step": 1, "action": "Extract trip requirements", "tool": None},
    {"step": 2, "action": "Research the destination", "tool": "search_destination"},
    {"step": 3, "action": "Check destination weather", "tool": "get_weather"},
    {"step": 4, "action": "Find activities", "tool": "search_activities"},
    {"step": 5, "action": "Find restaurants", "tool": "search_restaurants"},
    {"step": 6, "action": "Estimate transport and accommodation", "tool": "search_transport"},
    {"step": 7, "action": "Build the itinerary", "tool": None},
    {"step": 8, "action": "Calculate the budget", "tool": "calculate_budget"},
    {"step": 9, "action": "Review the plan", "tool": None},
]


def generate_plan(user_request: str, has_existing_trip: bool, db_session=None) -> tuple[AgentPlan, dict]:
    """
    Returns (plan, meta) where meta includes which provider produced the
    plan (or 'fallback' if AI planning was unavailable).
    """
    router = get_router()
    system, user = agent_planning_prompt(user_request, has_existing_trip)
    result = router.run_json_task("planning", system, user, db_session=db_session, max_tokens=900)

    if result.success:
        try:
            data = dict(result.data)
            data["steps"] = [PlanStep(**s) for s in data.get("steps", [])] or [PlanStep(**s) for s in _DEFAULT_STEPS]
            plan = AgentPlan(goal=data.get("goal", user_request), steps=data["steps"])
            return plan, {"provider": result.provider, "fallback_used": result.fallback_used, "source": "ai"}
        except Exception:
            logger.warning("Planner received malformed plan JSON, using fallback plan.")

    plan = AgentPlan(goal=user_request, steps=[PlanStep(**s) for s in _DEFAULT_STEPS])
    return plan, {"provider": "", "fallback_used": True, "source": "fallback", "error": result.error}
