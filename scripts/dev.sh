#!/usr/bin/env bash
#
# Start the backend (FastAPI) and frontend (Vite) together for local dev.
# Requires: Python 3.10+, Node 18+, and a running Ollama server.
#
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cleanup() { kill 0 2>/dev/null || true; }
trap cleanup EXIT INT TERM

# --- Backend ---
cd "$ROOT/backend"
if [ ! -d ".venv" ]; then
  echo "Creating Python virtualenv…"
  python3 -m venv .venv
  ./.venv/bin/pip install --upgrade pip
  ./.venv/bin/pip install -r requirements.txt
fi
[ -f .env ] || cp .env.example .env
echo "Starting backend on http://localhost:8000 …"
./.venv/bin/uvicorn app.main:app --reload --port 8000 &

# --- Frontend ---
cd "$ROOT/frontend"
if [ ! -d "node_modules" ]; then
  echo "Installing frontend dependencies…"
  npm install
fi
echo "Starting frontend on http://localhost:5173 …"
npm run dev

wait
