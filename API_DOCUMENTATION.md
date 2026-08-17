# TripPilot AI - API Documentation

Base URL (local): `http://localhost:8000`

All request/response bodies are JSON unless noted. Errors follow FastAPI's
default shape: `{"detail": "<message>"}`. Unhandled server errors return a
generic `500` with no internal detail leaked.

---

## System

### `GET /api/health`
**Purpose:** Liveness/readiness check. Never returns API keys.

**Response 200:**
```json
{
  "status": "ok",
  "application": "TripPilot AI",
  "version": "1.0.0",
  "database": "connected",
  "ai_providers": {
    "openai": {"configured": false, "model": "gpt-4o-mini"},
    "anthropic": {"configured": false, "model": "claude-3-5-sonnet-20241022"},
    "gemini": {"configured": false, "model": "gemini-1.5-flash"}
  },
  "data_providers": {
    "search": {"configured": false, "provider": "demo"},
    "weather": {"configured": false},
    "currency": {"configured": false}
  }
}
```

### `GET /api/providers`
**Purpose:** Full provider status: fallback chain, task routing, configured
data providers. Never returns API keys.

**Response 200:** `{ providers, primary, fallback, secondary_fallback, configured, preferred, task_routing, data_providers }`

### `GET /api/tools`
**Purpose:** List the agent's 15 registered tools (name, description,
parameters) - used by the About page.

**Response 200:** `{ "tools": [ {"name": "...", "description": "...", "parameters": {...}}, ... ] }`

---

## Trips

### `POST /api/trips`
**Purpose:** Create a new trip (structured fields, AI planning not yet run).

**Request:**
```json
{
  "raw_request": "5 days in Lisbon for 2 adults, budget 1500 GBP",
  "origin": "London", "destination": "Lisbon",
  "start_date": "2026-09-01", "end_date": "2026-09-05",
  "adults": 2, "children": 0, "budget": 1500, "currency": "GBP",
  "travel_style": "mid-range", "interests": ["food", "culture"]
}
```
All fields optional except none are strictly required - an empty body
creates a blank draft trip.

**Response 200:** the created `Trip` object (see `Trip.to_dict()` shape below).

**Errors:** `422` on invalid field types (e.g. bad `travel_style` enum value).

### `GET /api/trips?status={status}`
**Purpose:** List trips, optionally filtered by `status`
(`draft`/`needs_info`/`planning`/`ready`/`error`).

**Response 200:** `{ "trips": [Trip, ...] }`

### `GET /api/trips/{trip_id}`
**Response 200:** `Trip` object. **404** if not found.

### `PUT /api/trips/{trip_id}`
**Purpose:** Update trip fields directly (used for manual edits, not AI
regeneration).

**Request:** any subset of `Trip` fields.
**Response 200:** updated `Trip`. **404** if not found.

### `DELETE /api/trips/{trip_id}`
**Response 200:** `{"deleted": true, "id": "..."}`. **404** if not found.

### `POST /api/trips/{trip_id}/duplicate`
**Purpose:** Clone a trip (itinerary, budget, activities included);
duplicates are never marked `is_demo`.

**Response 200:** the new `Trip` object.

---

## Trip Sub-resources

### `GET /api/trips/{trip_id}/itinerary`
**Response 200:** `{ "itinerary": [ItineraryDay, ...] }`

### `GET /api/trips/{trip_id}/budget`
**Response 200:**
```json
{
  "items": [BudgetItem, ...],
  "total": 1180.0,
  "currency": "GBP",
  "stated_budget": 1200.0,
  "remaining": 20.0,
  "per_person": 590.0,
  "percentage_by_category": {"transport": 27.1, "accommodation": 35.6, "...": "..."}
}
```

### `GET /api/trips/{trip_id}/activities?category={category}`
**Response 200:** `{ "activities": [Activity, ...] }`

### `POST /api/trips/{trip_id}/activities`
**Purpose:** Manually add an activity (e.g. from the Itinerary page "Add
Activity" button).

**Request:** `{"name": "...", "category": "other", "description": "", "estimated_cost": 0, "duration": "", "location": "", "time_of_day": "", "itinerary_day_id": null}`
**Response 200:** the created `Activity`.

### `PATCH /api/activities/{activity_id}`
**Request:** any subset of activity fields.
**Response 200:** updated `Activity`. **404** if not found.

### `DELETE /api/activities/{activity_id}`
**Response 200:** `{"deleted": true, "id": "..."}`. **404** if not found.

### `PATCH /api/itinerary/{day_id}`
**Purpose:** Edit a single itinerary day (used for manual edits and for
"Remove day", which clears its content rather than deleting the record).

**Request:** any subset of `morning`, `afternoon`, `evening`,
`estimated_cost`, `transport_notes`, `food_recommendations`, `notes`, `date`.
**Response 200:** updated `ItineraryDay`. **404** if not found.

### `GET /api/trips/{trip_id}/research`
**Response 200:** `{ "research": [ResearchSession, ...] }` (most recent first).

---

## Trip Planning Actions

These call the AI provider chain and honestly report failure if no
provider is configured - they never fabricate a result.

### `POST /api/trips/{trip_id}/plan`
**Purpose:** Run the full agent pipeline on an existing trip (fresh plan or
re-plan).

**Request:** `{"regenerate": true}` (optional)
**Response 200:** the full agent result - `{execution_id, trip_id, status, trip_status, plan, progress, fallback_events, summary, review, duration_ms}`.

### `POST /api/trips/{trip_id}/research`
**Purpose:** Regenerate destination research only.
**Response 200:** a `ResearchSession` dict. **400** if the trip has no
destination yet. **502** if all AI providers fail.

### `POST /api/trips/{trip_id}/itinerary`
**Purpose:** Regenerate the itinerary only.
**Response 200:** `{ "itinerary": [ItineraryDay, ...] }`. **502** on AI failure.

### `POST /api/trips/{trip_id}/budget`
**Purpose:** Recalculate the budget only.
**Response 200:** `{ "budget": {...}, "items": [BudgetItem, ...], "provider": "...", "fallback_used": false }`. **502** on AI failure.

### `POST /api/trips/{trip_id}/review`
**Purpose:** Run the final consistency review only.
**Response 200:** `{ "review": {...} }`. **502** on AI failure.

### `POST /api/trips/{trip_id}/regenerate`
**Purpose:** Regenerate one named section (`research` / `activities` /
`budget` / `itinerary`) or trigger a full re-plan.

**Request:** `{"section": "budget"}`
**Response 200:** the relevant section's result, or the full agent result
if `section` isn't one of the four named sections.

---

## Agent

### `POST /api/agent/run`
**Purpose:** Main entry point - create-or-continue a trip from free text.
Used by the Planner page's "Plan My Trip" and the Dashboard's quick-plan box.

**Request:** `{"request": "5 days in Lisbon...", "trip_id": null}` - at
least one of `request` / `trip_id` is required.
**Response 200:** the full agent result (same shape as `POST /api/trips/{id}/plan`).
**Errors:** `400` if neither `request` nor `trip_id` is provided.

### `GET /api/agent/executions?limit=20`
**Response 200:** `{ "executions": [AgentExecution, ...] }`

### `GET /api/agent/executions/{execution_id}`
**Response 200:** `AgentExecution`. **404** if not found.

---

## Direct Tool Endpoints

Useful standalone, without needing a trip.

### `GET /api/weather?destination={name}&month={1-12}`
**Response 200:** weather dict with `data_mode` (`live` or `estimate`).

### `POST /api/currency/convert`
**Request:** `{"amount": 100, "from_currency": "GBP", "to_currency": "EUR"}`
**Response 200:** `{"amount", "from_currency", "to_currency", "converted_amount", "rate", "data_mode"}`. **400** on unsupported currency.

### `GET /api/search?query={text}&max_results=5`
**Response 200:** search results with `data_mode` (`live` or `demo`).

---

## Settings / Memory

### `GET /api/settings`
**Response 200:** `{ "preferences": {...}, "providers": {...}, "data_providers": {...} }`

### `POST /api/settings`
**Request:** any subset of preference keys (`preferred_provider`,
`preferred_currency`, `preferred_travel_style`, `preferred_pace`,
`preferred_accommodation_type`, `favourite_destinations`,
`favourite_activities`, `preferred_airlines`, `default_budget`).
**Response 200:** `{ "preferences": {...} }`

### `POST /api/settings/clear`
**Response 200:** `{"cleared": true}`

---

## Dashboard / Activity

### `GET /api/dashboard/stats`
**Response 200:** `{"total_trips", "ready", "planning", "needs_info", "total_budget_planned", "provider_usage"}`
(excludes the demo trip from counts).

### `GET /api/activity?limit=30`
**Response 200:** `{ "executions": [AgentExecution, ...], "ai_usage": [AIUsage, ...] }`

---

## Export

### `POST /api/trips/{trip_id}/export`
**Request:** `{"format": "markdown"}` (`markdown` / `html` / `txt` / `json`)
**Response 200:** `{"format", "path", "content"}` - file is also written
under `data/exports/`. **404** if the trip doesn't exist.

---

## Frontend Page Routes

All return server-rendered HTML: `/`, `/planner`, `/dashboard`,
`/trip/{trip_id}`, `/trip/{trip_id}/itinerary`, `/trip/{trip_id}/budget`,
`/trip/{trip_id}/research`, `/trips`, `/settings`, `/providers`, `/about`.

---

## Object Shapes (abridged)

**`Trip`** - `id, title, raw_request, origin, destination, start_date,
end_date, duration_days, adults, children, travellers, budget, currency,
travel_style, interests, dietary_preferences, accommodation_preference,
transportation_preference, activity_preferences, accessibility_requirements,
special_requests, status, is_demo, summary, assumptions, estimated_total,
ai_provider_used, created_at, updated_at`

**`ItineraryDay`** - `id, trip_id, day_number, date, morning, afternoon,
evening, estimated_cost, transport_notes, food_recommendations, notes`

**`BudgetItem`** - `id, trip_id, category, amount, currency, notes`

**`Activity`** - `id, trip_id, name, category, description, estimated_cost,
duration, location, time_of_day, itinerary_day_id, source`

**`ResearchSession`** - `id, trip_id, destination, overview,
best_time_to_visit, weather_summary, attractions, local_transport, food,
culture, safety, typical_costs, neighborhoods, tips, disadvantages,
data_mode, provider_used, created_at`

**`AgentExecution`** - `id, trip_id, task_description, provider_used,
tools_used, plan, steps, iterations, status, fallback_events, error,
result_summary, duration_ms, created_at`
