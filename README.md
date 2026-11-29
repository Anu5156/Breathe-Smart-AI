# BreatheSmart AI

> A clean-air assistant for families facing winter smog.
> It shows live air quality where you are, forecasts the next 72 hours with a machine-learning model, and turns the numbers into plain advice for each family member, your home, your commute and your neighbourhood.

**Live demo:** https://smartbreathe-ai.netlify.app (frontend on Netlify, backend on Render's free plan, so the first request after a quiet period can take up to a minute while the server wakes up).

---

## 1. Chosen Vertical

**Climate tech and environmental health: protecting people from winter smog.**

Every winter, temperature inversions, low wind, crop-residue burning, traffic and construction dust push AQI in many Indian cities into the "Poor" to "Severe" range. Most people only see a single AQI number and do not know what it means for a child with asthma, an elderly parent, an open window or the drive to school.

BreatheSmart AI turns live air data into specific actions for a person, a family and a community.

---

## 2. Problem Statement Alignment

### Each part of the brief, and where it is met

| The brief asks for | Where it is in the app | How the impact is shown |
|---|---|---|
| A GenAI-powered assistant | AI Assistant page: 7 specialist agents with tools, answers cite the knowledge base | Every answer uses only numbers returned by tools; an "Impact:" line for choices that change exposure or CO2 |
| For families | Family Care: each member's risk from age, conditions and hours outdoors, daily protection plan | Risk score with its reason; 14-day exposure per member |
| And communities | Community: reports with photo check, DBSCAN hotspots, campaigns, leaderboard, RWA review, city feed | Points and CO2 saved per action; hotspot map |
| Low-emission daily routines | Daily Planner: next-day routine with exercise in the cleanest window, commute mode and time, home actions | kg CO2 saved for the commute choice; AQI of each time window |
| Indoor air quality hacks | Indoor Air: 6 low-cost hacks (sealing gaps, DIY box-fan filter, exhaust while cooking, wet mopping, no incense, sized purifier), window plan, purifier sizing | Indoor PM2.5 before → after for each hack, from the indoor air model, for your room size, outdoor air and cooking fuel |
| Sustainable alternatives | Green Impact what-if (fewer car km, carpool, induction, less waste, energy), clean route finder, habits | Yearly kg CO2 and ₹ saved; per-route exposure, time and CO2 |
| Tailored to location | Browser location (IP fallback); air, weather, forecast, news and hospitals all for that place | — |
| Tailored to lifestyle | Settings profile: vehicle, car km per week, cooking fuel, home type, electricity per month, diet, waste per week; family members | Footprint, what-if, planner and hacks all use the profile |
| Clearly explaining the direct impact | Numbers from code, words from the AI; formulas shown on the pages (risk, exposure, CADR, indoor model) | Before/after values with units on every recommendation |

### Problem → solution

| Problem in smog season | What BreatheSmart AI does | Where in the code |
|---|---|---|
| An AQI number is hard to understand | Calculates the Indian CPCB AQI from PM2.5, PM10, NO2, SO2, CO and O3 (24 h / 8 h averaging, as CPCB specifies) and shows it as colour + text label + an approximate cigarette equivalent (22 µg/m³ of PM2.5 for a day ≈ 1 cigarette, Berkeley Earth estimate) | `services/airdata.py` |
| People can't plan around bad hours | 72-hour PM2.5/PM10 forecast with a range, cleanest time windows, and spike detection | `services/forecaster.py` |
| Same advice for everyone | Risk score per family member from age, health conditions and hours outdoors, plus a daily plan | `services/risk.py`, `services/genai.py` |
| Smog gets indoors | Indoor model, low-cost hacks with their computed effect, window open/close plan from the forecast, purifier (CADR) sizing | `services/indoor.py` |
| Commutes add exposure | Compares real road routes (OSRM) by pollution along the route, time and CO2 | `services/routes.py` |
| Local burning goes unreported | Citizen reports with optional photo checked by a vision model, DBSCAN hotspot clusters, CSV/JSON export | `routers/community.py`, `services/vision.py` |
| Emergencies | 112 / 108 call buttons, danger signs, nearest hospitals from OpenStreetMap | `services/emergency.py` |

---

## 3. Approach and Core Logic

### Principle: numbers from code, words from the AI

Language models can invent numbers. In BreatheSmart AI every number (AQI, forecast, risk score, exposure, CADR, CO2) is computed by Python code or a scikit-learn model. The AI only receives those computed values and explains them, plans around them and answers questions.

1. **Calculation layer:** plain Python formulas and scikit-learn models.
2. **AI layer:** Groq (`openai/gpt-oss-120b` for text and tool calling, `meta-llama/llama-4-scout-17b-16e-instruct` for photos). It gets the computed values through tool calls and cites passages from a small knowledge base (BM25 search over `backend/app/kb/*.md`: CPCB AQI, WHO 2021 guidelines, GRAP, health protection, indoor air, emergency, smog science, sustainable living).
3. **Agents:** seven specialist agents, each with its own tools: Air Analyst, Health Guardian, Indoor Advisor, Routine Planner, Route Agent, Impact Explainer and Community Coordinator.
   - A supervisor step picks the agents for a question (keyword routing on the Groq free tier).
   - On Groq, the picked agents' tools are combined into **one tool-calling loop** to stay within the free tier's token limit.
   - The code also supports running two specialists in parallel (ThreadPoolExecutor) and a synthesiser step for providers with higher limits. Gemini is supported in the code, but the deployed version uses Groq only.
4. **Works without AI:** if no key is set, the key is rejected or the rate limit is hit, every feature returns a rule-based answer immediately. A rejected key is skipped for 15 minutes (circuit breaker). Pages that use AI first show the instant answer, then swap in the AI version when it is ready (labelled "AI" or "offline").

---

## 4. How the Solution Works

```mermaid
flowchart TD
    subgraph DATA ["1. Data sources"]
        OM["Open-Meteo: CAMS air quality + weather (hourly)"]
        WAQI["WAQI monitoring stations (optional map layer)"]
        OSM["OpenStreetMap: Nominatim / Photon search, OSRM routes, Overpass hospitals"]
        NEWS["Google News / Bing News RSS: weather and air news"]
        IOT["ESP32 sensor or iot/simulator.py"]
    end

    subgraph CALC ["2. Calculation and ML"]
        CPCB["CPCB AQI (24 h / 8 h averages)"]
        ML["HistGradientBoosting 72 h forecast"]
        ANOM["IsolationForest + 24 h z-score spikes"]
        RISK["Family risk + exposure"]
        IND["Indoor model + CADR + window plan"]
        RT["Route exposure along OSRM paths"]
        CLU["DBSCAN report hotspots"]
        ALR["Alert rules J1–J15"]
    end

    subgraph AI ["3. GenAI"]
        SUP["Supervisor: picks agents"]
        AG["Specialist agents with tools"]
        RAG["BM25 knowledge base"]
        LLM["Groq LLM, circuit breaker, offline fallback"]
    end

    subgraph UI ["4. React PWA"]
        APP["Dashboard, Weather, Assistant, Family, Indoor, Planner, Map, Impact, Community, Predictions, Settings"]
    end

    OM --> CPCB & ML
    ML --> ANOM
    IOT --> IND
    OSM --> RT
    CPCB --> RISK & IND & RT & ALR
    ML --> ALR
    SUP --> AG
    CPCB & ML & RISK & IND & RT --> AG
    AG --> RAG & LLM
    LLM --> APP
    ALR --> APP
    WAQI --> APP
    NEWS --> APP
    CLU --> APP
```

### Example flow
Question: *"Can Meera (6, asthma) play football outside this evening?"*

1. Location comes from the browser (or, if that is refused, an approximate city from the IP address).
2. The supervisor picks the **Health Guardian** and **Air Analyst** agents.
3. Tools return Meera's profile from SQLite, her risk score, the forecast for the evening and the cleanest 2-hour windows.
4. The knowledge base returns the relevant guidance, cited as [S1], [S2].
5. The AI writes the answer using only those numbers, for example to move play to the cleanest window or keep it indoors.

---

## 5. Assumptions Made

1. **AQI standard:** Indian CPCB breakpoints. PM2.5, PM10, NO2 and SO2 use 24-hour averages; CO and O3 use 8-hour averages, so a short ozone spike does not decide the AQI on its own.
2. **Data resolution:** Open-Meteo CAMS is a model grid of roughly 10–40 km, so readings are cached per ~11 km area. The pollution map smooths values between grid points; it does not use WAQI stations or IoT sensors for this. WAQI stations, when a token is set, are shown as a separate map layer on the US-EPA scale.
3. **Cigarette equivalent:** 22 µg/m³ of PM2.5 over one day ≈ 1 cigarette (Berkeley Earth). It is a rough comparison, not a medical measure.
4. **Indoor model:** single-zone steady-state mass balance with penetration 0.8, infiltration about 0.6 air changes per hour by default, and the purifier's CADR as removal.
5. **Commute exposure:** average AQI sampled along the route × a mode factor (in-vehicle vs. ambient, from commuter exposure studies) × travel time. OSRM has car, bike and foot profiles only, so bus, metro, auto and school bus use the car route.
6. **Emission factors:** indicative Indian values (grid electricity 0.71 kg CO2/kWh, petrol car 0.17 kg/km, one 14.2 kg LPG cylinder ≈ 42 kg CO2).
7. **Storage:** a single SQLite file, created automatically on first start. No external database needed.

---

## 6. Evaluation Focus Areas

### A. Code Quality
- Clear layers: React pages (`frontend/src/pages`) → API routers, one per area (`backend/app/routers/`) → logic, one module per feature (`backend/app/services/`) → SQLite helpers (`backend/app/db.py`). `main.py` only builds the app (middleware, start-up warm-up, routers).
- Shared helpers in one place (`backend/app/core.py`): current location, points ledger, instant-then-AI answers.
- Every endpoint and public function has a docstring; every backend function has type hints (checked by Ruff's `ANN` rules, and 0 errors in Pyright); named constants instead of magic numbers.
- Backend lint and format (`ruff.toml`): pycodestyle, pyflakes, import order, bugbear, pyupgrade, simplify, comprehensions, return checks and type hints, plus `ruff format`.
- Frontend lint (`frontend/eslint.config.js`): ESLint recommended, React and React Hooks rules, with no blanket `eslint-disable` comments (the two deliberate exceptions name the rule and explain why).
- Repeated inline styles replaced by named CSS classes in `frontend/src/styles.css`; inline styles remain only for values computed from data (colours, widths).
- CI fails on any lint, format or test error, backend or frontend.
- Logging through Python's `logging` module; errors are chained (`raise ... from e`); SQL column names in dynamic statements come only from fixed lists.

### B. Security
- **Keys stay on the server:** `GROQ_API_KEY`, `GEMINI_API_KEY` and `WAQI_TOKEN` are read from `backend/.env` locally or from environment variables on Render. They are never sent to the browser. `.env` files are in `.gitignore`.
- **SQL:** all queries use `?` parameters.
- **Uploads:** photos are limited to 8 MB and saved under a random UUID file name, never the user's file name.
- **Timeouts:** every outside call has a timeout (air data 6 s connect / 25 s read, news and maps 6–18 s, LLM 45 s). Rate-limit waits are capped at 8 s.
- **Privacy:** an optional "coarse location" setting rounds the saved location to about 1 km.

### C. Efficiency
- Plain HTTPX calls to the LLM (`services/llm.py`); no heavy AI SDKs.
- BM25 retrieval in pure Python; no vector database or embedding model.
- Air data cached per ~11 km area; the forecast model trains once per area and is reused.
- On startup the server warms the forecast and the AI daily brief, quiz and coach in the background.
- Frontend: pages load on demand and are prefetched; API responses are cached in localStorage, so a revisit shows the last data instantly and refreshes it quietly.

### D. Testing
- **208 automated tests:** 183 backend (pytest) + 25 frontend (Vitest). **87% backend line coverage.**
- Every test run uses a temporary database and cache, simulated air data and a fake AI and fake internet, so tests are repeatable and never touch real data or keys.
- All tests live in **one folder** — `tests/` at the repo root (backend) and `frontend/tests/` (frontend):

  ```
  tests/
  └── backend/              ← 183 pytest tests (26 files + conftest.py)
  frontend/
  └── tests/                ← 25 Vitest tests (api, UI components, useApi hook)
  ```

  ```bash
  # Backend — from project root
  pytest tests/backend -v --cov=backend/app --cov-report=term-missing

  # Frontend — from frontend/
  cd frontend && npx vitest run
  ```
- What the backend tests cover (`tests/backend/`):
  - `test_cpcb_aqi.py`, `test_airdata.py`: CPCB breakpoints, sub-indices, 24 h / 8 h averaging.
  - `test_predictions.py`, `test_forecaster.py`: metrics against a baseline, back-test, AQI bands, non-overlapping clean windows, spike detection.
  - `test_family.py`, `test_risk.py`: misspelled conditions ("Astama"), zero outdoor hours, child with asthma, 14-day exposure history, add/remove member (404 when already removed).
  - `test_news.py`: only weather/air headlines kept, local news first, duplicates removed.
  - `test_geocode.py`: nearest same-name town chosen, alternatives offered.
  - `test_emergency.py`: 112/108 and danger signs always present, hospital parsing, offline message.
  - `test_ai_fallback.py`, `test_llm.py`, `test_ai_features.py`: instant offline answers, Groq client (text, JSON, tool calling, vision, bad key, rate limit), every AI feature with a fake model.
  - `test_live_data.py`, `test_network_services.py`: parsing of Open-Meteo, the AQI grid, WAQI, IP location, place search, routing and news feeds.
  - `test_endpoints.py`, `test_api.py`, `test_endpoints_actions.py`: main endpoints, chat, route comparison, photo reports, settings, location, habits, devices, campaigns, admin roles, CSV export.
  - `test_indoor_hacks.py`: each hack's effect matches the indoor model, sealing alone flagged when it traps cooking smoke, photo extension whitelist, role validation, 404s.
  - `test_security.py`, `test_accessibility.py`, `test_efficiency.py`, `test_indoor.py`, `test_impact.py`, `test_alerts.py`, `test_agents.py`, `test_routes.py`.
- Frontend tests (`frontend/tests/`): `api.test.js` (AQI bands, helpers, fetch error messages), `ui.test.jsx` (AQI pill label, AI/offline tag, error box announced to screen readers, Panel, Stat, SimTag) and `useApi.test.jsx` (data loads under React StrictMode).
- **CI:** GitHub Actions (`.github/workflows/ci.yml`) runs Ruff lint and format checks, the backend tests with an 80% coverage minimum, and the frontend ESLint, tests and build (Node 20) on every push.
- **Forecast back-test:** the Predictions page shows the model's real error against a "same as now" baseline on the last 14 days of data for your location.
- `FORCE_SIMULATED=1` runs the app with simulated air data and no internet; `/api/health/ai` shows whether the AI provider is reachable.

### E. Accessibility
- Interface and voice in **English, Hindi and Kannada**; AI answers in the chosen language.
- Voice input (browser speech recognition) and read-aloud (speech synthesis) in the Assistant.
- AQI is never shown by colour alone: every band also has a text label.
- Keyboard focus styles, ARIA labels on navigation, error messages announced to screen readers.
- Installable PWA (`vite-plugin-pwa`), responsive layout with a mobile bottom bar.

### F. Problem Statement Alignment
Every page answers a smog-season question: *Is the air safe now? When will it be cleaner? Who in my family is most at risk? Should I open the window? Which route is cleaner? What can my neighbourhood do?*

---

## 7. Key Capabilities

### 1. Live air quality (CPCB)
- Hourly PM2.5, PM10, NO2, SO2, CO, O3 and weather from Open-Meteo (Copernicus CAMS).
- CPCB AQI with official averaging, dominant pollutant, colour band and cigarette equivalent.
- Location from the browser, IP fallback, or a searched place.

### 2. Forecast and spike detection
- `HistGradientBoostingRegressor` trained per location on about 90 days of hourly data. It learns the **hour-to-hour change** from lags, time of day and weather (temperature, humidity, wind, mixing height), then forecasts 72 hours ahead with a low–high range.
- Tested on the last 14 days against a persistence baseline. On Bengaluru data during development it was about 9% better at 1 hour and 14% better at 6 and 24 hours (this changes with location and season; the app shows the current numbers).
- The forecast AQI combines the ML PM forecast with CAMS gas forecasts.
- Spikes: Isolation Forest (2% contamination) + rolling 24-hour z-score > 3.
- What-if scenario: less traffic, less burning, more wind.

### 3. AI assistant and agents
- Seven specialist agents with tools (air, weather, forecast, clean windows, family, risk, indoor, routes, trip impact, community, knowledge search).
- Answers cite knowledge-base passages ([S1], [S2]) and show which agents and tools were used.
- Other AI features: daily brief, family plans, quiz and tutor (with today's live weather and AQI), habit coach, news notes, photo check for reports.

### 4. Family Care
- Members with age, conditions (misspellings recognised) and usual hours outdoors.
- Risk score = today's AQI / 5 × age vulnerability × condition factor × (0.6 + hours outdoors / 10, hours counted up to 8), capped at 100. The page shows the reason for each score.
- Exposure per day = daytime (7:00–20:00) average AQI × hours outdoors, for the last 14 days.
- AI daily protection plan per member (mask, timing, medicines to keep ready).

### 5. Indoor air
- Steady-state indoor PM2.5 from outdoor level, air changes, penetration, purifier and indoor sources (cooking, incense, frying).
- Purifier size: **CADR (m³/h) = room volume (m³) × target air changes per hour** (default 5), also shown in CFM (÷ 1.699).
- **Indoor air hacks:** sealing gaps, a DIY box-fan filter (MERV-13 filter on a 20-inch fan, taken as 170 m³/h), exhaust fan while cooking, wet mopping, skipping incense and coils, and a sized HEPA purifier. Each one changes one input of the indoor model, so the page shows indoor PM2.5 before → after for your room size, today's outdoor air and your cooking fuel. Sealing alone is flagged when it would trap cooking smoke. The page also notes that house plants don't measurably clean indoor air.
- Window plan from the forecast; filter replacement and CO2 advice; live readings from an ESP32 or the simulator.

### 6. Clean route finder
- Real road routes from OSRM, with alternatives, for 9 modes (petrol car, two-wheeler, carpool, auto, bus, school bus, metro, cycle, walk).
- Each route: pollution sampled along it, exposure, time and CO2. Routes are ranked by exposure.

### 7. Impact
- Personal CO2 footprint and what-if changes (fewer car trips, carpool, induction cooking, less waste, energy saving) with yearly CO2 saved.
- Habits, streaks, points, challenges.
- Monthly report that opens in a printable page (save as PDF from the browser).

### 8. Community
- Reports (garbage burning, construction dust and others) with location and optional photo; the vision model checks the photo.
- DBSCAN clustering of reports into hotspots (1.2 km radius).
- Campaigns, leaderboard, admin/RWA verification of reports, `/api/smartcity` JSON feed and CSV exports.

### 9. News and emergency
- Weather and air news from 12 major Indian papers (Google News and Bing News RSS, plus publisher feeds), filtered to weather/air topics, local first, with short AI notes.
- Emergency: 112 and 108 buttons that dial on phones (QR code on desktop), danger signs by AQI level, nearest hospitals from OpenStreetMap.

### 10. Alerts
- 15 rules (J1–J15): AQI band changes, vulnerable members, indoor sensor levels, window timing, spikes and multi-day smog forecasts.

### 11. Maps
- Pollution map with a smoothed AQI layer, optional WAQI stations, community reports, street and satellite views (OpenStreetMap and Esri, no map API key needed).

---

## 8. Repository Structure

```
breathesmart-ai/
├── backend/
│   ├── app/
│   │   ├── main.py            # builds the FastAPI app: middleware, warm-up, routers
│   │   ├── core.py            # shared helpers: location, points ledger, instant-then-AI answers
│   │   ├── routers/           # REST endpoints, one module per area
│   │   │   ├── system.py      # health, settings, location
│   │   │   ├── air.py         # air quality, weather, forecast, brief
│   │   │   ├── assistant.py   # chat, emergency, quiz, tutor, coach, news, alerts
│   │   │   ├── family.py      # members, risk, plans, exposure
│   │   │   ├── indoor.py      # rooms, devices, purifier, hacks, sensors
│   │   │   ├── lifestyle.py   # planner, habits, trips, routes, impact, challenges
│   │   │   ├── community.py   # reports, hotspots, campaigns, leaderboard
│   │   │   └── admin.py       # admin, smart-city feed, CSV export
│   │   ├── config.py          # settings, paths, keys from .env or environment
│   │   ├── db.py              # SQLite schema and helpers
│   │   ├── kb/                # knowledge base for the AI (8 markdown files)
│   │   └── services/
│   │       ├── agents.py      # supervisor, 7 specialist agents, tools
│   │       ├── airdata.py     # Open-Meteo + WAQI, CPCB AQI, map grid, cache
│   │       ├── alerts.py      # alert rules J1–J15
│   │       ├── emergency.py   # 112/108, danger signs, hospitals (Overpass)
│   │       ├── forecaster.py  # 72 h ML forecast, back-test, spikes, clean windows
│   │       ├── genai.py       # brief, plans, quiz, tutor, coach, offline fallbacks
│   │       ├── geoip.py       # approximate location from IP
│   │       ├── impact.py      # CO2 factors, trip impact, what-if
│   │       ├── indoor.py      # indoor model, CADR, window plan, hacks
│   │       ├── iot.py         # sensor readings and devices
│   │       ├── llm.py         # Groq / Gemini REST client, circuit breaker
│   │       ├── news.py        # weather/air news collection and filtering
│   │       ├── rag.py         # BM25 search over kb/
│   │       ├── risk.py        # family risk score and exposure
│   │       ├── routes.py      # place search, OSRM routes, route exposure
│   │       ├── vision.py      # photo check for reports
│   │       └── weather.py     # weather data
│   └── requirements.txt       # backend dependencies (minimum versions)
├── frontend/
│   ├── index.html             # splash screen while the app loads
│   ├── src/
│   │   ├── pages/             # 11 pages (Dashboard, Weather, Assistant, Family, ...)
│   │   ├── components/        # shared UI and map parts
│   │   ├── api.js             # API calls, cache, retry while the server wakes
│   │   ├── i18n.js            # English, Hindi, Kannada labels
│   │   ├── App.jsx            # layout, navigation, location detection
│   │   ├── test-setup.js      # Vitest global setup (jsdom stubs)
│   │   └── main.jsx
│   ├── tests/                 # frontend test suite (Vitest + Testing Library)
│   │   ├── api.test.js        # AQI bands, helpers, fetch error handling (8 tests)
│   │   ├── ui.test.jsx        # UI component rendering and accessibility (16 tests)
│   │   └── useApi.test.jsx    # data hook works under React StrictMode (1 test)
│   ├── eslint.config.js       # ESLint rules (React + Hooks)
│   ├── package.json
│   └── vite.config.js         # Vite + PWA + Vitest config + dev proxy to backend
├── tests/                     # ALL backend tests in one place
│   └── backend/               # pytest suite — 183 tests, 26 files
│       ├── conftest.py        # shared fixtures: temp DB, fake AI, fake HTTP
│       └── test_*.py
├── iot/
│   ├── esp32_air_sensor/      # ESP32 firmware (PMS5003, MH-Z19B, DHT22)
│   └── simulator.py           # sends simulated readings for 4 rooms
├── .github/workflows/ci.yml   # lint + format checks, backend tests (80% cov), frontend lint, tests + build
├── conftest.py                # root-level pytest path setup
├── netlify.toml               # frontend build and /api proxy to Render
├── render.yaml                # backend service on Render
├── pyproject.toml             # project info, pytest + coverage settings
├── ruff.toml                  # backend lint + format rules (incl. type hints)
├── pyrightconfig.json
├── start.bat                  # Windows: start backend and frontend
└── start.sh                   # Linux/macOS: start backend and frontend
```

---

## 9. Quickstart

### Prerequisites
- Python 3.11
- Node.js 20 (with npm)

### Backend
```bash
cd backend
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

Create `backend/.env` (never commit or upload this file):
```env
# AI (free key at https://console.groq.com/keys)
GROQ_API_KEY=your_groq_key

# Optional: monitoring stations on the map (free token at https://aqicn.org/data-platform/token)
WAQI_TOKEN=

# Optional: Gemini is supported in the code but not needed
GEMINI_API_KEY=

# 1 = simulated air data, no internet needed
FORCE_SIMULATED=0
```
Without any key the app still works, with rule-based answers instead of AI.

### Frontend
```bash
cd frontend
npm install
```

---

## 10. Running

**One click:** `start.bat` (Windows) or `./start.sh` (Linux/macOS).

**Manually:**
```bash
# terminal 1 - backend on port 8000
cd backend
python -m uvicorn app.main:app --port 8000 --reload

# terminal 2 - frontend on port 5173
cd frontend
npm run dev
```
Open http://localhost:5173. The SQLite database is created on first start.

### Deployment (what the live demo uses)
- **Backend on Render:** `render.yaml` (Python 3.11, root `backend`, health check `/api/ping`). Add `GROQ_API_KEY` (and optionally `WAQI_TOKEN`) as environment variables in Render.
- **Frontend on Netlify:** `netlify.toml` builds `frontend` and forwards `/api/*` and `/uploads/*` to the Render backend.
- Render's free plan sleeps when idle and its disk is not permanent, so saved family members and reports can reset after a restart.

---

## 11. IoT Sensors

Without hardware:
```bash
cd iot
python simulator.py
```
This sends PM2.5, PM10, CO2, temperature and humidity for 4 rooms to `POST /api/iot/readings`.

With hardware: flash `iot/esp32_air_sensor/esp32_air_sensor.ino` to an ESP32 wired to a PMS5003 (particles), MH-Z19B (CO2) and DHT22 (temperature/humidity).

---

## 12. REST API (main endpoints)

Full interactive list at http://localhost:8000/docs.

| Area | Endpoint | Method | Purpose |
|---|---|---|---|
| Health | `/api/ping`, `/api/health`, `/api/health/ai` | GET | Server up, data status, AI provider status |
| Location | `/api/location/detect`, `/api/location/ip` | POST | Set location from browser or IP |
| Location | `/api/geocode` | GET | Place search |
| Air | `/api/air/now`, `/api/air/current` | GET | Live CPCB AQI and pollutants |
| Air | `/api/air/history`, `/api/air/grid`, `/api/air/stations` | GET | Past hours, map grid, WAQI stations |
| Weather | `/api/weather` | GET | Current weather and forecast |
| Forecast | `/api/forecast`, `/api/forecast/windows`, `/api/forecast/anomalies` | GET | 72 h forecast + back-test, clean windows, spikes |
| Forecast | `/api/forecast/scenario` | POST | What-if traffic/burning/wind |
| Assistant | `/api/assistant/chat` | POST | Multi-agent chat with sources |
| Assistant | `/api/brief`, `/api/coach`, `/api/news` | GET | Daily brief, habit coach, weather/air news |
| Education | `/api/education/quiz` (GET), `/api/education/tutor` (POST) | | Quiz and tutor |
| Emergency | `/api/assistant/emergency`, `/api/emergency/hospitals` | GET | Guidance, nearest hospitals |
| Family | `/api/family` | GET, POST | List / add members |
| Family | `/api/family/{id}` | PUT, DELETE | Edit / remove a member |
| Family | `/api/family/risk`, `/api/family/exposure` | GET | Risk scores, 14-day exposure |
| Family | `/api/family/plans` | POST | AI protection plans |
| Indoor | `/api/indoor`, `/api/indoor/purifier?volume=` | GET | Rooms and sensors, CADR sizing |
| Indoor | `/api/indoor/hacks?volume=` | GET | Low-cost hacks with indoor PM2.5 before → after |
| Indoor | `/api/indoor/plan` | POST | Window and purifier plan |
| IoT | `/api/iot/readings` | POST | Sensor readings |
| Routes | `/api/routes/compare` | POST | Compare routes by exposure, time, CO2 |
| Impact | `/api/impact/footprint`, `/api/impact/summary` | GET | Footprint, points and savings |
| Impact | `/api/impact/whatif` | POST | Lifestyle what-if |
| Community | `/api/community/reports` | GET, POST | Reports (photo upload) |
| Community | `/api/community/reports/{id}` | PATCH | Verify / resolve a report |
| Community | `/api/community/hotspots` | GET | DBSCAN hotspots |
| City | `/api/smartcity`, `/api/export/{kind}.csv` | GET | JSON feed, CSV export |

---

## 13. Data Sources and Credits

- Air quality and weather: Copernicus Atmosphere Monitoring Service (CAMS) and Open-Meteo.
- Monitoring stations (optional): World Air Quality Index project (aqicn.org).
- Maps, search, routes and hospitals: OpenStreetMap contributors, Nominatim, Photon, OSRM, Overpass; satellite imagery from Esri.
- News: Google News and Bing News RSS, publisher RSS feeds.
- AI: Groq.
- Standards: Central Pollution Control Board (CPCB) India, WHO Air Quality Guidelines 2021, GRAP.