# TripPilot AI

> **Live demo:** [trippilot-ai-0z9v.onrender.com](https://trippilot-ai-0z9v.onrender.com) · **Repository:** [OlehDatsyk/trippilot-ai](https://github.com/OlehDatsyk/trippilot-ai)
>
> Hosted on Render's free plan, so the first visit after a quiet spell can take up to a minute while the service wakes up.

TripPilot AI is an autonomous **AI travel planning agent** - not a simple travel
chatbot. It plans multi-step workflows, calls real tools, maintains structured
state throughout a run, researches destinations, compares transport and
accommodation options, calculates a realistic budget, and builds a day-by-day
itinerary, then reviews its own output for consistency before presenting a
final plan to the user.

> **Portfolio project.** Built by Oleh Datsyk as a demonstration of a
> production-shaped, multi-provider, tool-using AI agent - FastAPI backend,
> vanilla JS frontend, SQLite/PostgreSQL database, and honest handling of
> live vs. estimated vs. demo data.

---

## Table of Contents

1. [Overview](#overview)
2. [Features](#features)
3. [Screenshots](#screenshots)
4. [Architecture](#architecture)
5. [Agent Architecture](#agent-architecture)
6. [AI Provider Architecture](#ai-provider-architecture)
7. [Tool Calling](#tool-calling)
8. [Memory](#memory)
9. [Database](#database)
10. [Travel Research & Data Honesty](#travel-research--data-honesty)
11. [Security](#security)
12. [Installation](#installation)
13. [Environment Configuration](#environment-configuration)
14. [Running Locally](#running-locally)
15. [Running Tests](#running-tests)
16. [Demo Mode](#demo-mode)
17. [Pushing to GitHub](#pushing-to-github)
18. [Deploying to Render](#deploying-to-render)
19. [Deploying to Railway](#deploying-to-railway)
20. [Troubleshooting](#troubleshooting)
21. [Future Improvements](#future-improvements)

---

## Overview

You describe a trip in plain English (or fill in a structured form), and
TripPilot AI's agent works through a real planning pipeline: it extracts your
requirements, researches the destination, checks the weather, compares
transport and accommodation, finds activities and restaurants, builds a
day-by-day itinerary, calculates a budget, and reviews the whole plan for
consistency - showing you high-level progress at every step, never a hidden
chain-of-thought.

It talks to three AI providers (OpenAI, Anthropic Claude, and Google Gemini)
through a shared abstraction layer with automatic fallback, so a single
provider outage doesn't take the whole app down. If **no** provider is
configured, TripPilot AI does not fake it - it tells you plainly that AI
planning needs at least one API key, and still lets you explore a single
hand-written example trip so you can see what a finished plan looks like.

## Features

- **Real agentic workflow** - understand request -> extract requirements ->
  create plan -> select tools -> research -> analyze -> compare options ->
  calculate budget -> generate itinerary -> review -> return final plan.
- **Multi-provider AI** - OpenAI, Anthropic Claude, Google Gemini, with
  configurable primary/fallback/secondary-fallback chain and per-task model
  routing.
- **15 real tools** the agent can call: `search_destination`,
  `search_places`, `search_activities`, `search_restaurants`,
  `search_transport`, `search_accommodation`, `calculate_budget`,
  `calculate_trip_duration`, `convert_currency`, `get_weather`,
  `get_current_date`, `save_trip`, `load_trip`, `update_trip`,
  `export_itinerary`.
- **Live / estimate / demo data labeling** - every price, weather reading,
  and currency conversion is tagged with its `data_mode` so the UI never
  presents a guess as a verified fact.
- **12 travel styles** - budget, backpacker, mid-range, luxury, family,
  romantic, business, adventure, cultural, relaxed, food-focused, custom.
- **Day-by-day itinerary** with morning/afternoon/evening blocks, estimated
  daily cost, transport notes, and food recommendations - editable and
  partially regeneratable.
- **Budget planner** with category breakdown, remaining budget, per-person
  cost, and a simple visual chart.
- **Saved trips** - create, view, duplicate, delete, and export
  (Markdown / HTML / TXT / JSON).
- **Trip memory** - lightweight preferences (currency, travel style, pace,
  favourite destinations/activities, preferred provider) the user can clear
  at any time.
- **Dark mode**, remembered across sessions.
- **Demo mode** - the app is fully explorable without any external API keys;
  one hand-written example trip is always clearly labeled as an example, not
  as live AI output.
- **Comprehensive error handling** and structured, secret-free logging.

## Screenshots

*(Add screenshots of the Trip Planner, Dashboard, and Itinerary pages here
before publishing - e.g. `docs/screenshot-planner.png`.)*

## Architecture

```
Browser (vanilla HTML/CSS/JS)
        │  fetch() -> JSON
        ▼
FastAPI app (app.py)
  ├── Frontend routes -> Jinja2 templates (templates/)
  ├── REST API -> Trip CRUD, planning, research, budget, settings, export
  ├── TravelAgent (travel_agent.py) -> orchestrates the full agent run
  │     ├── planner.py -> high-level plan (AI or deterministic fallback)
  │     ├── tools.py / travel_tools.py -> the 15 tools + AI reasoning steps
  │     ├── provider_router.py -> AI fallback chain + usage logging
  │     └── prompts.py -> every prompt template, centralized
  ├── search_provider.py / weather_provider.py / currency_provider.py -> external data with demo/estimate fallback, always labeled
  │ 
  └── database.py / models.py -> SQLAlchemy models (SQLite dev, Postgres-ready)
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full breakdown.

## Agent Architecture

`TravelAgent.run()` executes a bounded pipeline:

```
UNDERSTAND REQUEST -> EXTRACT REQUIREMENTS -> CREATE PLAN -> SELECT TOOLS ->
RESEARCH -> ANALYZE RESULTS -> COMPARE OPTIONS -> CALCULATE BUDGET ->
GENERATE ITINERARY -> REVIEW PLAN -> RETURN FINAL PLAN
```

Explicit `AgentState` tracks iterations, tool calls, tools used, and
fallback events throughout the run. Safety limits (`MAX_AGENT_ITERATIONS`,
`MAX_TOOL_CALLS`, `AGENT_TIMEOUT_SECONDS`) prevent infinite loops. The UI is
only ever shown high-level progress steps (e.g. "Researching destination",
"Calculating budget") - never internal reasoning.

If a destination can't be determined (e.g. the request is too vague and no
AI provider can extract it), the agent stops cleanly, marks the trip
`needs_info`, and asks a concise clarification question instead of guessing.

## AI Provider Architecture

`AIProvider` is an abstract base class implemented by `OpenAIProvider`,
`AnthropicProvider`, and `GeminiProvider` (see `ai_provider.py`,
`openai_provider.py`, `anthropic_provider.py`, `gemini_provider.py`). Each
provider raises a typed error (`ProviderNotConfiguredError`,
`ProviderRateLimitError`, `ProviderTimeoutError`, `ProviderAPIError`) rather
than leaking raw SDK exceptions.

`provider_router.py` builds a per-task fallback chain from:

1. the user's preferred provider (Settings page), if set
2. the task-specific override (`TASK_PROVIDER_*` env vars)
3. `PRIMARY_AI_PROVIDER` -> `FALLBACK_AI_PROVIDER` -> `SECONDARY_FALLBACK_AI_PROVIDER`

It retries a retryable failure on the same provider up to `MAX_RETRIES`
times before moving to the next provider in the chain, and logs every
attempt (provider, model, operation, success, fallback used, token counts,
duration - never the prompt or the API key) to the `AIUsage` table. Adding a
new provider (Mistral, Groq, DeepSeek, OpenRouter, ...) only requires
implementing `AIProvider` and registering it in `_build_providers`.

## Tool Calling

The agent doesn't pretend to use a tool it didn't call. `tools.py` defines a
JSON-schema-style registry of all 15 tools with name/description/parameters;
`tools.dispatch()` executes the named tool against `travel_tools.py`. Every
tool call (and every failure) is recorded in the agent's progress log and,
for AI-driven tools, in the `AIUsage` table.

## Memory

`memory.py` stores a small set of lightweight preferences per install
(preferred provider, currency, travel style, pace, accommodation type,
favourite destinations/activities, preferred airlines, default budget) in the
`UserPreference` table. The user can view and clear these at any time from
Settings - nothing is inferred or stored silently.

## Database

SQLAlchemy 2.0 with typed `Mapped`/`mapped_column` models. SQLite is used by
default for local development (`sqlite:///./data/trippilot.db`); set
`DATABASE_URL` to a `postgresql://...` URL for production and no code
changes are required. Models: `Trip`, `TripRequirement`, `ItineraryDay`,
`Activity`, `BudgetItem`, `UserPreference`, `ResearchSession`,
`AgentExecution`, `AIUsage`.

## Travel Research & Data Honesty

TripPilot AI never claims a guess is a live fact. Every external-data-facing
function returns a `data_mode`:

| `data_mode`        | Meaning                                                          |
|---------------------|-------------------------------------------------------------------|
| `live`              | Returned by a configured real API (OpenWeather, ExchangeRate-API, Tavily) |
| `estimate`          | A documented heuristic (e.g. typical flight cost by travel style) |
| `ai_estimate`       | AI general-knowledge output, not verified against a live source   |
| `static_fallback`   | A small built-in table used only when no live provider is configured |
| `demo`              | The one hand-written illustrative example trip                    |

Search (Tavily), weather (OpenWeather), and currency (ExchangeRate-API)
providers all work out of the box in demo/estimate mode with **zero**
configuration - only the AI itself requires a real key, because TripPilot AI
never fabricates AI output.

## Security

- API keys are read only from environment variables (`OPENAI_API_KEY`,
  `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `SEARCH_API_KEY`, `WEATHER_API_KEY`,
  `CURRENCY_API_KEY`) - never hardcoded, never logged.
- `.env` is git-ignored; `.env.example` contains placeholders only.
- `GET /api/health` and `GET /api/providers` report configuration status
  (`configured: true/false` + model name) and **never** the key values.
- Structured logging never writes API keys, passwords, or raw prompts to
  disk.
- A global exception handler returns a generic 500 message and never leaks
  internal stack traces or provider error bodies to the client.

## Installation

See the detailed, beginner-friendly [INSTRUCTION.md](INSTRUCTION.md) for a
full 31-step walkthrough (installing Python/Git, configuring API keys,
running locally, and deploying). Quick version:

```bash
git clone https://github.com/<your-username>/trippilot-ai.git
cd trippilot-ai
python -m venv venv
source venv/bin/activate # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env # then add at least one AI provider key
uvicorn app:app --reload
```

Or just double-click **`Start App.bat`** (Windows) or
**`Start App (Mac).command`** (macOS) - see below.

## Environment Configuration

Copy `.env.example` to `.env` and fill in what you have. At minimum, add
**one** AI provider key to unlock real trip planning:

```env
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
GEMINI_API_KEY=...

PRIMARY_AI_PROVIDER=openai
FALLBACK_AI_PROVIDER=anthropic
SECONDARY_FALLBACK_AI_PROVIDER=gemini
```

Search, weather, and currency keys are all optional - TripPilot AI runs in
clearly-labeled demo/estimate mode without them. See `.env.example` for the
full list with explanations.

## Running Locally

**Windows:** double-click `Start App.bat`. It creates/repairs the virtual
environment, installs dependencies, creates `.env` from `.env.example` if
missing, starts the server, waits for `/api/health`, and opens Chrome (or
your default browser).

**macOS:** run `chmod +x "Start App (Mac).command"` once, then double-click
it (or run it from Terminal). Same behavior as the Windows launcher.

**Manual:**

```bash
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```

Then open <http://localhost:8000>.

## Running Tests

```bash
pip install -r requirements.txt
python -m pytest
```

The 35 tests use fakes for the AI providers and need no network access, so the suite runs offline with no API keys.
GitHub Actions runs it on every push to `main` and every pull request.

## Demo Mode

With no AI provider configured, TripPilot AI still runs completely: the
Dashboard and Saved Trips pages show one hand-written **`[Example]`** trip
so you can see the full UI (itinerary, budget, research) without spending an
API call. Creating a **new** trip and running the agent on it will honestly
report that AI planning needs a configured provider - it will never
silently substitute canned text for a real AI response.

## Pushing to GitHub

```bash
git init
git add .
git commit -m "Initial commit: TripPilot AI"
git branch -M main
git remote add origin https://github.com/<your-username>/trippilot-ai.git
git push -u origin main
```

`.gitignore` already excludes `.env`, `venv/`, `__pycache__/`, `data/*.db`,
and other local/secret files.

## Deploying to Render

1. Push this repository to GitHub.
2. In Render, choose **New -> Blueprint** and point it at the repo - it will
   read `render.yaml` automatically (service name `trippilot-ai`, build
   command `pip install -r requirements.txt`, start command
   `uvicorn app:app --host 0.0.0.0 --port $PORT`, health check
   `/api/health`).
3. In the Render dashboard's **Environment** tab, add your real
   `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` (and optionally
   `SEARCH_API_KEY`, `WEATHER_API_KEY`, `CURRENCY_API_KEY`) - these are
   marked `sync: false` in the blueprint so they're never committed.
4. Deploy. Render sets `$PORT` automatically; the app never hardcodes 8000
   in production.

## Deploying to Railway

1. Push this repository to GitHub.
2. In Railway, **New Project -> Deploy from GitHub repo**. Railway reads
   `railway.json` (Nixpacks build, start command
   `uvicorn app:app --host 0.0.0.0 --port $PORT`, health check
   `/api/health`).
3. Add the same environment variables as above in the Railway Variables
   tab.
4. Deploy - Railway injects `$PORT` at runtime.

## Troubleshooting

| Problem | Likely fix |
|---|---|
| `Start App.bat` says `app.py was not found` | You're running it from inside the still-zipped file - fully extract the ZIP first. |
| Python not found | Install Python 3.11+ and check "Add Python to PATH" (Windows) during install. |
| Browser opens but shows an error page | Wait a few seconds and refresh - the server may still be installing dependencies on first run. |
| "No AI provider is configured" when planning a trip | Add at least one of `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` to `.env` and restart. |
| Weather/currency/search always show as estimate/demo | Expected without `WEATHER_API_KEY` / `CURRENCY_API_KEY` / `SEARCH_API_KEY` configured - add them to unlock live data. |
| Port 8000 already in use | Change `PORT` in `.env`, or stop whatever else is using port 8000. |
| Render/Railway deploy fails health check | Confirm the start command uses `$PORT`, not a hardcoded port, and that at least the app boots without any AI keys (it should - AI failures are handled gracefully). |

## Future Improvements

- Additional AI providers (Mistral, Groq, DeepSeek, OpenRouter) via the
  existing `AIProvider` abstraction.
- Real flight/hotel price APIs (Amadeus, Skyscanner, Booking.com) behind the
  same `data_mode`-labeled provider pattern already used for search/weather/
  currency.
- Collaborative trip planning (multiple users on one trip).
- Multi-city / multi-leg itineraries.
- Native PDF export with richer formatting.
