# TripPilot AI - Architecture

## 1. High-level diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│  Browser - vanilla HTML/CSS/JS (templates/, static/)                │
│  Landing · Planner · Dashboard · Trip Details · Itinerary · Budget  │
│  Research · Saved Trips · Settings · Providers · About              │
└───────────────────────────────┬───────────────────────────────────┘
                                 │ fetch() -> JSON (Api wrapper in api.js)
                                 ▼
┌─────────────────────────────────────────────────────────────────────┐
│  FastAPI app (app.py)                                                │
│  - Frontend page routes -> Jinja2Templates                            │
│  - REST API (trips, planning, research, budget, settings, export)    │
│  - Global exception handler (never leaks internals)                  │
│  - Structured request logging middleware                             │
└───────────────────────────────┬───────────────────────────────────┘
                                 │
                 ┌───────────────┼────────────────┐
                 ▼               ▼                ▼
        TravelAgent      travel_tools.py      memory.py
    (travel_agent.py)   (15 tools + AI      (lightweight
                          reasoning steps)    user preferences)
                 │               │
                 │      ┌────────┴─────────┐
                 │      ▼                  ▼
                 │  provider_router.py   search_provider.py
                 │  (AI fallback chain)  weather_provider.py
                 │      │                currency_provider.py
                 │      ▼                (live API or labeled
                 │  OpenAIProvider        demo/estimate fallback)
                 │  AnthropicProvider
                 │  GeminiProvider
                 ▼
            planner.py (high-level plan; AI or deterministic fallback)
                 │
                 ▼
        database.py / models.py (SQLAlchemy - SQLite dev, Postgres-ready)
```

## 2. Frontend

Server-rendered Jinja2 templates (`templates/base.html` + per-page
templates) with vanilla JS (`static/js/*.js`) - no build step, no
framework. `static/js/api.js` provides a small `Api` fetch wrapper;
`static/js/ui.js` handles theme persistence (`localStorage`), toasts, and
nav highlighting; `static/js/helpers.js` provides shared rendering helpers
(`escapeHtml`, `statusTag`, `dataModeTag`, `tripCardHtml`,
`renderAgentProgress`). Each page has one dedicated script
(`planner.js`, `dashboard.js`, `trip_details.js`, `itinerary.js`,
`budget.js`, `research.js`, `saved_trips.js`, `settings.js`,
`providers.js`, `about.js`).

## 3. FastAPI backend (`app.py`)

Single FastAPI application exposing:

- Frontend page routes (`/`, `/planner`, `/dashboard`, `/trip/{id}`, ...)
- A REST API under `/api/*` (see `API_DOCUMENTATION.md`)
- A startup event that calls `init_db()` and seeds exactly one hand-written
  demo trip (`is_demo=True`) if the database is empty
- CORS middleware, a request-timing logging middleware, and a global
  exception handler that returns a generic message on unhandled errors
  (never a raw traceback or provider error body)

## 4. Travel Agent (`travel_agent.py`)

`TravelAgent.run(raw_request, trip_id=None)` executes a bounded pipeline:

1. **Understand request** - log a high-level progress step
2. **Create plan** - `planner.generate_plan()` (AI-authored plan, or a
   deterministic 9-step fallback plan if no provider is available -
   explicitly *not* fabricated trip content, just a fixed workflow outline)
3. **Extract requirements** - `travel_tools.extract_requirements()`; if the
   destination still can't be determined, the trip is marked `needs_info`
   and the run ends early with a clarification question
4. **Research destination** - tool call: `search_destination`
5. **Check weather** - tool call: `get_weather`
6. **Compare transport & accommodation** - tool calls: `search_transport`,
   `search_accommodation`
7. **Find activities & restaurants** - tool calls: `search_activities`,
   `search_restaurants`
8. **Build itinerary** - `travel_tools.generate_itinerary()`
9. **Calculate budget** - tool call: `calculate_budget`
10. **Review plan** - `travel_tools.review_trip()`
11. **Finalize** - trip status set to `ready`, a plain-language summary is
    generated, and an `AgentExecution` record is written

`AgentState` (a dataclass) tracks `iterations`, `tool_calls`, `tools_used`,
`progress` (high-level, user-safe step labels only), and `fallback_events`
throughout the run. `_check_limits()` raises `AgentTimeoutError` or
`AgentLimitError` if `AGENT_TIMEOUT_SECONDS`, `MAX_AGENT_ITERATIONS`, or
`MAX_TOOL_CALLS` is exceeded, which the top-level `run()` catches and turns
into a clean `failed` result rather than an infinite loop or a crash.

## 5. Planner (`planner.py`)

Produces the ordered high-level plan shown to the user (`AgentPlan` /
`PlanStep`, structured via Pydantic). Tries the AI provider chain first;
if no provider is configured or all fail, falls back to `_DEFAULT_STEPS`, a
fixed 9-step outline of the same pipeline described above. This fallback
is deterministic scaffolding, not invented trip content.

## 6. AI Provider Layer

- **`ai_provider.py`** - abstract `AIProvider` base class, typed exception
  hierarchy (`ProviderError`, `ProviderNotConfiguredError`,
  `ProviderRateLimitError`, `ProviderTimeoutError`, `ProviderAPIError`), and
  `extract_json()`, a defensive JSON parser that handles markdown code
  fences and brace-matching fallback so slightly-malformed model output
  still parses when possible.
- **`openai_provider.py` / `anthropic_provider.py` / `gemini_provider.py`**
  - concrete adapters. Each requests JSON-mode output using its SDK's
  native mechanism (OpenAI `response_format={"type":"json_object"}`,
  Anthropic assistant-turn prefill with `"{"`, Gemini
  `response_mime_type: "application/json"`).
- **`provider_router.py`** - `ProviderRouter.run_json_task(task, system,
  user)` builds a fallback chain (user preference -> per-task override ->
  primary -> fallback -> secondary fallback, de-duplicated), and for each
  provider in the chain, retries a retryable failure up to
  `settings.max_retries` times before moving on. Every attempt is logged to
  the `AIUsage` table via `_log_usage()` (provider, model, operation,
  success, fallback_used, token counts, duration, error type - never the
  prompt text or the API key). Returns a uniform `AIResult`
  (`success`, `provider`, `model`, `data`, `fallback_used`, `error`).

## 7. Tool System

`tools.py` defines `TOOL_DEFINITIONS` - a JSON-schema-like list of the 15
required tools (name, description, parameters) - and `dispatch(db,
tool_name, args)`, which maps a tool name to its implementation in
`travel_tools.py`. `TravelAgent._call_tool()` is the only place tools are
actually invoked during an agent run; it records the call in
`AgentState.tools_used` and `AgentState.progress` whether it succeeds or
fails, so the agent never claims to have used a tool it didn't call.

`travel_tools.py` also hosts three AI-driven reasoning functions that are
*not* part of the official 15-tool list but are used both by the agent and
directly by dedicated API endpoints so users can regenerate one section at
a time: `extract_requirements()`, `generate_itinerary()`, `review_trip()`.

## 8. External Data Providers

Each has an abstract base class, a zero-configuration fallback
implementation, and a real-API implementation, selected by a factory
function based on whether an API key is configured:

| Domain    | File                  | Fallback (no key)                     | Live (with key)         |
|-----------|------------------------|----------------------------------------|--------------------------|
| Search    | `search_provider.py`   | `DemoSearchProvider` (labeled placeholders) | `TavilySearchProvider`   |
| Weather   | `weather_provider.py`  | `EstimateWeatherProvider` (seasonal averages) | `OpenWeatherProvider`    |
| Currency  | `currency_provider.py` | `StaticFallbackCurrencyProvider` (fixed rate table) | `ExchangeRateAPIProvider` |

Every response includes a `data_mode` field (`live`, `estimate`, `demo`, or
`static_fallback`) so the frontend can render an explicit badge rather than
implying a guess is verified.

## 9. Database

SQLAlchemy 2.0 declarative models (`models.py`) using typed
`Mapped`/`mapped_column` columns and JSON columns for lists/dicts:

- **`Trip`** - the central record: requirements, status
  (`draft`/`needs_info`/`planning`/`ready`/`error`), `is_demo` flag,
  summary, assumptions, estimated total, provider used
- **`TripRequirement`** - one row per extraction attempt (raw request,
  extracted fields, missing fields, assumptions, confidence, provider)
- **`ItineraryDay`** - one row per day (morning/afternoon/evening,
  estimated cost, transport notes, food recommendations)
- **`Activity`** - suggested or user-added activities, optionally linked to
  an `ItineraryDay`
- **`BudgetItem`** - one row per budget category
- **`UserPreference`** - key/value preference store (`memory.py`)
- **`ResearchSession`** - destination research results with `data_mode`
- **`AgentExecution`** - one row per agent run: task, provider, tools used,
  high-level steps (no chain-of-thought), iterations, status, fallback
  events, duration
- **`AIUsage`** - one row per AI provider call, for observability

`database.py` uses `StaticPool` for `:memory:` SQLite URLs so the test
suite's in-memory database survives across multiple connections within a
single test. `DATABASE_URL` can be swapped to a `postgresql://...` URL for
production with no code changes - all models use SQLAlchemy's cross-dialect
column types.

## 10. Structured Output

Every AI-facing operation (requirement extraction, destination research,
activity/restaurant suggestions, itinerary generation, budget planning,
trip review, agent planning) is defined as a Pydantic model in
`schemas.py` and validated immediately after `extract_json()` parses the
raw model response - malformed output is caught and turned into a clean
error rather than silently accepted or crashing the request.

## 11. Prompts

All prompt text lives in `prompts.py` as small functions returning
`(system, user)` tuples (`requirement_extraction_prompt()`,
`destination_research_prompt()`, `activity_recommendation_prompt()`,
`itinerary_generation_prompt()`, `budget_planning_prompt()`,
`trip_review_prompt()`, `agent_planning_prompt()`). A shared
`JSON_MODE_INSTRUCTIONS` constant is prepended to every prompt, explicitly
instructing the model not to fabricate prices, names, or availability.

## 12. Deployment

- **Local** - `Start App.bat` (Windows) / `Start App (Mac).command`
  (macOS) create/repair a virtual environment, install dependencies,
  create `.env` from `.env.example` if missing, launch
  `uvicorn app:app --host 127.0.0.1 --port 8000`, wait for `/api/health`,
  and open a browser.
- **Docker** - `Dockerfile` builds a slim Python 3.11 image and runs
  `uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}`.
- **Render** - `render.yaml` blueprint; start command uses `$PORT`, never a
  hardcoded port; health check on `/api/health`; secrets marked
  `sync: false`.
- **Railway** - `railway.json`; Nixpacks build; same `$PORT` + health check
  pattern.
