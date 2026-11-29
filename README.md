# 🌿 BreatheSmart AI
### Intelligent Environmental Health & Winter Smog Defense Command Center

[![Production Deployment](https://img.shields.io/badge/Production%20Deployment-Netlify%20%2B%20Render-00ad9f?style=for-the-badge&logo=netlify&logoColor=white)](https://smartbreathe-ai.netlify.app/)
[![Automated Tests](https://img.shields.io/badge/Automated%20Tests-208%20Passed%20(183%20BE%20%2B%2025%20FE)-00e676?style=for-the-badge&logo=pytest&logoColor=white)](https://github.com/Anu5156/Breathe-Smart-AI)
[![Code Quality](https://img.shields.io/badge/Code%20Quality-Ruff%20%2B%20Pyright%20%2B%20ESLint-blue?style=for-the-badge&logo=python&logoColor=white)](https://github.com/Anu5156/Breathe-Smart-AI)
[![Accessibility](https://img.shields.io/badge/Accessibility-EN%20%7C%20HI%20%7C%20KN%20%2B%20Voice%20%2B%20PWA-green?style=for-the-badge&logo=w3c&logoColor=white)](https://smartbreathe-ai.netlify.app/)
[![Generative AI](https://img.shields.io/badge/Generative%20AI-Groq%20LLM%20%2B%207%20Agents-4285F4?style=for-the-badge&logo=groq&logoColor=white)](https://smartbreathe-ai.netlify.app/)
[![Privacy & Security](https://img.shields.io/badge/Security-Server--Side%20Keys%20%7C%20SQLite-ff1744?style=for-the-badge&logo=shield&logoColor=white)](https://github.com/Anu5156/Breathe-Smart-AI)

> **BreatheSmart AI** is a full-stack environmental health and clean-air assistant engineered for families and communities facing winter smog. It ingests live air-quality and weather feeds, calculates official **Indian CPCB AQI**, forecasts the next **72 hours** with a per-location machine-learning model, and turns deterministic metrics into plain-language daily actions for each family member, your home, your commute, and your neighbourhood.
>
> 🌐 **Live Production App**: **[https://smartbreathe-ai.netlify.app/](https://smartbreathe-ai.netlify.app/)** *(frontend on Netlify, backend on Render's free plan — the first request after an idle period can take up to a minute while the server wakes up).*

---

## 📑 Table of Contents

1. [Chosen Vertical](#1-chosen-vertical)
2. [Approach and Logic](#2-approach-and-logic)
3. [How the Solution Works](#3-how-the-solution-works)
4. [Assumptions Made](#4-assumptions-made)
5. [Evaluation Focus Areas](#5-evaluation-focus-areas)
   - [5.1 Code Quality & Architecture](#51-code-quality--architecture)
   - [5.2 Defensive Security & Privacy](#52-defensive-security--privacy)
   - [5.3 Resource Efficiency & Runtime Performance](#53-resource-efficiency--runtime-performance)
   - [5.4 Automated Testing & Validation Framework](#54-automated-testing--validation-framework)
   - [5.5 Inclusive Accessibility & Multilingual PWA](#55-inclusive-accessibility--multilingual-pwa)
   - [5.6 Problem Statement Alignment & Domain Impact](#56-problem-statement-alignment--domain-impact)
6. [System Architecture & Key Capabilities](#6-system-architecture--key-capabilities)
7. [Mathematical & Machine-Learning Models](#7-mathematical--machine-learning-models)
8. [Defensive Engineering & Threat Modeling](#8-defensive-engineering--threat-modeling)
9. [Quickstart, Deployment & Verification Runbook](#9-quickstart-deployment--verification-runbook)
10. [Project Directory Structure](#10-project-directory-structure)

---

## 1. Chosen Vertical

### Domain: Climate Tech & Environmental Health — Winter Smog Defense
Every winter, temperature inversions, low wind speeds, crop-residue burning, vehicular exhaust, and construction dust push AQI in many Indian cities into the **Poor** to **Severe** range. Most public dashboards display only a single raw AQI number and leave households guessing what it means for a child with asthma, an elderly parent, an open window, or the morning commute.

### Target Personas
- **Families & Vulnerable Households**: Parents, children with respiratory sensitivities, and elderly members needing personalised risk scores, clean outdoor windows, indoor purifier sizing, and emergency readiness.
- **Daily Commuters & Citizens**: Residents choosing between commute modes/routes, cutting household CO₂, and reporting local burning or dust hotspots in their neighbourhood.

### Problem → Solution Mapping

| Problem in Smog Season | What BreatheSmart AI Does | Where in the Code |
| :--- | :--- | :--- |
| An AQI number is hard to interpret | Computes Indian **CPCB AQI** from PM₂.₅, PM₁₀, NO₂, SO₂, CO, and O₃ (24 h / 8 h averaging) with colour + text band + approximate cigarette equivalent | [`services/airdata.py`](backend/app/services/airdata.py) |
| People cannot plan around bad hours | **72-hour** `HistGradientBoostingRegressor` PM₂.₅/PM₁₀ forecast with uncertainty range, cleanest 2-hour windows, and spike detection | [`services/forecaster.py`](backend/app/services/forecaster.py) |
| Generic advice ignores individual risk | Per-member risk score from age, health conditions, and outdoor hours, plus tailored daily protection plans | [`services/risk.py`](backend/app/services/risk.py), [`services/genai.py`](backend/app/services/genai.py) |
| Smog infiltrates indoors | Steady-state indoor mass-balance model, **6 low-cost indoor hacks** with before/after PM₂.₅, window plan, and purifier **CADR** sizing | [`services/indoor.py`](backend/app/services/indoor.py) |
| Commutes add hidden exposure | Compares real **OSRM** road routes across 9 modes by pollution exposure along the path, travel time, and CO₂ | [`services/routes.py`](backend/app/services/routes.py) |
| Local burning goes unreported | Citizen reports with optional photo verified by a vision LLM, **DBSCAN** hotspot clusters, RWA review, JSON/CSV export | [`routers/community.py`](backend/app/routers/community.py), [`services/vision.py`](backend/app/services/vision.py) |
| Acute smog emergencies | One-tap **112 / 108** emergency actions, AQI-tiered danger signs, and nearest hospitals from OpenStreetMap Overpass | [`services/emergency.py`](backend/app/services/emergency.py) |

---

## 2. Approach and Logic

### Core Principle: Numbers from Code, Words from AI
Language models can hallucinate numbers. In BreatheSmart AI, **every quantitative metric** (AQI, 72 h forecast, risk score, exposure, indoor PM₂.₅, CADR, CO₂) is computed deterministically by Python formulas or scikit-learn models. The LLM only receives those computed values via tool calls and translates them into clear, actionable guidance.

1. **Deterministic Calculation & ML Layer**: Pure Python environmental physics formulas and scikit-learn models (`HistGradientBoostingRegressor`, `IsolationForest`, `DBSCAN`).
2. **GenAI & RAG Layer**: Groq (`openai/gpt-oss-120b` for text/tool-calling, `meta-llama/llama-4-scout-17b-16e-instruct` for report photo verification) grounded by pure-Python **BM25** retrieval over 8 curated markdown knowledge-base documents (`backend/app/kb/*.md`: CPCB AQI, WHO 2021 guidelines, GRAP, health protection, indoor air, emergency, smog science, sustainable living), cited as `[S1]`, `[S2]`.
3. **Multi-Agent Supervisor Architecture**: Seven specialist agents—**Air Analyst**, **Health Guardian**, **Indoor Advisor**, **Routine Planner**, **Route Agent**, **Impact Explainer**, and **Community Coordinator**—each with dedicated tools.
   - A supervisor step routes questions to relevant specialists (keyword routing on the Groq free tier).
   - On Groq, selected specialists' tools merge into **one tool-calling loop** to stay within free-tier token limits; the codebase also supports parallel execution (`ThreadPoolExecutor`) and synthesis for higher-limit providers (Gemini is supported in `services/llm.py`, while the live deployment uses Groq).
4. **Resilient Offline Fallback**: If no API key is configured, a key is rejected, or a rate limit is hit, every AI feature immediately returns a structured rule-based answer. A rejected key is isolated by a **15-minute circuit breaker**. AI-powered pages paint the instant rule-based response first and seamlessly upgrade when the LLM reply arrives (clearly badged `"AI"` or `"Offline AI"`).

---

## 3. How the Solution Works

```mermaid
flowchart TD
    subgraph DATA ["1. Live Data & IoT Sources"]
        OM["Open-Meteo: CAMS Air Quality + Weather (hourly)"]
        WAQI["WAQI Monitoring Stations (optional map layer)"]
        OSM["OpenStreetMap: Nominatim / Photon, OSRM Routes, Overpass Hospitals"]
        NEWS["Google News / Bing News RSS: Weather & Air News"]
        IOT["ESP32 Hardware Sensor or iot/simulator.py"]
    end

    subgraph CALC ["2. Deterministic Calculation & ML"]
        CPCB["CPCB AQI (24 h / 8 h averaging)"]
        ML["HistGradientBoosting 72 h Forecast + Back-test"]
        ANOM["IsolationForest + 24 h z-score Spike Detection"]
        RISK["Family Risk Score + 14-Day Exposure"]
        IND["Indoor Mass-Balance + CADR + 6 Hacks + Window Plan"]
        RT["Route Exposure along OSRM Paths"]
        CLU["DBSCAN Community Hotspots (1.2 km)"]
        ALR["15 Alert Rules (J1–J15)"]
    end

    subgraph AI ["3. Multi-Agent GenAI & RAG"]
        SUP["Supervisor: Specialist Selection"]
        AG["7 Specialist Agents + Tool Loop"]
        RAG["Pure-Python BM25 Knowledge Base (8 Docs)"]
        LLM["Groq REST Client + Circuit Breaker + Offline Fallback"]
    end

    subgraph UI ["4. React 18 PWA (EN / HI / KN)"]
        APP["Dashboard · Weather · Assistant · Family · Indoor · Planner · Map · Impact · Community · Predictions · Settings"]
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

### End-to-End Example Flow
**User Query:** *"Can Meera (6, asthma) play football outside this evening?"*
1. **Location Resolution**: Browser geolocation (or IP fallback via `geoip.py`) sets the active coordinates.
2. **Supervisor Routing**: Selects **Health Guardian** and **Air Analyst**.
3. **Tool Execution**: Tools fetch Meera's SQLite profile, compute her current risk score, retrieve the evening hourly forecast, and find the cleanest 2-hour outdoor windows.
4. **Knowledge Retrieval**: BM25 searches `health_protection.md` and `cpcb_aqi.md` and returns cited passages (`[S1]`, `[S2]`).
5. **Grounded Response**: Groq synthesises advice using **only** the computed numbers—recommending either moving play to the cleanest window or keeping it indoors.

---

## 4. Assumptions Made

1. **AQI Standard**: Indian **CPCB** breakpoints. PM₂.₅, PM₁₀, NO₂, and SO₂ use 24-hour averages; CO and O₃ use 8-hour averages so a brief ozone peak does not dominate the daily index alone.
2. **Spatial Resolution**: Open-Meteo CAMS is a 10–40 km atmospheric model grid; readings are cached per ~11 km tile. The smoothed pollution map interpolates grid points rather than WAQI/IoT sensors; WAQI stations (when `WAQI_TOKEN` is set) render as a separate US-EPA station layer.
3. **Cigarette Equivalent**: `22 µg/m³` of PM₂.₅ over 24 hours ≈ 1 cigarette (Berkeley Earth heuristic)—an intuitive communication aid, not a clinical metric.
4. **Indoor Air Model**: Single-zone steady-state mass balance with outdoor penetration `0.8`, default infiltration `~0.6 ACH`, indoor source terms (cooking/incense/frying), and purifier CADR removal.
5. **Commute Exposure**: Mean AQI sampled along the OSRM geometry × mode-specific inhalation/cabin factor × travel duration. Because OSRM provides car, cycle, and foot profiles only, bus, metro, auto, and school bus reuse the car road geometry with mode-specific exposure and emission factors.
6. **Emission Factors**: Indicative Indian grid/fuel factors (grid electricity `0.71 kg CO₂/kWh`, petrol car `0.17 kg CO₂/km`, one 14.2 kg LPG cylinder `≈ 42 kg CO₂`).
7. **Persistence**: Single zero-config **SQLite** database (`backend/breathesmart.db`), created automatically on startup. On Render's free tier, ephemeral disk resets between container restarts.

---

## 5. Evaluation Focus Areas

### 5.1 Code Quality & Architecture
- **Layered Separation**: React pages (`frontend/src/pages/`) → Domain API routers (`backend/app/routers/`, 8 modules) → Pure feature services (`backend/app/services/`, 17 modules) → SQLite data access (`backend/app/db.py`). `main.py` solely wires middleware, startup warm-up, and routers.
- **Shared Core Helpers**: `backend/app/core.py` centralises location resolution, points ledger, and instant-then-AI response orchestration.
- **Strict Typing & Docstrings**: Every backend function has type annotations (enforced by Ruff `ANN` rules and verified with 0 errors in Pyright/`pyrightconfig.json`) and concise docstrings.
- **Backend Linting & Formatting**: Configured in `ruff.toml` (`E`, `W`, `F`, `I`, `B`, `UP`, `SIM`, `C4`, `RET`, `PIE`, `ANN`, plus `ruff format`).
- **Frontend Linting & Styling**: `frontend/eslint.config.js` enforces ESLint recommended + React + React Hooks rules; repeated styles live in `frontend/src/styles.css` with inline styles reserved for dynamic data values.

### 5.2 Defensive Security & Privacy
- **Server-Side Secrets**: `GROQ_API_KEY`, `GEMINI_API_KEY`, and `WAQI_TOKEN` are loaded from `backend/.env` locally or Render environment variables; never exposed to the browser and `.env` is gitignored.
- **SQL Injection Prevention**: All SQLite queries use parameterised `?` bindings; dynamic column identifiers are strictly whitelisted.
- **Safe File Uploads**: Community report photos are capped at **8 MB**, extension-whitelisted, and stored under random UUID filenames.
- **Bounded External I/O**: Every outbound HTTP request enforces explicit connect/read timeouts (air data `6 s / 25 s`, maps & news `6–18 s`, LLM `45 s`) with rate-limit retry waits capped at `8 s`.
- **Location Privacy**: Optional coarse-location mode rounds stored coordinates to ~1 km precision.

### 5.3 Resource Efficiency & Runtime Performance
- **Zero Heavy AI SDKs**: Direct `httpx` REST calls to Groq/Gemini (`services/llm.py`) and pure-Python BM25 retrieval (`services/rag.py`)—no vector DB or embedding model overhead.
- **Spatial & Model Caching**: Air-quality feeds are cached per ~11 km area; per-location ML forecast models train once and are reused; startup background tasks warm the forecast, daily brief, quiz, and habit coach.
- **Fast Frontend Delivery**: Route-level lazy loading with prefetching plus `localStorage` response caching so repeat visits render immediately and refresh in the background.

### 5.4 Automated Testing & Validation Framework

BreatheSmart AI uses a **Dual Automated Test Framework** (**208 automated tests: 183 backend + 25 frontend**) that runs completely isolated using a temporary SQLite database and cache, `FORCE_SIMULATED=1`, and mocked HTTP/LLM fixtures—never touching real user data or live API keys:
1. **Backend Suite (`pytest`)**: `183` tests across `26` modules in [`backend/tests/`](backend/tests/) with **88% statement coverage** (`>= 80%` enforced in CI).
2. **Frontend Suite (`Vitest` + Testing Library)**: `25` tests across `3` modules in [`frontend/tests/`](frontend/tests/) running in `jsdom`.

#### Running the Automated Test Suite
```bash
# Backend lint, format check, and 183-test suite with coverage
ruff check backend
ruff format --check backend
pytest backend/tests -v --cov=backend/app --cov-report=term-missing

# Frontend lint, 25-test suite, and production build
cd frontend
npm run lint
npx vitest run
npm run build
```

#### Automated Test Suite Inventory (208 Tests Across 29 Test Suites)

| Layer | Test Suite | Tests | Assertion Objective | Status |
| :--- | :--- | :---: | :--- | :---: |
| **Backend** | `test_cpcb_aqi.py`, `test_airdata.py` | 12 | CPCB breakpoints, sub-indices, 24 h / 8 h averaging, grid & cache | ✅ PASS |
| **Backend** | `test_predictions.py`, `test_forecaster.py` | 5 | 72 h ML forecast, persistence back-test, clean windows, spike detection | ✅ PASS |
| **Backend** | `test_family.py`, `test_risk.py` | 8 | Fuzzy condition parsing (`"Astama"`), child/elderly risk, 14-day exposure, 404s | ✅ PASS |
| **Backend** | `test_indoor.py`, `test_indoor_hacks.py` | 15 | Steady-state indoor model, CADR sizing, 6 hacks before/after, sealing smoke trap | ✅ PASS |
| **Backend** | `test_ai_fallback.py`, `test_llm.py`, `test_ai_features.py`, `test_agents.py` | 26 | Offline fallbacks, Groq REST/JSON/tools/vision, circuit breaker, 7 agents | ✅ PASS |
| **Backend** | `test_live_data.py`, `test_network_services.py`, `test_news.py`, `test_geocode.py` | 19 | Open-Meteo, WAQI, GeoIP, Nominatim/Photon, OSRM, filtered local news | ✅ PASS |
| **Backend** | `test_endpoints.py`, `test_api.py`, `test_endpoints_actions.py` | 80 | Full REST API CRUD, chat, route compare, photo upload, admin RWA, CSV/JSON export | ✅ PASS |
| **Backend** | `test_emergency.py`, `test_impact.py`, `test_alerts.py`, `test_routes.py` | 9 | `112`/`108` danger signs, Overpass hospitals, CO₂/what-if, J1–J15 alerts, OSRM modes | ✅ PASS |
| **Backend** | `test_security.py`, `test_accessibility.py`, `test_efficiency.py` | 9 | Parameterised SQL, no hardcoded secrets, upload UUID/extension checks, non-colour labels | ✅ PASS |
| **Frontend** | `frontend/tests/api.test.js` | 8 | CPCB band mapping, timestamp/label formatters, `api()` JSON & offline errors | ✅ PASS |
| **Frontend** | `frontend/tests/ui.test.jsx` | 16 | `AqiPill` text+colour, `AiTag`, `ErrorBox` ARIA `alert` retry, `Panel`, `Stat`, `SimTag` | ✅ PASS |
| **Frontend** | `frontend/tests/useApi.test.jsx` | 1 | `useApi` hook data loading and state lifecycle under React StrictMode | ✅ PASS |

#### Code Coverage Summary (`pytest backend/tests --cov=backend/app`)
```text
================================================================================
Scope                              |  Stmts |   Miss |  Cover | CI Threshold
-----------------------------------|--------|--------|--------|-----------------
backend/app (all 31 Python files)  |   2989 |    368 |    88% | >= 80% enforced
================================================================================
Backend Summary  : 183 Passed | 0 Failed | 0 Skipped | Duration: 82.60s
Frontend Summary :  25 Passed | 0 Failed | 0 Skipped | Duration:  8.07s
Total Suite      : 208 Passed | 0 Failed | 0 Skipped
```

#### Manual & E2E Validation Matrix

| Validation Scenario | Test Action | Expected Behavior | Verification Status |
| :--- | :--- | :--- | :---: |
| **Offline / No-Key Resilience** | Remove `GROQ_API_KEY` or set `FORCE_SIMULATED=1` | Instant rule-based response served (`"Offline AI"` tag); zero crashes | ✅ Verified |
| **Indoor Hacks Physics Check** | Request `/api/indoor/hacks?volume=40` | Each of the 6 hacks returns modeled `before → after` PM₂.₅ (µg/m³) | ✅ Verified |
| **Unsafe Upload Rejection** | Upload oversized (`>8 MB`) or invalid file type | Rejected with `400`; valid photos stored with random UUID filename | ✅ Verified |
| **Multilingual & Voice UX** | Switch language (`EN` / `HI` / `KN`) in Settings | UI labels and AI Assistant replies update to selected language | ✅ Verified |
| **CI Pipeline Automation** | Push to `main` (`.github/workflows/ci.yml`) | Ruff lint/format, `pytest` (`>=80%` cov), ESLint, Vitest & Vite build pass | ✅ Verified |

---

### 5.5 Inclusive Accessibility & Multilingual PWA

| Accessibility Criterion | Implementation in BreatheSmart AI | Verification |
| :--- | :--- | :---: |
| **Multilingual UI & AI** | Full interface and AI Assistant responses in **English, Hindi, and Kannada** (`frontend/src/i18n.js`) | ✅ Verified |
| **Voice Input & Read-Aloud** | Browser Speech Recognition microphone input and Speech Synthesis read-aloud in Assistant | ✅ Verified |
| **Non-Colour-Only Status** | Every AQI pill displays both colour and explicit CPCB band text (`Good` … `Severe`) | ✅ Verified |
| **Screen-Reader Alerts & Landmarks** | Semantic landmarks, keyboard focus outlines, and `role="alert"` on `ErrorBox` | ✅ Verified |
| **Installable Offline PWA** | `vite-plugin-pwa` manifest + Workbox caching with responsive desktop & mobile bottom bar | ✅ Verified |

### 5.6 Problem Statement Alignment & Domain Impact

| Brief Requirement | Implementation | Measurable Impact Shown to User |
| :--- | :--- | :--- |
| GenAI-powered assistant | 7-agent tool-calling assistant + BM25 RAG | Grounded numbers + `"Impact:"` line for exposure/CO₂ choices |
| For families | Family Care profiles, risk & protection plans | 0–100 risk score with explanation + 14-day exposure history |
| And communities | Photo-verified reports, DBSCAN hotspots, campaigns, RWA review | Community points, CO₂ saved, hotspot clusters, CSV/JSON feed |
| Low-emission daily routines | Daily Planner (exercise window, commute mode, home actions) | kg CO₂ saved per commute choice + window AQI |
| Indoor air quality hacks | 6 low-cost hacks + window schedule + purifier sizing | Modeled indoor PM₂.₅ `before → after` (µg/m³) per hack |
| Sustainable alternatives | Green Impact what-if simulator + Clean Route Finder + habits | Yearly kg CO₂ & ₹ saved; per-route exposure, duration & CO₂ |

---

## 6. System Architecture & Key Capabilities

1. **Live Air Quality (CPCB)**: Hourly PM₂.₅, PM₁₀, NO₂, SO₂, CO, O₃, and weather from Open-Meteo (Copernicus CAMS), CPCB AQI, dominant pollutant, and cigarette equivalent.
2. **72-Hour Forecast & Spike Detection**: Per-location `HistGradientBoostingRegressor` predicting hour-to-hour deltas with uncertainty bands, 14-day persistence back-test, cleanest 2-hour windows, `IsolationForest` + 24 h z-score (`> 3`) spikes, and what-if traffic/burning/wind scenarios.
3. **AI Assistant, Brief, Coach, Quiz & Tutor**: 7 specialist agents with `[S1]`/`[S2]` knowledge citations, daily brief, habit coach, and weather/AQI-aware quiz & tutor.
4. **Family Care**: Member profiles, fuzzy condition matching, daily protection plans, and 14-day exposure tracking.
5. **Indoor Air & IoT**: Steady-state mass-balance simulation, 6 low-cost hacks, CADR sizing, window open/close schedule, and live ESP32 / simulator telemetry.
6. **Clean Route Finder**: OSRM road routes with alternatives across 9 transport modes ranked by cumulative exposure.
7. **Green Impact & Monthly Report**: Personal carbon footprint, lifestyle what-if savings, habit streaks, and printable monthly PDF report.
8. **Community & Smart-City Feed**: Vision-checked burning/dust reports, 1.2 km DBSCAN hotspots, campaigns, leaderboard, `/api/smartcity` JSON feed, and CSV exports.
9. **News, Alerts & Emergency**: Filtered weather/air news from 12+ Indian sources, 15 alert rules (`J1–J15`), `112`/`108` emergency actions, and Overpass hospital lookup.
10. **Interactive Maps**: Smoothed AQI grid layer, optional WAQI station pins, community reports, and street/satellite tiles (OpenStreetMap & Esri—no map API key required).

---

## 7. Mathematical & Machine-Learning Models

| Component | Formulation / Algorithm | Purpose |
| :--- | :--- | :--- |
| **CPCB AQI** | Piecewise linear interpolation across official CPCB sub-index breakpoints (`24 h` mean for PM₂.₅, PM₁₀, NO₂, SO₂; `8 h` mean for CO, O₃); `AQI = max(sub-indices)` | Standards-compliant air-quality index |
| **72 h Forecast** | `HistGradientBoostingRegressor` trained on ~90 days of hourly lags, diurnal features, and weather (temp, humidity, wind, mixing height), evaluated vs. persistence on last 14 days | Captures diurnal & meteorological dispersion |
| **Spike Detection** | `IsolationForest` (`contamination=0.02`) + rolling 24 h `z-score > 3` | Flags abrupt pollution anomalies |
| **Family Risk Score** | $\text{Risk} = \min\left(100,\ \frac{\text{AQI}}{5} \times f_{\text{age}} \times f_{\text{condition}} \times \left(0.6 + \frac{\min(h, 8)}{10}\right)\right)$ | Personalised vulnerability score (`0–100`) |
| **Indoor Mass Balance** | Steady-state single-zone: $C_{\text{in}} = \frac{p \cdot a \cdot C_{\text{out}} + S / V}{a + \text{CADR} / V}$ ($p=0.8$, $a \approx 0.6\text{ h}^{-1}$); $\text{CADR} = V \times \text{ACH}_{\text{target}}$ | Models indoor PM₂.₅, hacks, and purifier sizing |
| **Community Hotspots** | `DBSCAN` clustering over geodetic report coordinates (`1.2 km` radius) | Identifies recurring burning/dust clusters |

---

## 8. Defensive Engineering & Threat Modeling

| Threat Vector | STRIDE Category | Mitigation in BreatheSmart AI |
| :--- | :--- | :--- |
| **API Key Leakage** | Information Disclosure | `GROQ_API_KEY`, `GEMINI_API_KEY`, `WAQI_TOKEN` stay server-side in `backend/.env` / Render env vars; `.env` is gitignored |
| **SQL Injection** | Tampering | 100% parameterised `?` SQLite queries in `db.py`; fixed allowlists for dynamic column names |
| **Malicious File Uploads** | Tampering / DoS | 8 MB size cap, extension whitelist, and random UUID storage filenames in `routers/community.py` |
| **External API Hang / Rate Limit** | Denial of Service | Bounded `httpx` connect/read timeouts, capped 8 s retry waits, and 15-min LLM circuit breaker with instant offline fallback |
| **Location Privacy Exposure** | Information Disclosure | Optional coarse-location setting rounds coordinates to ~1 km |
| **Untrusted Input / XSS** | Tampering | Pydantic request validation on FastAPI endpoints; React auto-escaping in JSX |

---

## 9. Quickstart, Deployment & Verification Runbook

### 🌐 Live Deployment
- **App**: **[https://smartbreathe-ai.netlify.app/](https://smartbreathe-ai.netlify.app/)**
- **Backend (`render.yaml`)**: Python 3.11 on Render (`backend` root, health check `/api/ping`). Set `GROQ_API_KEY` (and optionally `WAQI_TOKEN`).
- **Frontend (`netlify.toml`)**: Builds `frontend/` and proxies `/api/*` and `/uploads/*` to Render.

### Prerequisites
- Python **3.11** · Node.js **20** (with npm)

### Local Setup
```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows PowerShell (or: source .venv/bin/activate)
pip install -r requirements.txt

# 2. Frontend
cd ../frontend
npm install
```

Create `backend/.env` (never commit this file):
```env
GROQ_API_KEY=your_groq_key        # Free key: https://console.groq.com/keys
WAQI_TOKEN=                       # Optional: https://aqicn.org/data-platform/token
GEMINI_API_KEY=                   # Optional: supported in code, not required
FORCE_SIMULATED=0                 # Set 1 to run offline with simulated air data
```

### Running Locally
- **One-click**: `start.bat` (Windows) or `./start.sh` (Linux/macOS)
- **Manual**:
  ```bash
  # Terminal 1 — Backend (http://localhost:8000, Swagger docs at /docs)
  cd backend
  python -m uvicorn app.main:app --port 8000 --reload

  # Terminal 2 — Frontend (http://localhost:5173)
  cd frontend
  npm run dev
  ```

### Verification Runbook (Lint & Automated Tests)
```bash
# Backend lint + format check (Ruff)
ruff check backend
ruff format --check backend

# Backend test suite (183 tests) with coverage
pytest backend/tests -v --cov=backend/app --cov-report=term-missing

# Frontend lint (ESLint) + tests (25 tests) + production build
cd frontend
npm run lint
npx vitest run
npm run build
```

### IoT Sensor Telemetry
- **Simulator** (no hardware needed): `cd iot && python simulator.py` (posts PM₂.₅, PM₁₀, CO₂, temperature, humidity for 4 rooms to `POST /api/iot/readings`).
- **Hardware**: Flash `iot/esp32_air_sensor/esp32_air_sensor.ino` to an ESP32 wired to `PMS5003`, `MH-Z19B`, and `DHT22`.

### Main REST API Endpoints
Full interactive OpenAPI docs at `http://localhost:8000/docs`:

| Area | Endpoint | Method | Purpose |
| :--- | :--- | :--- | :--- |
| Health | `/api/ping`, `/api/health`, `/api/health/ai` | `GET` | Server health, data status, AI provider status |
| Location | `/api/location/detect`, `/api/location/ip`, `/api/geocode` | `POST`, `GET` | Browser/IP location detection & place search |
| Air & Weather | `/api/air/now`, `/api/air/current`, `/api/air/history`, `/api/air/grid`, `/api/air/stations`, `/api/weather` | `GET` | Live CPCB AQI, history, map grid, WAQI stations, weather |
| Forecast | `/api/forecast`, `/api/forecast/windows`, `/api/forecast/anomalies`, `/api/forecast/scenario` | `GET`, `POST` | 72 h ML forecast + back-test, clean windows, spikes, what-if |
| Assistant | `/api/assistant/chat`, `/api/brief`, `/api/coach`, `/api/news` | `POST`, `GET` | Multi-agent chat with sources, brief, coach, news |
| Education & Emergency | `/api/education/quiz`, `/api/education/tutor`, `/api/assistant/emergency`, `/api/emergency/hospitals` | `GET`, `POST` | Quiz, tutor, danger signs, nearest hospitals |
| Family | `/api/family`, `/api/family/{id}`, `/api/family/risk`, `/api/family/exposure`, `/api/family/plans` | `GET`, `POST`, `PUT`, `DELETE` | Member CRUD, risk scores, 14-day exposure, AI plans |
| Indoor & IoT | `/api/indoor`, `/api/indoor/purifier`, `/api/indoor/hacks`, `/api/indoor/plan`, `/api/iot/readings` | `GET`, `POST` | Rooms, CADR sizing, 6 hacks, window plan, IoT readings |
| Routes & Impact | `/api/routes/compare`, `/api/impact/footprint`, `/api/impact/summary`, `/api/impact/whatif` | `GET`, `POST` | Route exposure comparison, carbon footprint & savings |
| Community & City | `/api/community/reports`, `/api/community/reports/{id}`, `/api/community/hotspots`, `/api/smartcity`, `/api/export/{kind}.csv` | `GET`, `POST`, `PATCH` | Photo-verified reports, DBSCAN hotspots, JSON/CSV feeds |

---

## 10. Project Directory Structure

```text
breathesmart-ai/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app wiring: middleware, warm-up, routers
│   │   ├── core.py            # Shared helpers: location, points ledger, instant-then-AI answers
│   │   ├── config.py          # Settings, paths, API keys from .env / environment
│   │   ├── db.py              # SQLite schema and parameterised query helpers
│   │   ├── kb/                # 8 Markdown knowledge-base files for BM25 RAG
│   │   ├── routers/           # 8 modular API routers (system, air, assistant, family, indoor, lifestyle, community, admin)
│   │   └── services/          # 17 domain services (agents, airdata, alerts, emergency, forecaster, genai, geoip, impact, indoor, iot, llm, news, rag, risk, routes, vision, weather)
│   ├── tests/                 # Backend test suite (183 pytest tests, 26 files + conftest.py)
│   └── requirements.txt       # Backend Python dependencies
├── frontend/
│   ├── index.html             # App shell & splash screen
│   ├── src/
│   │   ├── pages/             # 11 pages (Dashboard, Weather, Assistant, Family, Indoor, Planner, MapPage, Impact, Community, Predictions, Settings)
│   │   ├── components/        # Shared UI & map components (ui.jsx, MapBits.jsx, GoogleMapView.jsx)
│   │   ├── api.js             # API client, localStorage cache, Render wake-retry logic
│   │   ├── i18n.js            # English, Hindi, and Kannada translations
│   │   ├── App.jsx            # Layout, navigation, location detection
│   │   ├── styles.css         # Shared CSS design system
│   │   ├── test-setup.js      # Vitest jsdom setup
│   │   └── main.jsx           # Entry point
│   ├── tests/                 # Frontend test suite (25 Vitest tests)
│   │   ├── api.test.js        # AQI bands, formatters, fetch error handling (8 tests)
│   │   ├── ui.test.jsx        # UI components & accessibility checks (16 tests)
│   │   └── useApi.test.jsx    # StrictMode data hook test (1 test)
│   ├── eslint.config.js       # ESLint rules (Recommended + React + Hooks)
│   ├── package.json           # Frontend dependencies & scripts
│   └── vite.config.js         # Vite + PWA + Vitest config + dev proxy
├── iot/
│   ├── esp32_air_sensor/      # ESP32 firmware (PMS5003, MH-Z19B, DHT22)
│   └── simulator.py           # 4-room simulated sensor telemetry
├── .github/workflows/ci.yml   # CI: Ruff lint/format, pytest (>=80% cov), ESLint, Vitest, Vite build
├── conftest.py                # Root-level pytest Python path setup
├── netlify.toml               # Frontend build & /api proxy to Render
├── render.yaml                # Backend service configuration on Render
├── pyproject.toml             # Project metadata, pytest & coverage settings
├── ruff.toml                  # Backend lint & format configuration
├── pyrightconfig.json         # Type-checker configuration
├── start.bat                  # Windows one-click launcher
├── start.sh                   # Linux/macOS one-click launcher
└── README.md                  # Master technical documentation
```

### Data Sources & Credits
- **Air Quality & Weather**: Copernicus Atmosphere Monitoring Service (CAMS) & Open-Meteo
- **Monitoring Stations (Optional)**: World Air Quality Index (WAQI)
- **Maps, Search, Routing & Hospitals**: OpenStreetMap contributors, Nominatim, Photon, OSRM, Overpass; satellite tiles by Esri
- **News**: Google News, Bing News, and publisher RSS feeds
- **Generative AI**: Groq
- **Standards**: Central Pollution Control Board (CPCB) India, WHO Air Quality Guidelines 2021, GRAP

---

<div align="center">
  <sub>BreatheSmart AI — Intelligent Environmental Health &amp; Winter Smog Defense Command Center.</sub>
</div>
