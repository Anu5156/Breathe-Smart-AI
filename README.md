# BreatheSmart AI

> **Intelligent Environmental Health & Winter Smog Defense Platform**  
> Real-time atmospheric sensing, gradient-boosted ML forecasting, multi-agent GenAI orchestration, and smart indoor/commute defense.

---

## 1. Chosen Vertical

**Vertical: Climate Tech, Environmental Health & Public Safety (Winter Smog Defense)**

Rapid urbanization, meteorological temperature inversions, seasonal stubble burning, and vehicular/industrial emissions subject millions across urban regions (such as the Indo-Gangetic Plain and global smog capitals) to hazardous air quality indices (AQI 300–500+) every winter. 

BreatheSmart AI is engineered as a full-stack, hyper-local environmental health and climate defense platform designed to transform raw atmospheric telemetry into actionable, life-saving personal, familial, and community interventions.

---

## 2. Problem Statement Alignment

| Challenge in Severe Smog | BreatheSmart AI Solution | Direct System Impact |
|---|---|---|
| **Lagged, Confusing AQI Data** | Sub-30-minute CPCB multi-pollutant calculation ($PM_{2.5}, PM_{10}, NO_2, SO_2, CO, O_3$) with intuitive cigarette equivalents ($22\,\mu\text{g/m}^3 \approx 1\text{ cig/day}$). | Eliminates abstract numbers; provides instant intuitive health risk perception. |
| **Unpredictable Smog Episodes** | 72-hour `HistGradientBoostingRegressor` ML forecast + `IsolationForest` spike detector. | Enables proactive day-planning before severe pollution peaks trap residents outdoors. |
| **One-Size-Fits-All Advice** | Multi-agent health guardian factoring age, asthma, pregnancy, cardiovascular risk, and outdoor duration. | Tailored N95 mask advice, medication alerts, and personalized maximum safe outdoor hours. |
| **Hazardous Indoor Pollution** | Single-zone mass-balance aeration model + CADR purifier sizing + window opening/closing scheduler. | Prevents ambient smog infiltration while controlling indoor $CO_2$ buildup. |
| **Toxic Commutes & Exposure** | OSRM clean route finder integrating spatial pollution exposure ($\int \text{AQI}(s)\,ds$) across 8 transit modes. | Identifies routes with minimum cumulative particulate inhalation, not just fastest travel time. |
| **Unregulated Local Emissions** | Multimodal Vision AI citizen reporting verifying garbage burning and construction dust hotspots. | Closes the municipal enforcement loop with automated DBSCAN spatial clustering and CSV/JSON feeds. |

---

## 3. Approach and Core Logic

### Architectural Principle: *"Numbers from Code, Words from the AI"*
A critical vulnerability in standard AI healthcare and environmental applications is hallucination. Large Language Models often generate fabricated metrics or speculative numbers when asked for air quality indices or medical risk thresholds.

**BreatheSmart AI strictly decouples calculation from natural-language reasoning:**
1. **Deterministic Compute Layer**: All numerical values—CPCB sub-indices, 72-hour gradient-boosted regressions, cigarette equivalencies, Clean Air Delivery Rates (CADR), carbon footprint emission factors, and exposure doses—are derived **exclusively by deterministic Python math engines and verified scikit-learn models**.
2. **Grounded Generative AI Layer**: Large Language Models (Google Gemini 2.5 Flash / Groq LLMs) act strictly as **cognitive interpreters and coordinators**. They receive pre-computed, verified JSON payloads from specialized tools, reason over contextual family constraints, retrieve cited medical/regulatory guidance via BM25 RAG, and produce empathetic, culturally localized plans.
3. **Multi-Agent Supervisor-Worker Topology**: Rather than relying on a single monolithic prompt, user inquiries are triaged by a **Supervisor Agent** that dynamically delegates sub-tasks to parallel specialist agents (`AirData`, `Forecaster`, `HealthGuardian`, `IndoorSpecialist`, `RoutePlanner`, `ImpactAnalyst`, `CommunityAgent`) via a multi-threaded pool, aggregating results into a unified, source-cited response.

---

## 4. How the Solution Works

```mermaid
flowchart TD
    subgraph SENSING ["1. Sensing & Ingestion Layer"]
        OM["Open-Meteo Copernicus CAMS<br/>(Hourly Atmospheric & Weather)"]
        WAQI["WAQI Ground Monitoring Stations<br/>(Government Sensors)"]
        ESP["ESP32 Microcontroller Nodes<br/>(PMS5003, MH-Z19B, DHT22)"]
        SIM["Telemetry Simulation Daemon<br/>(iot/simulator.py)"]
    end

    subgraph DETERMINISTIC ["2. Deterministic & ML Analytics Engine"]
        CPCB["CPCB AQI Engine<br/>(Piecewise Linear Sub-Index)"]
        ML["HistGradientBoosting 72h Forecaster<br/>(scikit-learn Regressors)"]
        ANOM["Spike & Smog Detector<br/>(IsolationForest + Z-Score)"]
        CLUST["Hotspot Analyzer<br/>(DBSCAN Spatial Clustering)"]
        MASS["Indoor Mass-Balance Model<br/>(Infiltration & CADR Sizing)"]
        OSRM["OSRM Route Exposure Engine<br/>(Spatial Inhalation Integral)"]
        ALERT["Alerts Engine<br/>(J1–J15 Dynamic Rules)"]
    end

    subgraph AGENTIC ["3. Multi-Agent AI & Grounded RAG"]
        SUP["Supervisor Agent<br/>(Intent Classification & Routing)"]
        SPEC["Specialist Agents (Parallel ThreadPool)<br/>Air • Health • Indoor • Route • Impact"]
        BM25["Curated BM25 RAG Engine<br/>(CPCB, WHO 2021, GRAP, Health Protocols)"]
        LLM["Dual-Provider LLM with Circuit Breaker<br/>(Gemini 2.5 Flash ⇄ Groq ⇄ Offline)"]
    end

    subgraph PRESENTATION ["4. User & Municipal Interface"]
        VITE["React 18 + Vite PWA Application<br/>(Interactive Leaflet, Recharts)"]
        VOICE["Multilingual Speech Engine<br/>(Voice-in / Voice-out: EN, HI, KN)"]
        ADMIN["RWA & Municipal Admin Portal<br/>(Verification Queue, Smart City Feed)"]
    end

    OM --> CPCB & ML
    WAQI --> CPCB
    ESP & SIM --> MASS
    CPCB --> ALERT
    ML --> ALERT
    
    CPCB & ML & MASS & OSRM --> SPEC
    SUP --> SPEC
    SPEC --> BM25
    SPEC --> LLM
    LLM --> VITE
    ALERT --> VITE
    VITE --> VOICE
    VITE --> ADMIN
```

### End-to-End Operational Pipeline:
1. **Telemetry & Geolocation**: The client obtains latitude/longitude via browser geolocation or IP fallback. The backend pulls Copernicus Atmosphere Monitoring Service (CAMS) multi-pollutant levels and local weather parameters from Open-Meteo, supplemented by WAQI ground stations.
2. **Deterministic Processing**: The CPCB engine computes official sub-indices and assigns one of 6 national color bands. The ML forecaster generates a 72-hour trajectory with upper/lower confidence bounds.
3. **Agent Delegation**: When a user queries the system (e.g., *"Can 6-year-old Meera practice football outside this evening?"*):
   - The Supervisor identifies the relevant domain and triggers the `HealthGuardian` and `Forecaster` tools.
   - The tools look up Meera's profile (age 6, mild asthma) in the SQLite database and retrieve the forecast for 17:00–19:00.
   - The RAG engine retrieves WHO 2021 particulate guidelines and CPCB pediatric exertion limits.
   - The LLM synthesizes a safe alternative (e.g., advising indoor activity or shifting outdoor time to 14:00 when ambient solar mixing reduces ground-level $PM_{2.5}$).
4. **Edge IoT & Closed-Loop Action**: If indoor ESP32 sensors detect $PM_{2.5} > 60\,\mu\text{g/m}^3$ or $CO_2 > 1000\,\text{ppm}$, the system signals the smart device API to automate purifier speeds or triggers alert J10 for timed window ventilation.

---

## 5. Assumptions Made

1. **CPCB Breakpoint Standard**: AQI calculations assume Central Pollution Control Board (India) breakpoints for $PM_{2.5}, PM_{10}, NO_2, SO_2, CO, \text{and } O_3$. Where local regulatory breakpoints differ, the sub-index calculations can be remapped in `airdata.py`.
2. **Cigarette Exposure Equivalence**: Based on widely cited peer-reviewed atmospheric epidemiological literature ($22\,\mu\text{g/m}^3 \text{ of sustained } PM_{2.5} \approx 1\text{ cigarette equivalent/day}$).
3. **Indoor Aeration & Infiltration**: The indoor mass-balance model assumes typical residential single-zone infiltration rates ($0.5–1.2\text{ ACH}$ depending on window/door sealing quality) and linear HEPA filtration efficiency.
4. **Geolocation Resolution**: Default atmospheric datasets from Open-Meteo CAMS operate on a $\sim 10\times 10\text{ km}$ spatial grid. Neighborhood-level variation is interpolated using WAQI ground stations and localized citizen IoT nodes.
5. **Database Portability**: Built on SQLite with WAL (Write-Ahead Logging) mode and connection pooling for zero-configuration, self-contained deployment, with zero external database dependencies required during local evaluation.

---

## 6. Evaluation Focus Areas

### A. Code Quality
- **Modular Architecture**: Clean separation of concerns between presentation (`frontend/src/`), REST routing (`app/main.py`), core domain logic (`app/services/`), and embedded knowledge (`app/kb/`).
- **Pythonic Standards & Type Safety**: Strict adherence to PEP 8, configured type checking via `pyrightconfig.json`, comprehensive docstrings, and Pydantic v2 schemas for all request/response models.
- **Maintainability**: Clean dependency inversion—service functions accept decoupled primitives and dictionaries, enabling individual units (`forecaster.py`, `airdata.py`, `alerts.py`) to be tested or swapped independently.

### B. Security
- **Zero Client-Side Key Exposure**: API keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `WAQI_TOKEN`) are strictly confined to `backend/.env` and parsed server-side. No credentials or secrets are ever exposed to the client bundle.
- **SQL Injection Prevention**: SQLite interactions across `app/db.py` use parameterized queries exclusively (`?` placeholders with parameter tuples), eliminating injection vulnerabilities.
- **Circuit Breakers & Graceful Degradation**: External API calls use strict connection timeouts (5.0s connect, 25.0s read). If an LLM provider encounters auth errors or rate limits, a 15-minute cool-down breaker trips automatically, failing over to backup providers without crash loops.
- **File Upload & Path Sanitization**: Image uploads for citizen reports are sanitized with UUIDs and validated for MIME types (`image/jpeg`, `image/png`, `image/webp`), preventing path traversal attacks.

### C. Efficiency
- **Lightweight REST LLM Client**: Built entirely on native HTTPX requests (`app/services/llm.py`) without bloated third-party AI SDKs, cutting memory footprint and cold-start latencies.
- **Fast, Dependency-Free In-Memory RAG**: The knowledge-retrieval engine implements BM25 token-frequency scoring directly in Python, delivering sub-millisecond retrieval without requiring external vector databases or heavyweight embedding models.
- **Low-Latency ML Inference**: Uses scikit-learn's histogram-based gradient boosting (`HistGradientBoostingRegressor`), offering order-of-magnitude faster inference and training than legacy tree ensembles.
- **Intelligent Cache Warming**: Pre-warms atmospheric forecasts and local training datasets asynchronously on startup, ensuring initial user page loads render immediately.

### D. Testing & Validation
- **190 automated tests** (172 backend + 18 frontend), **87% backend line coverage**. Every run uses a temporary database and cache, simulated air data and no AI calls, so tests are fast (~15 s), repeatable and never touch your real data or keys.
  ```bash
  # backend (from the project root, with backend\.venv active)
  pytest --cov=backend/app --cov-report=term-missing
  # frontend
  cd frontend && npm test
  ```
- **What is covered** (`backend/tests/`):
  - `test_cpcb_aqi.py`, `test_airdata.py`: CPCB breakpoints, sub-indices, 24 h / 8 h averaging (an ozone spike does not decide the AQI alone).
  - `test_predictions.py`, `test_forecaster.py`: forecast reports honest metrics against a baseline, back-test present, valid AQI bands, non-overlapping clean windows, anomaly detection.
  - `test_family.py`, `test_risk.py`: misspelled conditions ("Astama"), zero outdoor hours, child-with-asthma risk, full 14-day exposure history, add/remove member (404 when already removed).
  - `test_news.py`: only weather/air headlines kept ("Sensex heats up" rejected), local-first ranking, duplicates removed.
  - `test_geocode.py`: nearest same-name town chosen (Harohalli, Ramanagara vs Mysuru), alternatives offered.
  - `test_emergency.py`: 112/108 and danger signs always present, hospital list parsing and offline message.
  - `test_ai_fallback.py`: pages answer instantly without the AI and receive the AI version later; tutor uses live weather.
  - `test_endpoints.py`, `test_api.py`: every main GET/POST endpoint, chat, offline route comparison, photo report + verification.
  - `test_llm.py`, `test_ai_features.py`: the Groq client (text, JSON, tool calling, vision, bad key, rate limit) and every AI feature with a fake model, including the offline fallback.
  - `test_live_data.py`, `test_network_services.py`: parsing of Open-Meteo, the AQI grid, WAQI stations, IP location, place search, routing and news feeds with a fake internet.
  - `test_endpoints_actions.py`: settings, location detect (bad input rejected, coarse-location privacy), habits, devices, campaigns, admin roles, CSV exports.
  - `test_security.py`, `test_accessibility.py`, `test_efficiency.py`, `test_indoor.py`, `test_impact.py`, `test_alerts.py`, `test_agents.py`, `test_routes.py`.
- **Frontend** (Vitest + Testing Library): `src/api.test.js` (AQI bands, helpers, API error messages) and `src/components/ui.test.jsx` (AQI pill text label, AI/offline tag, error box announced to screen readers with retry).
- **Continuous Integration (CI)**: Automated GitHub Actions pipeline (`.github/workflows/ci.yml`) runs Ruff linting and the full test suite with coverage reporting on every commit.
- **Simulated Demonstration Mode (`FORCE_SIMULATED=1`)**: Complete deterministic offline simulation engine enabling full functionality without internet or external API keys.
- **Live Health Diagnostics**: The `/api/health/ai` endpoint provides real-time visibility into provider connectivity, model availability, and circuit-breaker status.

### E. Accessibility
- **Multilingual Support**: Real-time natural language synthesis and responses in English, Hindi (हिन्दी), and Kannada (ಕನ್ನಡ), with support for Tamil, Telugu, Marathi, and Bengali.
- **Voice-Enabled Interface**: Integrated speech-to-text input and natural text-to-speech audio playback for users with visual impairments or limited literacy.
- **Visual Contrast & Colorblind Ergonomics**: All 6 CPCB AQI bands combine distinct hex colors with redundant textual severity labels (*Good*, *Moderate*, *Severe*) and icon markers, ensuring complete clarity for colorblind users.
- **Progressive Web App (PWA)**: Built with `vite-plugin-pwa` for responsive, touch-friendly mobile layouts, offline view caching, and keyboard focus accessibility.

### F. Problem Statement Alignment
- Built specifically around the socio-economic and clinical realities of severe winter smog: protecting vulnerable demographics, timing safe outdoor windows, managing indoor HEPA filtration, avoiding high-exposure transit corridors, and empowering local communities with verified citizen reporting.

---

## 7. Key Capabilities Deep-Dive

### 1. Atmospheric Monitoring & CPCB Calculation
- **Multi-Pollutant Aggregation**: Ingests hourly atmospheric levels ($PM_{2.5}$, $PM_{10}$, $NO_2$, $SO_2$, $CO$, $O_3$, and surface weather) via Open-Meteo European Copernicus Atmosphere Monitoring Service (CAMS) and WAQI ground-truth stations.
- **National Air Quality Index (NAQI) Compliance**: Implements the official Central Pollution Control Board (CPCB) piecewise linear breakpoint algorithm.
- **Biometric Cigarette Equivalence**: Converts cumulative toxic particulate intake into intuitive health units ($22\,\mu\text{g/m}^3\text{ of } PM_{2.5} \approx 1\text{ cigarette inhaled/day}$).

### 2. Predictive Machine Learning & Anomaly Detection
- **72-Hour Gradient-Boosted Forecaster**: Employs scikit-learn's `HistGradientBoostingRegressor` trained on rolling 90-day multi-feature sets (lagged concentrations, planetary boundary layer height, wind vectors, temperature, and relative humidity).
- **Spike & Smog Episode Detection**: `IsolationForest` combined with rolling 7-day Z-scores detects sudden localized particulate spikes and smog episode probability.
- **Spatial Hotspot Clustering**: Uses `DBSCAN` over geolocated citizen reports to flag acute localized open-burning and industrial emission clusters.

### 3. Multi-Agent GenAI Orchestration
- **Hierarchical Agent Pipeline**: Supervisor router dispatches queries concurrently across specialized agents (`AirData`, `Forecaster`, `HealthGuardian`, `IndoorSpecialist`, `RoutePlanner`, `ImpactAnalyst`, `CommunityAgent`) via `ThreadPoolExecutor`.
- **Multi-Provider Resilience**: Primary Google Gemini 2.5 Flash with automatic failover to Groq Cloud LLMs and 15-minute circuit breakers.
- **Grounded RAG**: BM25 ranker indexing curated scientific and governmental policy documents in `backend/app/kb/*.md` (CPCB standards, WHO 2021 air quality thresholds, GRAP, clinical respiratory protection protocols).

### 4. Family Vulnerability & Health Protection
- **Personalized Vulnerability Profiling**: Profiles individual family members (pediatric, elderly, asthmatic/cardiac patients, daily outdoor workers, students).
- **Exposure Dose Integration**: Computes daily cumulative toxic dose:
  $$\text{Dose} = \sum (\text{AQI}_t \times \text{Vulnerability Weight} \times \text{Duration}_t)$$
- **Automated Protection Plans**: Daily personalized protection schedules, N95 mask requirements, outdoor exercise blackout windows, and medication checklist reminders.

### 5. Smart Indoor Air Physics & Purifier Sizing
- **Single-Zone Mass-Balance Model**: Tracks indoor particulate accumulation as a dynamic differential equation between outdoor penetration, natural infiltration, surface deposition, and mechanical filtration.
- **CADR Purifier Sizing Engine**: Calculates exact Clean Air Delivery Rate (CADR in $m^3/h$) required for specific room dimensions:
  $$\text{CADR} = \frac{\text{Volume} \times \text{ACH}}{60}$$
- **Window Aeration Scheduler**: Predicts cleanest diurnal atmospheric windows to safely ventilate indoor spaces without letting in particulate-heavy ambient smog.

### 6. Clean Route Finder & Multimodal Commute Planning
- **Exposure-Minimizing Routing**: Integrates OpenStreetMap and OSRM to compute alternative navigation paths for driving, cycling, walking, and public transit.
- **Spatial Exposure Metric**: Integrates pollution levels along the geographic route polygon ($\int \text{AQI}(s) \, ds$) to calculate total particulate intake.
- **Carbon Accounting**: Calculates real-time carbon footprints across 8 transit modes (EV, petrol vehicle, carpool, bus, metro, bicycle, walking).

### 7. Environmental Impact & Behavioral Gamification
- **What-If Lifestyle Simulator**: Evaluates annual $CO_2$ and particulate reduction potential across lifestyle switches (work-from-home days, active transit, renewable cooking, domestic energy conservation).
- **Transparent Green Ledger**: SQLite-backed audit trail logging verified citizen climate actions, awarding points, habit streaks, badges, and exportable monthly impact certificates (PDF).

### 8. Citizen Science, Computer Vision & Municipal Administration
- **Citizen Environmental Reporting**: Residents report incidents (crop residue burning, construction dust, industrial emissions, solid waste fires) with GPS coordinates and photographs.
- **Multimodal Vision Verification**: Evaluates uploaded photographs using Gemini/Groq Vision models to classify smoke density, fire presence, and particulate plumes.
- **RWA / Municipal Portal**: Provides report validation queues, hotspot density overlays, downloadable CSV audits, and open `/api/smartcity` JSON feeds.

### 9. Comprehensive Rules Engine (Alerts J1–J15)
- Automated alert triggers monitoring CPCB band shifts, vulnerable member warnings, indoor sensor anomalies, optimal window timing, particulate spikes, and multi-day smog episode forecasts.

---

## 8. Repository Structure

```
breathesmart-ai/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI application & REST endpoint router
│   │   ├── config.py            # Environment validation, paths, & key loading
│   │   ├── db.py                # SQLite schema management & connection pooling
│   │   ├── kb/                  # Curated RAG corpora (CPCB, WHO, GRAP, Health, Indoor)
│   │   └── services/
│   │       ├── agents.py        # Multi-agent orchestrator & tool declarations
│   │       ├── airdata.py       # Open-Meteo & WAQI ingestion, CPCB AQI calculator
│   │       ├── alerts.py        # J1-J15 alert rules engine & notification dispatcher
│   │       ├── forecaster.py    # HistGradientBoosting 72h ML forecaster & anomaly models
│   │       ├── genai.py         # Specialized GenAI routines (plans, coaching, explainers)
│   │       ├── impact.py        # Carbon accounting & What-If simulation engine
│   │       ├── indoor.py        # Mass-balance indoor model & CADR calculation
│   │       ├── iot.py           # ESP32 sensor receiver & device state management
│   │       ├── llm.py           # Dual-provider REST client (Gemini + Groq + Circuit Breaker)
│   │       ├── rag.py           # In-memory BM25 retrieval-augmented generation
│   │       ├── risk.py          # Personalized family vulnerability & dose engine
│   │       ├── routes.py        # OSRM clean route comparison & exposure calculator
│   │       └── vision.py        # Multimodal vision inspection for citizen reports
│   ├── requirements.txt         # Pinned backend dependencies
│   ├── .env.example             # Configuration template
│   └── breathesmart.db          # Zero-setup local SQLite database
├── frontend/
│   ├── src/
│   │   ├── pages/               # React 18 views (Dashboard, Assistant, Map, Predictions, etc.)
│   │   ├── components/          # Modular UI components (Leaflet maps, charts, navigation)
│   │   ├── App.jsx              # Application router & theme provider
│   │   └── main.jsx             # Client entry point
│   ├── package.json             # Frontend dependencies & scripts
│   ├── vite.config.js           # Vite configuration & PWA manifest setup
│   └── tailwind.config.js       # Styling system configuration
├── iot/
│   ├── esp32_air_sensor/        # Arduino/C++ firmware (PMS5003, MH-Z19B, DHT22)
│   └── simulator.py             # Telemetry simulation daemon for live demos
├── pyrightconfig.json           # IDE & Pylance type checker configuration
├── start.bat                    # Windows one-click dual-server launcher
└── start.sh                     # Linux/macOS dual-server launcher
```

---

## 9. Quickstart Guide

### Prerequisites
- **Python**: Version `3.11`
- **Node.js**: Version `18+` (with `npm`)

### 1. Backend Setup

```bash
cd backend

# Create and activate virtual environment
# Windows (PowerShell):
python -m venv .venv
.venv\Scripts\Activate.ps1

# Linux / macOS:
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env     # On Windows: copy .env.example .env
```

Edit `backend/.env` with your API keys:
```env
# Primary LLM Provider (Google Gemini)
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

# Backup LLM Provider (Groq Cloud) - Free at https://console.groq.com/keys
GROQ_API_KEY=gsk_your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-120b
GROQ_VISION_MODEL=meta-llama/llama-4-scout-17b-16e-instruct

# Optional Ground-Station Token - Free at https://aqicn.org/data-platform/token
WAQI_TOKEN=your_waqi_token_here

# Leave empty for automatic geolocation detection
DEFAULT_LAT=
DEFAULT_LON=
DEFAULT_CITY=
FORCE_SIMULATED=0
```

### 2. Frontend Setup

```bash
cd ../frontend
npm install
```

---

## 10. Running the Application

### Option A: One-Click Startup Scripts
- **Windows**: Run `start.bat`
- **Linux / macOS**: Run `chmod +x start.sh && ./start.sh`

### Option B: Manual Startup

**Terminal 1 — Backend (FastAPI on Port 8000):**
```bash
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 — Frontend (Vite on Port 5173):**
```bash
cd frontend
npm run dev
```

Open your browser at **`http://localhost:5173`**.

---

## 11. IoT Telemetry & Hardware Simulation

To simulate streaming room telemetry without physical hardware:

```bash
cd iot
python simulator.py
```
This streams live sensor telemetry ($PM_{2.5}$, $PM_{10}$, $CO_2$, temperature, humidity) across 4 rooms directly to `/api/iot/readings`.

For real hardware, flash `iot/esp32_air_sensor/esp32_air_sensor.ino` onto an ESP32 wired to a Plantower PMS5003, Winsen MH-Z19B, and DHT22 sensor.

---

## 12. REST API Reference

Interactive Swagger documentation is available at **`http://localhost:8000/docs`**.

| Category | Endpoint | Method | Description |
|---|---|---|---|
| **Health** | `/api/health/ai` | `GET` | Reports active LLM provider, circuit breaker state, and model status |
| **Air Quality** | `/api/air/current` | `GET` | Live CPCB AQI, pollutant breakdown, weather, and cigarette equivalence |
| **Air Quality** | `/api/air/history` | `GET` | Historical multi-pollutant records for the current locality |
| **Forecasting** | `/api/forecast` | `GET` | 72-hour gradient-boosted ML forecast, smog probability, & spike analysis |
| **AI Assistant** | `/api/assistant/chat` | `POST` | Multi-agent conversational endpoint with tool calling & RAG citations |
| **Family Care** | `/api/family/members` | `GET`, `POST` | Manage family members and vulnerability profiles |
| **Family Care** | `/api/family/plans` | `GET` | Personalized daily health protection plans per family member |
| **Indoor Air** | `/api/indoor/rooms` | `GET` | Multi-room mass-balance air quality status & indoor/outdoor ratios |
| **Indoor Air** | `/api/indoor/window-plan` | `GET` | Aeration schedule with safest diurnal window ventilation hours |
| **Indoor Air** | `/api/indoor/purifier-size`| `GET` | CADR sizing calculator based on room cubic volume |
| **Routes** | `/api/routes/compare` | `POST` | Compares transit routes by cumulative particulate exposure, time, and $CO_2$ |
| **Impact** | `/api/impact/summary` | `GET` | Verifiable carbon savings, points ledger, and sustainability scores |
| **Impact** | `/api/impact/what-if` | `POST` | Lifestyle intervention simulation model |
| **Impact** | `/api/impact/report.pdf` | `GET` | Generates a downloadable monthly sustainability audit report (PDF) |
| **Community** | `/api/community/reports` | `GET`, `POST` | Citizen pollution reports with multimodal Vision AI verification |
| **IoT** | `/api/iot/readings` | `POST` | Sensor telemetry ingestion endpoint for ESP32 nodes / simulator |
| **Smart City** | `/api/smartcity` | `GET` | Municipal JSON data feed for smart city integrations |

---

## 13. License & Attribution

- **Atmospheric Data**: Copernicus Atmosphere Monitoring Service (CAMS) / Open-Meteo.
- **Geospatial & Routing**: OpenStreetMap contributors & OSRM Engine.
- **Air Quality Standards**: Central Pollution Control Board (CPCB) India & World Health Organization (WHO).
- **License**: MIT License. Built for community resilience and public health empowerment.
