"""
TripPilot AI - Travel Agent (Agentic Workflow Orchestrator)
================================================================
Implements the full agent loop:

  UNDERSTAND REQUEST -> EXTRACT REQUIREMENTS -> CREATE PLAN -> SELECT TOOLS
  -> RESEARCH -> ANALYZE RESULTS -> COMPARE OPTIONS -> CALCULATE BUDGET ->
  GENERATE ITINERARY -> REVIEW PLAN -> RETURN FINAL PLAN

The agent maintains explicit state (AgentState) throughout the run, is
bounded by MAX_AGENT_ITERATIONS / MAX_TOOL_CALLS / AGENT_TIMEOUT_SECONDS,
and records only high-level progress steps (never hidden chain-of-thought)
to the AgentExecution log.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy.orm import Session

import models
import planner
import tools
import travel_tools
from config import get_settings
from provider_router import get_router

logger = logging.getLogger("trippilot.travel_agent")


class AgentTimeoutError(Exception):
    pass


class AgentLimitError(Exception):
    pass


@dataclass
class AgentState:
    request: str
    execution_id: str
    started_at: float = field(default_factory=time.monotonic)
    iterations: int = 0
    tool_calls: int = 0
    tools_used: list[str] = field(default_factory=list)
    progress: list[dict[str, Any]] = field(default_factory=list)  # high-level, user-safe progress
    fallback_events: list[dict[str, Any]] = field(default_factory=list)


class TravelAgent:
    """Orchestrates a bounded, tool-using agent run that plans a full trip."""

    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.router = get_router()

    # ------------------------------------------------------------------
    def run(self, raw_request: str, trip_id: Optional[str] = None) -> dict[str, Any]:
        exec_record = models.AgentExecution(task_description=raw_request, trip_id=trip_id, status="running")
        self.db.add(exec_record)
        self.db.commit()
        self.db.refresh(exec_record)

        state = AgentState(request=raw_request, execution_id=exec_record.id)

        try:
            self._step(state, "Understanding your trip")
            trip = self.db.get(models.Trip, trip_id) if trip_id else None
            if trip is None:
                trip = models.Trip(raw_request=raw_request, status="draft")
                self.db.add(trip)
                self.db.commit()
                self.db.refresh(trip)

            self._step(state, "Creating a plan")
            plan, plan_meta = planner.generate_plan(raw_request, trip_id is not None, db_session=self.db)
            if plan_meta.get("fallback_used") and plan_meta.get("source") == "fallback":
                state.fallback_events.append({"stage": "planning", "reason": plan_meta.get("error", "unavailable")})
            self._check_limits(state)

            # --- Extract requirements ---------------------------------
            self._step(state, "Extracting trip requirements")
            extraction_error = self._extract_requirements(state, trip, raw_request)
            self._check_limits(state)

            if trip.status == "needs_info":
                self._step(state, "Waiting on missing information")
                return self._finish(exec_record, state, trip, plan, status="completed")

            # --- Research destination + weather -----------------------
            self._step(state, "Researching destination")
            self._call_tool(state, "search_destination", {"trip_id": trip.id})
            self._check_limits(state)

            self._step(state, "Checking destination weather")
            month = self._infer_month(trip.start_date)
            self._call_tool(state, "get_weather", {"destination": trip.destination, "month": month})
            self._check_limits(state)

            # --- Compare transport & accommodation options --------------
            self._step(state, "Comparing transport and accommodation options")
            transport_mode = self._infer_transport_mode(trip.transportation_preference)
            transport_result = self._call_tool(state, "search_transport", {"mode": transport_mode, "travel_style": trip.travel_style})
            accommodation_type = self._infer_accommodation_type(trip.accommodation_preference)
            accommodation_result = self._call_tool(
                state, "search_accommodation",
                {"accommodation_type": accommodation_type, "travel_style": trip.travel_style, "nights": max(1, trip.duration_days - 1)},
            )
            self._check_limits(state)

            # --- Find activities & restaurants --------------------------
            self._step(state, "Finding activities")
            self._call_tool(state, "search_activities", {"trip_id": trip.id})
            self._check_limits(state)

            self._step(state, "Finding restaurants")
            self._call_tool(state, "search_restaurants", {"trip_id": trip.id})
            self._check_limits(state)

            # --- Generate itinerary (AI reasoning, not a single tool) ---
            self._step(state, "Building itinerary")
            self._generate_itinerary(state, trip)
            self._check_limits(state)

            # --- Calculate budget -----------------------------------------
            self._step(state, "Calculating budget")
            budget_result = self._call_tool(state, "calculate_budget", {"trip_id": trip.id})
            self._check_limits(state)

            # --- Review plan ------------------------------------------------
            self._step(state, "Reviewing travel plan")
            review = self._review_plan(state, trip)
            self._check_limits(state)

            # --- Finalize ------------------------------------------------
            self.db.refresh(trip)
            trip.status = "ready" if not review or review.get("approved", True) else "ready"
            trip.summary = self._build_summary(trip, transport_result, accommodation_result, budget_result, review)
            self.db.commit()

            self._step(state, "Trip ready")
            return self._finish(exec_record, state, trip, plan, status="completed", review=review)

        except (AgentTimeoutError, AgentLimitError) as exc:
            return self._fail(exec_record, state, str(exc))
        except Exception as exc:  # pragma: no cover - defensive
            logger.error("Travel agent run failed: %s", exc, exc_info=True)
            return self._fail(exec_record, state, "An unexpected error occurred while planning your trip.")

    # ------------------------------------------------------------------
    # Pipeline sub-steps
    # ------------------------------------------------------------------
    def _extract_requirements(self, state: AgentState, trip: models.Trip, raw_request: str) -> Optional[str]:
        state.iterations += 1
        result = travel_tools.extract_requirements(self.db, trip, raw_request)
        if "error" in result:
            state.fallback_events.append({"stage": "requirements", "reason": result["error"]})
            trip.status = "needs_info"
            trip.summary = "Which destination would you like to travel to, and roughly when?"
            self.db.commit()
            return result["error"]
        return None

    def _generate_itinerary(self, state: AgentState, trip: models.Trip) -> None:
        self.db.refresh(trip)
        state.iterations += 1
        if "generate_itinerary" not in state.tools_used:
            state.tools_used.append("generate_itinerary")
        result = travel_tools.generate_itinerary(self.db, trip.id)
        if "error" in result:
            state.fallback_events.append({"stage": "itinerary", "reason": result["error"]})
            state.progress.append({"step": "Itinerary generation", "status": "error"})
            return
        state.progress.append({"step": "Itinerary generation", "status": "done"})

    def _review_plan(self, state: AgentState, trip: models.Trip) -> Optional[dict]:
        self.db.refresh(trip)
        state.iterations += 1
        result = travel_tools.review_trip(self.db, trip.id)
        if "error" in result:
            state.fallback_events.append({"stage": "review", "reason": result["error"]})
            return None
        return result.get("review")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _infer_month(self, start_date: str) -> Optional[int]:
        if not start_date:
            return None
        try:
            import datetime
            return datetime.date.fromisoformat(start_date).month
        except ValueError:
            return None

    def _infer_transport_mode(self, preference: str) -> str:
        preference = (preference or "").lower()
        for mode in ("flight", "train", "bus", "car", "walking", "public_transport"):
            if mode in preference:
                return mode
        return "flight"

    def _infer_accommodation_type(self, preference: str) -> str:
        preference = (preference or "").lower()
        for acc_type in ("hostel", "apartment", "guesthouse", "hotel"):
            if acc_type in preference:
                return acc_type
        return "hotel"

    def _build_summary(self, trip: models.Trip, transport_result, accommodation_result, budget_result, review) -> str:
        budget_total = trip.estimated_total or (budget_result or {}).get("budget", {}).get("total", 0)
        summary = (
            f"{trip.duration_days}-day {trip.travel_style} trip to {trip.destination} for "
            f"{trip.travellers} traveller(s). Estimated total cost: {budget_total:.2f} {trip.currency} "
            f"(this is an AI-generated estimate, not a live quote)."
        )
        if review and not review.get("approved", True):
            summary += " Note: the automated review flagged some inconsistencies - see the review feedback for details."
        return summary

    # ------------------------------------------------------------------
    # State / safety
    # ------------------------------------------------------------------
    def _step(self, state: AgentState, label: str) -> None:
        # NOTE: this only records a high-level, user-facing progress label -
        # it does NOT consume iteration budget. MAX_AGENT_ITERATIONS exists
        # to bound actual AI/tool work (see _call_tool and the AI-reasoning
        # helpers below), not narration. Counting narration here previously
        # meant a normal successful run (~10 real tool/reasoning calls plus
        # ~12 narration steps = ~22) always exceeded the default limit of
        # 10 before finishing, even with no retries or errors.
        state.progress.append({"step": label, "status": "done"})

    def _check_limits(self, state: AgentState) -> None:
        elapsed = time.monotonic() - state.started_at
        if elapsed > self.settings.agent_timeout_seconds:
            raise AgentTimeoutError(f"Trip planning exceeded the {self.settings.agent_timeout_seconds}s timeout.")
        if state.iterations > self.settings.max_agent_iterations:
            raise AgentLimitError(f"Trip planning exceeded MAX_AGENT_ITERATIONS ({self.settings.max_agent_iterations}).")
        if state.tool_calls > self.settings.max_tool_calls:
            raise AgentLimitError(f"Trip planning exceeded MAX_TOOL_CALLS ({self.settings.max_tool_calls}).")

    def _call_tool(self, state: AgentState, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        state.tool_calls += 1
        state.iterations += 1
        if tool_name not in state.tools_used:
            state.tools_used.append(tool_name)
        try:
            result = tools.dispatch(self.db, tool_name, args)
        except Exception as exc:
            logger.error("Tool '%s' failed: %s", tool_name, exc, exc_info=True)
            result = {"error": f"Tool '{tool_name}' failed to execute."}
        if isinstance(result, dict) and "error" in result:
            state.fallback_events.append({"stage": f"tool:{tool_name}", "reason": result["error"]})
        state.progress.append({"step": f"Tool: {tool_name}", "status": "done" if not (isinstance(result, dict) and "error" in result) else "error"})
        return result

    def _finish(self, exec_record: models.AgentExecution, state: AgentState, trip: models.Trip, plan, *, status: str, review: Optional[dict] = None) -> dict[str, Any]:
        duration_ms = int((time.monotonic() - state.started_at) * 1000)
        exec_record.provider_used = trip.ai_provider_used or self.router.user_preferred_provider or self.settings.primary_ai_provider
        exec_record.tools_used = state.tools_used
        exec_record.plan = [s.model_dump() for s in plan.steps]
        exec_record.steps = state.progress
        exec_record.iterations = state.iterations
        exec_record.status = status
        exec_record.fallback_events = state.fallback_events
        exec_record.result_summary = trip.summary
        exec_record.duration_ms = duration_ms
        self.db.commit()

        return {
            "execution_id": exec_record.id,
            "trip_id": trip.id,
            "status": status,
            "trip_status": trip.status,
            "plan": [s.model_dump() for s in plan.steps],
            "progress": state.progress,
            "fallback_events": state.fallback_events,
            "summary": trip.summary,
            "review": review,
            "duration_ms": duration_ms,
        }

    def _fail(self, exec_record: models.AgentExecution, state: AgentState, error: str) -> dict[str, Any]:
        duration_ms = int((time.monotonic() - state.started_at) * 1000)
        exec_record.status = "failed"
        exec_record.error = error
        exec_record.steps = state.progress
        exec_record.tools_used = state.tools_used
        exec_record.iterations = state.iterations
        exec_record.fallback_events = state.fallback_events
        exec_record.duration_ms = duration_ms
        self.db.commit()
        return {
            "execution_id": exec_record.id,
            "status": "failed",
            "error": error,
            "progress": state.progress,
            "duration_ms": duration_ms,
        }
