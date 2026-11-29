#!/usr/bin/env bash
# Starts backend (port 8000) and frontend (port 5173). Run the install steps in README once first.
cd "$(dirname "$0")"
(cd backend && { [ -d .venv ] && source .venv/bin/activate; }; uvicorn app.main:app --port 8000) &
(cd frontend && npm run dev) &
echo "Open http://localhost:5173  (Ctrl+C to stop)"
wait
