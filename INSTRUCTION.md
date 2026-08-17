# TripPilot AI - Complete Setup Guide (Beginner Friendly)

This guide assumes no prior experience. Follow it top to bottom the first time.

## 1. Installing Python

TripPilot AI requires **Python 3.11 or newer**.

- **Windows**: Go to https://www.python.org/downloads/ and download the latest Python 3 installer. Run it, and on the very first screen **check the box "Add python.exe to PATH"** before clicking Install. This step is easy to miss and causes most setup problems.
- **macOS**: macOS often ships an old Python 2. Install Python 3 via https://www.python.org/downloads/ (download the macOS installer) or, if you use Homebrew, run `brew install python3` in Terminal.

To verify, open a terminal (Command Prompt/PowerShell on Windows, Terminal on Mac) and run:
```
python --version
```
or on Mac:
```
python3 --version
```
You should see something like `Python 3.11.5`.

## 2. Installing Git

- **Windows**: Download and install from https://git-scm.com/download/win. Accept the default options.
- **macOS**: Run `git --version` in Terminal - macOS will offer to install the Xcode Command Line Tools, which includes Git. Accept the prompt, or install via Homebrew with `brew install git`.

## 3. Installing Visual Studio Code

Download and install from https://code.visualstudio.com/. During Windows setup, it's convenient to check "Add to PATH" and "Open with Code" in the installer options.

## 4. Opening the Project

1. Extract/clone the `trippilot-ai` project folder somewhere convenient (e.g. `Documents/trippilot-ai`).
2. Open VS Code.
3. Go to **File -> Open Folder...** and select the `trippilot-ai` folder.
4. Open a terminal inside VS Code: **Terminal -> New Terminal**. All commands below are run in this terminal, from the project's root folder.

## 5. Creating a Virtual Environment

A virtual environment keeps this project's Python packages separate from everything else on your computer.

```
python -m venv venv
```
On macOS, use `python3` instead of `python` if needed.

This creates a `venv/` folder (already excluded from Git via `.gitignore`).

## 6. Activating the Virtual Environment

**Windows (Command Prompt or PowerShell):**
```
venv\Scripts\activate
```
**macOS/Linux:**
```
source venv/bin/activate
```
You'll know it worked when your terminal prompt shows `(venv)` at the start of the line. You must re-activate this every time you open a new terminal window (the `Start App` scripts do this automatically).

## 7. Installing Requirements

With the virtual environment active:
```
pip install -r requirements.txt
```
This installs FastAPI, SQLAlchemy, the OpenAI/Anthropic/Gemini SDKs, and everything else the project needs. The first run can take 1-3 minutes.

## 8. Creating `.env`

Copy the example environment file:
```
# Windows
copy .env.example .env

# macOS/Linux
cp .env.example .env
```
Open the new `.env` file in VS Code. This is where all configuration and API keys live. **This file is never committed to Git.**

## 9. Adding Your OpenAI API Key (optional, but recommended)

1. Go to https://platform.openai.com/api-keys and sign in (or create an account).
2. Click **Create new secret key**, copy it (it starts with `sk-`).
3. In `.env`, set:
   ```
   OPENAI_API_KEY=sk-your-real-key-here
   ```

## 10. Adding Your Anthropic API Key (optional)

1. Go to https://console.anthropic.com/settings/keys and sign in.
2. Create a new API key (starts with `sk-ant-`).
3. In `.env`, set:
   ```
   ANTHROPIC_API_KEY=sk-ant-your-real-key-here
   ```

## 11. Adding Your Gemini API Key (optional)

1. Go to https://aistudio.google.com/app/apikey and sign in with a Google account.
2. Click **Create API key**.
3. In `.env`, set:
   ```
   GEMINI_API_KEY=your-real-key-here
   ```

You do **not** need all three - TripPilot AI works with just one configured provider. More providers means more fallback resilience. You need **at least one** to plan a real trip; with zero configured, the app still runs and shows the built-in example trip, but real trip planning will clearly tell you AI isn't configured rather than faking a result.

## 12. Configuring Provider Routing

In `.env`, these control which provider is tried first, second, and third overall:
```
PRIMARY_AI_PROVIDER=openai
FALLBACK_AI_PROVIDER=anthropic
SECONDARY_FALLBACK_AI_PROVIDER=gemini
```
And these optionally pin specific planning tasks to specific providers (leave blank to use the primary chain above):
```
TASK_PROVIDER_REQUIREMENTS=openai
TASK_PROVIDER_PLANNING=anthropic
TASK_PROVIDER_DESTINATION_ANALYSIS=openai
TASK_PROVIDER_ITINERARY=gemini
TASK_PROVIDER_REVIEW=anthropic
```
You can also set a personal preferred provider later from the **Settings** page in the app itself - it overrides everything above.

## 13. Optional: Adding a Search API Key (Tavily)

Not required - without it, destination/place searches use clearly-labeled demo results. To enable live search:
1. Go to https://tavily.com, create a free account, and copy your API key.
2. In `.env`, set:
   ```
   SEARCH_API_KEY=tvly-your-real-key-here
   SEARCH_PROVIDER=tavily
   ```

## 14. Optional: Adding a Weather API Key (OpenWeather)

Not required - without it, weather checks show a clearly-labeled seasonal estimate instead of a live forecast. To enable live weather:
1. Go to https://openweathermap.org/api, create a free account, and copy your API key.
2. In `.env`, set:
   ```
   WEATHER_API_KEY=your-real-key-here
   ```

## 15. Optional: Adding a Currency API Key (ExchangeRate-API)

Not required - without it, currency conversion uses a small built-in static rate table, clearly labeled `static_fallback`. To enable live rates:
1. Go to https://www.exchangerate-api.com, create a free account, and copy your API key.
2. In `.env`, set:
   ```
   CURRENCY_API_KEY=your-real-key-here
   ```

## 16. Starting the Application

With the virtual environment active and `.env` configured:
```
uvicorn app:app --host 127.0.0.1 --port 8000 --reload
```
Or just double-click **`Start App.bat`** (Windows) or run **`Start App (Mac).command`** (macOS) - see sections 26/27 for details; these scripts do steps 5-16 automatically every time.

## 17. Opening the Browser

Go to **http://127.0.0.1:8000** in your browser. You should see the TripPilot AI landing page. Click **Launch Planner** or **View Dashboard**.

## 18. Exploring the Example Trip

The Dashboard and Saved Trips pages always show one **`[Example] 5 Days in Rome`** trip on first run - this is hand-written, not AI-generated, and lets you see the full Itinerary/Budget/Research UI with zero setup. It's clearly marked with an "example" badge everywhere it appears.

## 19. Planning Your First Real Trip

1. Go to **Trip Planner**.
2. Either type a free-text description (e.g. "5 days in Lisbon for 2 adults, mid-range budget of £1500, love food and history") into the text box, **or** fill in the structured fields (origin, destination, dates, travellers, budget, style, interests).
3. Click **Plan My Trip**.
4. Watch the high-level progress steps appear (Understanding your trip -> Extracting requirements -> Researching destination -> ... -> Trip ready). You'll never see raw model "thinking" - just clear step labels.
5. If TripPilot AI can't determine a destination or dates, it will ask a short clarification question instead of guessing - answer it and click **Plan My Trip** again.

If you see "No AI provider is configured," double-check steps 9-11 and make sure you restarted the server after editing `.env`.

## 20. Reviewing Your Itinerary and Budget

1. From the finished trip's page, open **Itinerary** to see day-by-day morning/afternoon/evening plans, estimated daily cost, and food recommendations.
2. Open **Budget** to see the category breakdown, remaining budget, per-person cost, and a simple bar chart.
3. Use **↻ Regenerate Itinerary** or **↻ Recalculate Budget** to update just that section without re-running the whole agent.

## 21. Testing Provider Fallback

To see the fallback system in action without waiting for a real outage, temporarily set an intentionally invalid key for your primary provider (e.g. `OPENAI_API_KEY=sk-invalid`) while leaving a second provider correctly configured, restart the server, and plan a trip. Check the **AI Providers** page - you'll see a failed `AIUsage` entry for the broken provider immediately followed by a successful one for the fallback provider, and the plan result will include `"fallback_used": true`.

## 22. Exporting a Trip

From a trip's detail page, click **Export** and choose Markdown, HTML, TXT, or JSON. The exported file is saved under `data/exports/` and shown in a confirmation toast with its path.

## 23. Managing Preferences

Go to **Settings** to set a preferred AI provider, currency, travel style, pace, accommodation type, favourite destinations/activities, preferred airlines, and default budget. Click **Clear All Preferences** at any time to reset - nothing is stored beyond what you see on this page.

## 24. Running the Test Suite

```
pytest
```
This runs the full test suite (health endpoint, trip CRUD, provider routing and fallback, structured output parsing, deterministic tool behavior, and agent execution) against an isolated in-memory database - it never touches `data/trippilot.db`.

## 25. GitHub Setup

```
git init
git add .
git commit -m "Initial commit: TripPilot AI"
git branch -M main
git remote add origin https://github.com/<your-username>/trippilot-ai.git
git push -u origin main
```
Double-check `git status` before your first commit - `.env` and `venv/` should **not** appear in the list of files to be committed (they're excluded by `.gitignore`).

## 26. Windows Launcher (`Start App.bat`)

Double-click `Start App.bat` from inside the fully-extracted project folder. It will:
1. Verify `app.py` exists (catches the common mistake of running from inside a still-zipped folder).
2. Verify Python is installed and on PATH.
3. Create a fresh virtual environment if one doesn't exist, or if an existing one looks broken/copied from another computer.
4. Activate the environment and install `requirements.txt`.
5. Create `.env` from `.env.example` if missing, and remind you to add an API key.
6. Launch the server in its own window, wait for `/api/health` to respond, and open Chrome (or your default browser) to `http://localhost:8000`.

## 27. macOS Launcher (`Start App (Mac).command`)

The first time only, make it executable:
```
chmod +x "Start App (Mac).command"
```
Then double-click it in Finder (or run `./Start\ App\ \(Mac\).command` in Terminal). It performs the same steps as the Windows launcher, in bash, and keeps the Terminal window open so you can see server logs and stop it with `CTRL+C`.

If macOS shows a security warning the first time, right-click the file, choose **Open**, and confirm.

## 28. Render Deployment

1. Push your repo to GitHub (see step 25).
2. Sign in to https://render.com and choose **New -> Blueprint**, pointing at your GitHub repo. Render will detect `render.yaml` automatically.
   - Alternatively, choose **New -> Web Service**, connect the repo, and set Build Command to `pip install -r requirements.txt` and Start Command to `uvicorn app:app --host 0.0.0.0 --port $PORT`.
3. In the service's **Environment** tab, add your real `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` (and optionally `SEARCH_API_KEY`, `WEATHER_API_KEY`, `CURRENCY_API_KEY`) - `render.yaml` already defines the non-secret configuration (`PRIMARY_AI_PROVIDER`, `MAX_AGENT_ITERATIONS`, etc.), so you only need to add the actual secret values.
4. Click **Deploy**. Render's health check is configured to hit `/api/health`, and the start command always uses `$PORT` - never a hardcoded port.

## 29. Railway Deployment

1. Push your repo to GitHub.
2. Sign in to https://railway.app, choose **New Project -> Deploy from GitHub repo**, and select `trippilot-ai`. Railway auto-detects `railway.json` (Nixpacks build, correct start command, health check on `/api/health`).
3. In your Railway project's **Variables** tab, add the same keys as Render:
   ```
   OPENAI_API_KEY=...
   ANTHROPIC_API_KEY=...
   GEMINI_API_KEY=...
   PRIMARY_AI_PROVIDER=openai
   FALLBACK_AI_PROVIDER=anthropic
   SECONDARY_FALLBACK_AI_PROVIDER=gemini
   ```
   Railway sets `$PORT` automatically - you do not need to set it yourself.

## 30. Docker (optional, for either platform or local use)

```
docker build -t trippilot-ai .
docker run -p 8000:8000 --env-file .env trippilot-ai
```
The container reads `$PORT` (defaulting to 8000 for local `docker run`) and never hardcodes it, so the same image works locally and on Render/Railway.

## 31. Troubleshooting

**"python is not recognized as an internal or external command" (Windows)**
Python wasn't added to PATH during installation. Reinstall Python and check "Add python.exe to PATH", or search "Environment Variables" in the Start menu and add the Python install folder to PATH manually.

**"Permission denied" running `Start App (Mac).command`**
Run `chmod +x "Start App (Mac).command"` once in Terminal, then double-click it again. macOS may also show a Gatekeeper warning the first time - right-click the file, choose **Open**, and confirm.

**Port 8000 already in use**
Another process is using port 8000. Either stop that process, or start uvicorn on a different port: `uvicorn app:app --host 127.0.0.1 --port 8001` (and update `PORT` in `.env` to match).

**"No AI provider is configured" when planning a trip**
Check that `.env` (not `.env.example`) has a real key set for at least one provider, and that you restarted the server after editing it (environment variables are only read on startup). The built-in example trip will still work - this message only appears when creating a *new* real trip.

**Weather/currency/search always show as estimate/demo**
This is expected without `WEATHER_API_KEY` / `CURRENCY_API_KEY` / `SEARCH_API_KEY` configured - see steps 13-15 to enable live data. The app is fully functional without them; only the data-mode badge changes.

**Database errors after pulling new code**
Delete `data/trippilot.db` and restart the app - it will recreate all tables and reseed the example trip (this deletes any locally-saved trips).

**Dependency installation fails**
Make sure your virtual environment is activated (you should see `(venv)` in your prompt) and that you have a working internet connection. Try `pip install --upgrade pip` first, then `pip install -r requirements.txt` again.

**Tests fail with "no such table"**
Make sure you're running `pytest` from the project root (not from inside `tests/`), so `tests/conftest.py` is picked up correctly.

**Render/Railway deploy succeeds but health check fails**
Confirm the start command in your dashboard matches `uvicorn app:app --host 0.0.0.0 --port $PORT` exactly, and that no environment variable is accidentally overriding `PORT` with a fixed value.
