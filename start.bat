@echo off
REM Starts backend (port 8000) and frontend (port 5173). Run the install steps in README once first.
cd /d %~dp0
start "BreatheSmart API" cmd /k "cd backend && (if exist .venv\Scripts\activate call .venv\Scripts\activate) && python -m uvicorn app.main:app --port 8000"
start "BreatheSmart Web" cmd /k "cd frontend && npm run dev"
timeout /t 6 >nul
start http://localhost:5173
