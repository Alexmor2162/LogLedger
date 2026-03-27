#!/usr/bin/env bash
# Start API (port 8000) + React/Vite (port 5173) in one terminal.
# First time in frontend/react: run `npm install` once.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

cleanup() {
  if [[ -n "${API_PID:-}" ]]; then
    kill "$API_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo "Starting FastAPI on http://127.0.0.1:8000 ..."
python3 launch_app.py --api --reload &
API_PID=$!

# Brief pause so the API binds before the UI loads in the browser
sleep 1

echo "Starting Vite on http://localhost:5173 ..."
cd "$ROOT/frontend/react"
npm run dev
