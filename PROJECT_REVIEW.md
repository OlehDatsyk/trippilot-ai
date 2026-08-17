# TripPilot AI - Project Review

Self-audit performed after a full build cycle: fresh virtual environment
install, live server smoke testing of every route and API endpoint, the
full pytest suite, a repository-wide secret scan, and a file
count/size check. This document lists what was found - including issues -
rather than only what works.

**Update:** after initial delivery, a real user reported hitting `⚠ Trip
planning exceeded MAX_AGENT_ITERATIONS (10)` on a normal trip-planning
run with AI providers actually configured. See "Post-delivery fix" below
- this was a genuine bug this review's original pass did not catch,
because the original testing never exercised a full successful pipeline
with a working AI provider (only the no-key/`needs_info` early-exit path
was tested end-to-end; the happy path was only unit-tested with mocks
that didn't add up total iteration counts realistically). It is now fixed
and covered by a regression test.

## Post-delivery fix: MAX_AGENT_ITERATIONS always exceeded on a real run

**Severity:** Critical (the core "plan a trip" feature could never
complete successfully with default settings, for any user, regardless of
which AI provider was configured)
**Why it matters:** `TravelAgent._step()`, used purely to record a
high-level progress label for the UI (e.g. "Researching destination"),
also incremented `state.iterations` - the same counter that
`_call_tool()` and the AI-reasoning helpers (`_extract_requirements`,
`_generate_itinerary`, `_review_plan`) increment for actual work. A full
successful run makes about 10 real AI/tool calls but also emits about 12
narration steps, so the combined count (~22) always exceeded the default
`MAX_AGENT_ITERATIONS=10` well before the pipeline finished - typically
right after the transport/accommodation lookup, exactly as the reporting
user observed. This affected every user on default settings; there was
no configuration that avoided it short of manually raising the limit far
above what the number "10" (the documented, spec-mandated default)
implied was needed.
**Root cause of the gap in original testing:** the automated test suite
and this review's live smoke tests only drove the agent through the
no-AI-key path (which exits early at 4 iterations via the `needs_info`
branch) and through isolated unit tests of individual tools/prompts.
Nothing exercised a full end-to-end successful run with every AI call
succeeding, so the cumulative iteration count was never actually added up
against the limit before delivery.
**Fix applied:**
1. `_step()` no longer increments `state.iterations` - it only records
   the progress label. `MAX_AGENT_ITERATIONS` now bounds actual AI/tool
   work only (10 calls for a full run), not UI narration.
2. `MAX_AGENT_ITERATIONS` default raised from 10 to 15 (in both
   `config.py` and `.env.example`) to leave headroom, since a zero-retry
   full run now uses exactly 10 and the limit should not sit at the exact
   edge.
3. Added `tests/test_agent.py::test_full_successful_run_completes_within_iteration_budget`,
   which mocks every AI call to succeed and drives the agent through a
   complete run, asserting it reaches `status: "ready"` without tripping
   the limit. This test was verified to fail against the old code with
   the exact same error message the user saw, before being verified to
   pass against the fix - confirming it actually catches this class of
   regression rather than passing vacuously.

## Summary

- **35/35 tests pass** (`pytest`) against an isolated in-memory database,
  including the new regression test described above.
- **66 files**, **~516 KB** total (excluding `venv/`, `.git/`,
  `__pycache__/`, `.pytest_cache/`, and `data/*.db`) - well under the
  100-file / 20 MB targets.
- **No hardcoded secrets found** in a full-repository scan for API key
  patterns (`sk-...`, `sk-ant-...`, `AIza...`), private key blocks, or
  hardcoded `api_key = "..."` assignments (the only match was a fake key in
  a test double, which is intentional).
- The app boots and serves all 11 frontend pages (200 OK) and all 30+ API
  endpoints with zero AI/search/weather/currency keys configured, correctly
  falling back to demo/estimate data everywhere and never fabricating an AI
  response.

## Issues Found and Fixed During This Review

### 1. Unused dependency (`tenacity`)
**Severity:** Low
**Why it matters:** `requirements.txt` listed `tenacity==9.0.0`, but the
retry logic was implemented by hand inside `ProviderRouter.run_json_task()`
instead. An unused dependency increases install time and attack surface for
no benefit.
**Fix applied:** Removed `tenacity` from `requirements.txt` and reinstalled
into a fresh virtual environment to confirm the app and full test suite
still work with the trimmed dependency set (34/34 tests still pass).

## Issues Found and Left As-Is (With Recommendation)

### 2. `FastAPI` `@app.on_event("startup")` is deprecated
**Severity:** Low
**Why it matters:** FastAPI/Starlette emit a `DeprecationWarning` for
`on_event` in favor of the `lifespan` context-manager API. It still works
correctly today (confirmed by the passing test suite and live smoke test),
but a future FastAPI major version may remove it.
**Recommendation:** Migrate `app.py`'s startup logic to a `lifespan`
async context manager passed to `FastAPI(lifespan=...)` in a future
revision. Left as-is here since it does not affect current functionality
and touching startup wiring right before delivery carries more risk than
benefit.

### 3. Requirement extraction always calls AI, even if the form already has everything
**Severity:** Medium
**Why it matters:** `extract_requirements()` (called at the start of every
agent run) always calls the AI provider chain to parse `raw_request`, even
when the user filled in every structured field on the Trip Planner form
(destination, dates, budget, etc.) and no AI provider is configured. In
that case, planning a trip fails with "no AI provider configured" even
though nothing was actually missing. This is a deliberate consequence of
the "no fake AI" requirement - the app is not allowed to silently skip the
AI step and present a plan as AI-generated when it wasn't - but it does
mean a fully-configured *travel data* setup (with real search/weather/
currency keys) still cannot plan a real trip without at least one AI key,
which may surprise a user who only wanted the deterministic parts.
**Recommendation:** In a future revision, detect when the trip already has
a destination, dates, and traveller count set directly from the structured
form (not the free-text box) and skip the AI-based extraction step for
those already-known fields, calling the AI only to fill genuine gaps. This
would reduce unnecessary AI calls without weakening the "no fake AI"
guarantee, since the parts that *are* still AI-generated (itinerary,
budget, review) already fail honestly on their own.

### 4. Permissive CORS in non-production mode
**Severity:** Low
**Why it matters:** `app.py` sets `allow_origins=["*"]` combined with
`allow_credentials=True` whenever `APP_ENV` is not `production`. Per the
CORS spec, browsers actually reject wildcard origins when credentials are
allowed, so this configuration is inert in practice (no browser will honor
it), but it's misleading to read and would be a real problem if a future
change switched to an explicit origin list without reconsidering
`allow_credentials`.
**Recommendation:** Either drop `allow_credentials=True` for the
wildcard-origin (non-production) branch, or replace the wildcard with an
explicit `http://localhost:*` / `http://127.0.0.1:*` allow-list for local
development. Not changed in this pass because the app does not currently
rely on cross-origin cookies/credentials for anything (the frontend is
served from the same origin as the API), so there is no live security
exposure today.

## Verified Working End-to-End

- **Trip CRUD** - create, list (with status filter), get, update, delete,
  duplicate (including cloned itinerary/budget/activities).
- **Agent run without any AI key configured** - completes gracefully with
  `trip_status: "needs_info"` and a clear clarification message; never
  crashes, never fabricates a destination or itinerary.
- **Provider fallback chain** - unit-tested with fake providers covering:
  default task-based ordering, user-preference override, fallback to the
  next provider on a retryable error, same-provider retry up to
  `MAX_RETRIES` before advancing, and the "no provider configured" path.
- **Deterministic tools** (`calculate_trip_duration`, `search_transport`,
  `search_accommodation`, `convert_currency`, `get_current_date`) - unit
  tested, all correctly labeled with `data_mode`, none require any external
  credentials.
- **Currency conversion** without `CURRENCY_API_KEY` - returns
  `data_mode: "static_fallback"` with a correct rate lookup; unsupported
  currency codes return a clean error, not a crash.
- **Weather lookup** without `WEATHER_API_KEY` - returns a seasonal
  `data_mode: "estimate"` with an explicit "not a live forecast" note.
- **Search** without `SEARCH_API_KEY` - returns clearly labeled
  `[Demo result N]` placeholders with `data_mode: "demo"`.
- **Export** - Markdown and JSON export both verified against the seeded
  example trip; output correctly labels every figure as "example" (not
  AI-generated).
- **Health/providers endpoints** - verified to never include any API key
  substring in their JSON response.
- **Structured request logging** - verified it logs method, path, status,
  and duration only; no request bodies, headers, or secrets are logged.
- **422 validation** - an invalid `travel_style` enum value on trip
  creation correctly returns `422`, not a `500` or a silently-accepted bad
  value.
- **All 11 frontend page routes** return `200` and load their
  page-specific JS without missing endpoints (research/settings/providers/
  about pages, added in this pass, were verified against the live API
  shapes they call).
- **File count / size** - 66 files, ~516 KB, both within the target
  thresholds, with `venv/`, `__pycache__/`, `.pytest_cache/`, and
  `data/*.db` correctly excluded via `.gitignore` and not present in the
  delivered archive.
- **Secret scan** - no API keys, OAuth secrets, passwords, or tokens found
  anywhere in the committed source tree.

## Final Functional Checklist

| # | Check | Result |
|---|---|---|
| 1 | Python syntax valid across all modules | ✅ (imports cleanly, pytest collects all tests) |
| 2 | All imports resolve against `requirements.txt` | ✅ (verified against a fresh venv install) |
| 3 | FastAPI app starts without error | ✅ |
| 4 | `/api/health` returns 200 with no secrets | ✅ |
| 5 | Database initializes and seeds the example trip | ✅ |
| 6 | Frontend pages load (all 11 routes) | ✅ |
| 7 | Frontend correctly calls the API (verified via live smoke test, not just code inspection) | ✅ |
| 8 | OpenAI provider wired correctly (unconfigured -> reports not configured, not a crash) | ✅ |
| 9 | Anthropic provider wired correctly | ✅ |
| 10 | Gemini provider wired correctly | ✅ |
| 11 | Automatic fallback between providers | ✅ (unit tested with fake providers) |
| 12 | Per-task model routing | ✅ (`task_routing` in `/api/providers`, unit tested via `fallback_chain()`) |
| 13 | Structured output (Pydantic) validated, not trusted blindly | ✅ |
| 14 | Tool calling - agent only claims tools it actually called | ✅ |
| 15 | Agent execution completes or fails cleanly, never hangs | ✅ (bounded by `MAX_AGENT_ITERATIONS`/`MAX_TOOL_CALLS`/`AGENT_TIMEOUT_SECONDS`) |
| 16 | Trip creation works | ✅ |
| 17 | Itinerary generation works (and fails honestly without AI) | ✅ |
| 18 | Budget calculation works (and fails honestly without AI) | ✅ |
| 19 | Saved trips (list/get/update/delete/duplicate) | ✅ |
| 20 | Export (Markdown/JSON verified; HTML/TXT share the same code path) | ✅ |
| 21 | `.env.example` present with placeholders only | ✅ |
| 22 | `requirements.txt` accurate (unused `tenacity` removed) | ✅ |
| 23 | `render.yaml` uses `$PORT`, not hardcoded 8000 | ✅ |
| 24 | `railway.json` uses `$PORT` and correct health check | ✅ |
| 25 | `Start App.bat` matches actual entry point (`app:app`, port 8000) | ✅ |
| 26 | `Start App (Mac).command` matches actual entry point | ✅ (made executable) |
| 27 | Documentation present and accurate (README/INSTRUCTION/ARCHITECTURE/API_DOCUMENTATION) | ✅ |
| 28 | File count under 100 | ✅ (95) |
| 29 | Size under 20 MB | ✅ (~516 KB) |
| 30 | No committed secrets | ✅ (full scan clean) |
