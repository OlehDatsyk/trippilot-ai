"""
Tests for the agent orchestration loop. These tests do not require real
AI provider credentials - when no provider is configured, the agent
should still complete gracefully (asking for missing info) rather than
crashing or fabricating a plan.
"""
from config import get_settings
from provider_router import get_router
from schemas import AIResult
from travel_agent import TravelAgent

# Minimal-but-valid canned responses for every AI task the full pipeline
# calls, keyed by the `task` argument passed to run_json_task(). Every
# field has a schema default, so an empty dict is valid wherever the real
# content doesn't matter for the test.
_FAKE_TASK_DATA = {
    "requirements": {"destination": "Rome", "origin": "London", "duration_days": 3, "adults": 1},
    "planning": {},
    "destination_analysis": {},
    "activities": {},
    "itinerary": {"days": []},
    "budget": {},
    "review": {},
}


def test_agent_run_without_ai_keys_asks_for_missing_info(db_session):
    agent = TravelAgent(db_session)
    result = agent.run("I want to go somewhere nice sometime")
    # With no AI provider configured, requirement extraction fails and the
    # agent should gracefully stop and mark the trip as needing more info -
    # never fabricate destination/date/budget details.
    assert result["status"] == "completed"
    assert result["trip_status"] == "needs_info"
    assert "progress" in result
    assert result["trip_id"]


def test_agent_run_with_existing_trip_id(db_session, sample_trip):
    agent = TravelAgent(db_session)
    result = agent.run(sample_trip.raw_request, trip_id=sample_trip.id)
    assert result["trip_id"] == sample_trip.id
    assert result["status"] in ("completed", "failed")


def test_agent_records_execution_log(db_session):
    import models

    agent = TravelAgent(db_session)
    result = agent.run("Plan a trip to Rome")
    execution = db_session.get(models.AgentExecution, result["execution_id"])
    assert execution is not None
    # No hidden chain-of-thought - only high-level step labels.
    for step in execution.steps:
        assert "step" in step and "status" in step


def test_full_successful_run_completes_within_iteration_budget(monkeypatch, db_session):
    """
    Regression test for a real bug: progress-narration steps were counted
    against MAX_AGENT_ITERATIONS alongside actual tool/AI calls, so a
    normal zero-retry successful run (~10 real calls + ~12 narration
    steps) always exceeded the default limit of 10 before finishing, even
    with every provider configured and succeeding. This drives a full
    successful pipeline (every AI call succeeds) and asserts it reaches
    "ready" without tripping MAX_AGENT_ITERATIONS.
    """
    router = get_router()

    def fake_run_json_task(task, system_prompt, user_prompt, *, temperature=0.3, max_tokens=1500, db_session=None):
        return AIResult(success=True, provider="openai", model="fake-model", data=dict(_FAKE_TASK_DATA.get(task, {})))

    monkeypatch.setattr(router, "run_json_task", fake_run_json_task)

    settings = get_settings()
    agent = TravelAgent(db_session)
    result = agent.run("5 days in Rome for 1 adult")

    assert result["status"] == "completed", result
    assert result["trip_status"] == "ready"
    assert not any("MAX_AGENT_ITERATIONS" in (event.get("reason") or "") for event in result.get("fallback_events", []))

    import models
    execution = db_session.get(models.AgentExecution, result["execution_id"])
    assert execution.iterations <= settings.max_agent_iterations
