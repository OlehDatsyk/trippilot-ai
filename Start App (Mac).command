#!/bin/bash
# =========================================================
# TripPilot AI - macOS Startup Script
# Creates a virtual environment (if needed), installs
# dependencies, checks configuration, and launches the app.
# (Was made by Oleh Datsyk)
# =========================================================

cd "$(dirname "$0")"

# If something fails before the server starts, keep the window open long
# enough to read the error instead of Terminal closing it immediately.
on_exit() {
    status=$?
    if [ $status -ne 0 ]; then
        echo ""
        echo "[ERROR] TripPilot AI stopped with an error (see messages above)."
        read -p "Press Enter to close this window..."
    fi
}
trap on_exit EXIT

echo ""
echo "========================================================"
echo "  TripPilot AI - Starting Up (Was made by Oleh Datsyk)"
echo "========================================================"
echo ""

# --- Sanity check: make sure the ZIP was actually extracted ---
if [ ! -f "app.py" ]; then
    echo "[ERROR] app.py was not found in this folder."
    echo "Make sure you fully extracted the ZIP file first, then run this"
    echo "script from inside the extracted folder (not from inside the .zip)."
    exit 1
fi

# --- Check Python is installed ---
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] python3 was not found."
    echo "Install Python 3.11+ from https://www.python.org/downloads/ or via Homebrew: brew install python"
    exit 1
fi

set -e

# --- Create virtual environment if missing or broken ---
# (A venv copied from another Mac/folder has hardcoded absolute paths baked
#  into venv/bin/activate and pyvenv.cfg, so it silently stops working once
#  the project is moved or shared. We detect that and rebuild it.)
NEED_VENV=0
if [ ! -x "venv/bin/python" ]; then
    NEED_VENV=1
elif ! venv/bin/python -c "1" &> /dev/null; then
    NEED_VENV=1
fi

if [ "$NEED_VENV" = "1" ]; then
    echo "[1/5] Creating a fresh virtual environment for this computer..."
    rm -rf venv
    python3 -m venv venv
else
    echo "[1/5] Virtual environment already exists, skipping creation."
fi

# --- Activate virtual environment ---
echo "[2/5] Activating virtual environment..."
source venv/bin/activate

# --- Install dependencies ---
echo "[3/5] Installing dependencies from requirements.txt..."
pip install --upgrade pip > /dev/null
pip install -r requirements.txt

# --- Check .env file exists ---
echo "[4/5] Checking environment configuration..."
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        echo "[WARNING] No .env file found. Creating one from .env.example..."
        cp .env.example .env
        echo ""
        echo "  >>> IMPORTANT: Open the new .env file and add at least ONE"
        echo "      AI provider key (OPENAI_API_KEY, ANTHROPIC_API_KEY, or"
        echo "      GEMINI_API_KEY) before planning a real trip. Search,"
        echo "      weather, and currency keys are optional - the app runs"
        echo "      in clearly-labeled demo/estimate mode without them. <<<"
        echo ""
    else
        echo "[WARNING] No .env file found. Create one and add at least one"
        echo "AI provider API key (OpenAI, Anthropic, or Gemini)."
    fi
fi

# --- Launch application in the background so we can wait on it ---
echo "[5/5] Launching TripPilot AI..."
echo ""
uvicorn app:app --host 127.0.0.1 --port 8000 --reload &
SERVER_PID=$!

URL="http://localhost:8000"
HEALTH_URL="http://localhost:8000/api/health"

echo "Waiting for the server to start..."
UP=0
for i in $(seq 1 30); do
    if curl -s -o /dev/null -m 1 "$HEALTH_URL"; then
        UP=1
        break
    fi
    sleep 1
done

echo ""
echo "============================================"
if [ "$UP" = "1" ]; then
    echo "  The app is running at: $URL"
else
    echo "  Still starting... once ready, open: $URL"
fi
echo "============================================"
echo ""

# Try to open in Chrome first; fall back to the system default browser.
if [ -d "/Applications/Google Chrome.app" ]; then
    open -a "Google Chrome" "$URL"
else
    echo "Google Chrome was not found, opening your default browser instead."
    open "$URL"
fi

echo "The server is running in this window and showing its logs. Keep this"
echo "window open while you use the app, and press CTRL+C here when you're"
echo "done."
echo ""

# Bring the background server back to the foreground so CTRL+C stops it
# and this Terminal window doesn't close and kill it accidentally.
wait $SERVER_PID
