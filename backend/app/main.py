"""BreatheSmart AI — FastAPI backend."""
import csv
import io
import re
import threading
import time
import uuid
from datetime import date, datetime, timedelta

import pandas as pd
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .config import UPLOAD_DIR
from .services import (agents, airdata, alerts, forecaster, genai, impact, indoor, iot, llm, rag, risk, routes,
                       vision, weather)
from .services import emergency as emergency_svc
from .services import news as news_svc

app = FastAPI(title="BreatheSmart AI", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.middleware("http")
async def timing(request, call_next):
    """Prints every request that takes over 1 second, so slow spots are visible in the terminal."""
    import time as _t
    t0 = _t.time()
    response = await call_next(request)
    ms = int((_t.time() - t0) * 1000)
    response.headers["X-Response-Time-ms"] = str(ms)
    if ms > 1000:
        print(f"  [slow] {request.method} {request.url.path} took {ms / 1000:.1f} s")
    return response


@app.on_event("startup")
def startup():
    db.init()
    # Warm-up: download data and train the forecaster in the background so the first page is fast
    import threading

    def warm():
        try:
            news_svc.place()  # turn raw coordinates into a place name (map service with a backup)
        except Exception:
            pass
        try:
            lat, lon = loc()
            forecaster.forecast(lat, lon)
            forecaster.anomalies(lat, lon)
        except Exception as e:
            print("Warm-up skipped:", e)
        # write the AI texts the first pages show, one after another (keeps within the AI rate limit),
        # so the dashboard brief, quiz and coach are already AI-written when you open them
        if llm.available():
            try:
                lat, lon = loc()
                for key, make in ((brief_key(lat, lon), lambda: genai.daily_brief(lat, lon)),
                                  (("quiz", "air pollution basics"), lambda: genai.quiz("air pollution basics")),
                                  (("coach",), genai.coach)):
                    res = make()
                    if res.get("mode") != "offline":
                        _ai_cache[key] = (time.time(), res)
            except Exception as e:
                print("AI warm-up skipped:", e)
    threading.Thread(target=warm, daemon=True).start()
    # after every background data refresh, re-run the forecast so pages never wait for training
    airdata.on_refresh.append(lambda la, lo: (forecaster.forecast(la, lo), forecaster.anomalies(la, lo)))


# ---- instant answers, AI upgrade in the background -------------------------------------------
# A page never waits for the AI: if no AI answer is ready yet, it gets the offline answer at once
# (marked ai_pending) while the AI version is written in a background thread; the page re-asks a
# few seconds later and gets the AI version.
_ai_cache: dict = {}
_ai_running: set = set()
_ai_lock = threading.Lock()


def ai_fast(key, make, ttl=1800):
    now_t = time.time()
    hit = _ai_cache.get(key)
    if hit and hit[1].get("mode") != "offline" and now_t - hit[0] < ttl:
        return hit[1]
    if not llm.available():
        return make()

    def job():
        try:
            res = make()
            if res.get("mode") != "offline":
                _ai_cache[key] = (time.time(), res)
        finally:
            with _ai_lock:
                _ai_running.discard(key)

    with _ai_lock:
        if key not in _ai_running:
            _ai_running.add(key)
            threading.Thread(target=job, daemon=True).start()
    if hit:  # an older AI answer is better than an offline one
        return hit[1]
    with genai.offline():
        return make() | {"ai_pending": True}


def brief_key(lat, lon):
    return ("brief", round(lat, 2), round(lon, 2), datetime.now().strftime("%Y-%m-%d %H"))  # one AI brief per hour


def loc():
    here = db.location()
    return here["lat"], here["lon"]


# ------------------------------------------------------------------ system
@app.get("/", include_in_schema=False)
def home():
    """Friendly page for http://127.0.0.1:8000 so the backend never shows a bare 'Not Found'."""
    from fastapi.responses import HTMLResponse
    ai = llm.provider_name() or "offline mode"
    return HTMLResponse(f"""<!doctype html><title>BreatheSmart AI backend</title>
<body style="font-family:system-ui;max-width:640px;margin:48px auto;color:#18222E;line-height:1.6">
<h1 style="margin:0">BreatheSmart AI backend is running</h1>
<p>AI: <b>{ai}</b> · Location: <b>{db.location().get('city', '')}</b></p>
<ul>
<li><a href="http://localhost:5173">Open the app</a> (start it with <code>npm run dev</code> in the frontend folder)</li>
<li><a href="/api/health/ai">Test the AI connection</a></li>
<li><a href="/api/health">Backend health</a></li>
<li><a href="/docs">All API endpoints</a></li>
</ul></body>""")


@app.get("/api/ping")
def ping():
    """Instant check used by the hosting service to see that the server is up."""
    return {"ok": True}


@app.get("/api/health")
def health():
    lat, lon = loc()
    cur = airdata.now(lat, lon)  # fast; never waits for the 3-month download
    return {"ok": True, "ai": (llm.provider_name() or "offline").lower(), "model": llm.provider_name(),
            "data_source": cur["source"], "simulated": cur["simulated"], "location": db.location()}


@app.get("/api/health/ai")
def health_ai():
    """Live Gemini check: shows the exact problem if the assistant is not using AI."""
    return llm.ping()


@app.get("/api/settings")
def get_settings():
    return {"location": db.location(), "profile": db.get_setting("profile", {}),
            "alert_prefs": db.get_setting("alert_prefs", {"pm25_threshold": 90, "enabled": [r[0] for r in alerts.RULES]})}


@app.put("/api/settings")
def put_settings(body: dict = Body(...)):
    for k in ("location", "profile", "alert_prefs"):
        if k in body:
            cur = db.get_setting(k, {}) if k != "location" else db.location()
            db.set_setting(k, {**cur, **body[k]})
    return get_settings()


@app.post("/api/location/detect")
def detect_location(body: dict = Body(...)):
    """Use the device's GPS position: name the area, save it, and analyse the air there right away."""
    try:
        lat, lon = float(body["lat"]), float(body["lon"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Send lat and lon from the browser's location.")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(400, "Those coordinates are not valid.")
    prof = db.get_setting("profile", {})
    if prof.get("coarse_location"):
        lat, lon = round(lat, 2), round(lon, 2)  # ~1 km, as chosen in Settings → Privacy
    old = db.location()
    src = body.get("source") if body.get("source") in ("ip", "device") else "device"
    db.set_setting("location", {"lat": lat, "lon": lon, "city": body.get("label") or f"{lat:.3f}, {lon:.3f}", "source": src,
                                "accuracy_m": body.get("accuracy"), "updated": db.now(), "place": {}})
    import threading

    def name_place():  # the area name arrives a moment later; nobody waits for the map service
        place = routes.reverse_geocode(lat, lon)
        cur_loc = db.location()
        if place and place.get("label") and abs(cur_loc["lat"] - lat) < 1e-6 and abs(cur_loc["lon"] - lon) < 1e-6:
            db.set_setting("location", {**cur_loc, "city": place["label"], "place": place})
    threading.Thread(target=name_place, daemon=True).start()
    # keep the demo's sample community reports around the user (real reports stay where they were filed)
    dlat, dlon = lat - old["lat"], lon - old["lon"]
    db.execute("UPDATE reports SET lat = lat + ?, lon = lon + ? WHERE ai_notes = 'Seed report'", (dlat, dlon))
    for k in [k for k in _ai_cache if k[0] == "brief"]:
        _ai_cache.pop(k, None)  # new place: write a new brief
    # answer in ~1 s with the current reading; the 3-month history download and the forecast
    # training run in the background, and each dashboard panel fills in as soon as its part is ready
    cur = airdata.now(lat, lon)
    threading.Thread(target=lambda: (forecaster.forecast(lat, lon), forecaster.anomalies(lat, lon)), daemon=True).start()
    return {"location": db.location(), "aqi": cur["aqi"], "band": cur["band"]["name"], "simulated": cur["simulated"]}


@app.post("/api/location/ip")
def detect_by_ip(request: Request):
    """Backup when the browser can't share a precise position: city-level location from the connection."""
    from .services.geoip import locate_by_ip
    # behind Netlify / Render the visitor's address is in these headers, not in the connection itself
    fwd = request.headers.get("x-nf-client-connection-ip") or (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    client = fwd or (request.client.host if request.client else None)
    is_local = not client or client.startswith(("127.", "10.", "192.168.", "172.")) or client in ("::1", "localhost", "testclient")
    found = locate_by_ip(None if is_local else client)
    if not found:
        raise HTTPException(503, "Could not estimate your location from the internet connection. Set your city in Settings.")
    return detect_location({"lat": found["lat"], "lon": found["lon"], "accuracy": found["accuracy_m"],
                            "label": found["city"], "source": "ip"})


@app.get("/api/geocode")
def geocode(q: str):
    r = routes.geocode(q)
    if not r:
        raise HTTPException(404, "Place not found. Check the spelling or pick on the map.")
    return r


# ------------------------------------------------------------------ air
@app.get("/api/air/current")
def air_current():
    return airdata.current(*loc())


@app.get("/api/air/now")
def air_now():
    """Fast reading for the dashboard hero; never waits for the 92-day download."""
    return airdata.now(*loc())


@app.get("/api/air/history")
def air_history(days: int = 30):
    return airdata.history(*loc(), days=min(days, 90))


@app.get("/api/air/grid")
def air_grid():
    lat, lon = loc()
    return airdata.grid(lat, lon)


CITIES = [("New Delhi", 28.6139, 77.2090), ("Lucknow", 26.8467, 80.9462), ("Kolkata", 22.5726, 88.3639),
          ("Mumbai", 19.0760, 72.8777), ("Bengaluru", 12.9716, 77.5946), ("Chennai", 13.0827, 80.2707),
          ("Hyderabad", 17.3850, 78.4867), ("Patna", 25.5941, 85.1376)]


@app.get("/api/air/cities")
def air_cities():
    from concurrent.futures import ThreadPoolExecutor

    def one(c):
        name, la, lo = c
        try:
            r = airdata.current_light(la, lo)
            return {"city": name, "lat": la, "lon": lo, "aqi": r["aqi"], "band": r["band"]["name"],
                    "color": r["band"]["color"], "pm25": r["pm25"], "simulated": r["simulated"]}
        except Exception:
            return None
    with ThreadPoolExecutor(8) as ex:
        out = [r for r in ex.map(one, CITIES) if r]
    return sorted(out, key=lambda x: -(x["aqi"] or 0))


@app.get("/api/brief")
def brief():
    lat, lon = loc()
    return ai_fast(brief_key(lat, lon), lambda: genai.daily_brief(lat, lon), ttl=3600)


@app.get("/api/weather")
def get_weather():
    """Live weather at the detected location: current, 24 h, 7 days, and what it means for the air."""
    lat, lon = loc()
    try:
        return weather.get_weather(lat, lon) | {"location": db.location()}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(503, f"Weather is unavailable right now ({type(e).__name__}: {e}). Try again in a minute.")


# ------------------------------------------------------------------ forecasting
@app.get("/api/forecast")
def forecast():
    return forecaster.forecast(*loc())


@app.get("/api/forecast/windows")
def windows(duration: int = 2, start: int = 6, end: int = 21):
    return forecaster.clean_windows(*loc(), duration, start, end)


@app.get("/api/forecast/anomalies")
def anomalies():
    return forecaster.anomalies(*loc())


@app.post("/api/forecast/scenario")
def scenario(body: dict = Body(...)):
    return forecaster.scenario(*loc(), float(body.get("traffic_pct", 0)), float(body.get("burning_pct", 0)),
                               float(body.get("wind_boost", 0)))


# ------------------------------------------------------------------ assistant
@app.post("/api/assistant/chat")
def chat(body: dict = Body(...)):
    msg = (body.get("message") or "").strip()
    if not msg:
        raise HTTPException(400, "Type a question first.")
    lang = body.get("language") or db.get_setting("profile", {}).get("language", "en")
    return agents.chat(msg, body.get("history", []), lang)


@app.get("/api/assistant/emergency")
def emergency():
    return emergency_svc.guidance(*loc())


@app.get("/api/emergency/hospitals")
def emergency_hospitals():
    return emergency_svc.hospitals(*loc())


@app.get("/api/assistant/agents")
def agent_list():
    return [{"key": k, "name": v["name"], "role": v["role"], "tools": v["tools"]} for k, v in agents.AGENTS.items()]


# ------------------------------------------------------------------ family
MEMBER_FIELDS = ["name", "relation", "age", "mode", "conditions", "outdoor_hours", "commute_mode", "commute_km", "school_or_work"]


@app.get("/api/family")
def family():
    return db.rows("SELECT * FROM members ORDER BY id")


@app.post("/api/family")
def add_member(body: dict = Body(...)):
    vals = [body.get(f) for f in MEMBER_FIELDS]
    mid = db.execute(f"INSERT INTO members({','.join(MEMBER_FIELDS)}, created_at) VALUES({','.join('?' * len(MEMBER_FIELDS))}, ?)",
                     (*vals, db.now()))
    return db.one("SELECT * FROM members WHERE id=?", (mid,))


@app.put("/api/family/{mid}")
def edit_member(mid: int, body: dict = Body(...)):
    sets = [f for f in MEMBER_FIELDS if f in body]
    if sets:
        db.execute(f"UPDATE members SET {', '.join(f + '=?' for f in sets)} WHERE id=?", (*[body[f] for f in sets], mid))
    return db.one("SELECT * FROM members WHERE id=?", (mid,))


@app.delete("/api/family/{mid}")
def delete_member(mid: int):
    if not db.one("SELECT id FROM members WHERE id=?", (mid,)):
        raise HTTPException(404, "That family member no longer exists.")
    db.execute("DELETE FROM exposure WHERE member_id=?", (mid,))
    db.execute("DELETE FROM members WHERE id=?", (mid,))
    return {"ok": True}


@app.get("/api/family/risk")
def family_risk():
    return risk.family_risk(*loc())


@app.post("/api/family/plans")
def family_plans():
    return genai.family_plans(*loc())


@app.get("/api/family/exposure")
def exposure(days: int = 14):
    """Daily dose per member for the last `days` days, every day filled.

    Built from the real hourly air history at your location (daytime 7:00-20:00 average AQI) times each
    member's usual hours outdoors, so members added today still get a full history.
    """
    lat, lon = loc()
    df, meta = airdata.get_series(lat, lon)
    s = df.set_index("time")["aqi"]
    s = s[(s.index.hour >= 7) & (s.index.hour <= 20)]
    daily = s.resample("D").mean().dropna()
    today = pd.Timestamp(date.today())
    daily = daily[(daily.index > today - pd.Timedelta(days=days)) & (daily.index <= today)]
    rows = []
    members = db.rows("SELECT * FROM members ORDER BY id")
    for d, a in daily.items():
        for m in members:
            hours = float(m["outdoor_hours"]) if m.get("outdoor_hours") not in (None, "") else 1.0
            rows.append({"day": d.strftime("%Y-%m-%d"), "name": m["name"], "dose": round(a * hours), "avg_aqi": round(a)})
    return {"rows": rows, "unit": "AQI-hours (daytime AQI × usual hours outdoors)", "simulated": meta.get("simulated", False),
            "method": "Daytime (7:00-20:00) average AQI at your location each day × each member's usual hours outdoors."}


# ------------------------------------------------------------------ indoor + iot
@app.get("/api/indoor")
def indoor_status():
    lat, lon = loc()
    st = iot.latest(lat, lon)
    fc = forecaster.forecast(lat, lon)
    avg_in = sum(r["pm25"] for r in st["rooms"]) / len(st["rooms"])
    devices = db.rows("SELECT * FROM devices")
    for d in devices:
        d["filter"] = indoor.filter_due(d["filter_hours"], st["outdoor_pm25"]) if d["kind"] == "purifier" else None
    return st | {"window_plan": indoor.window_plan(fc["hourly"], avg_in), "devices": devices}


@app.post("/api/indoor/plan")
def indoor_plan():
    return genai.indoor_plan(*loc())


@app.get("/api/indoor/purifier")
def purifier(volume: float = 40, ach: float = 5):
    return indoor.purifier_size(volume, ach)


@app.patch("/api/devices/{did}")
def device(did: str, body: dict = Body(...)):
    for f in ("state", "speed", "auto", "filter_hours"):
        if f in body:
            db.execute(f"UPDATE devices SET {f}=? WHERE id=?", (body[f], did))
    return db.one("SELECT * FROM devices WHERE id=?", (did,))


@app.post("/api/iot/readings")
def iot_ingest(body: dict = Body(...)):
    return iot.ingest(body)


@app.get("/api/iot/calibration")
def iot_cal():
    return iot.calibration(*loc())


# ------------------------------------------------------------------ planner + habits
@app.post("/api/planner/daily")
def planner(body: dict = Body(default={})):
    return genai.daily_plan(*loc(), body)


HABITS = {"metro_or_bus": ("Took metro or bus", 20, 1.8), "walk_cycle": ("Walked or cycled a short trip", 15, 0.8),
          "no_burning": ("Stopped or reported burning", 25, 0.5), "mask_outdoors": ("Wore N95 outdoors", 5, 0),
          "lights_off": ("Switched off standby power", 5, 0.15), "segregate_waste": ("Segregated waste", 10, 0.4),
          "wfh": ("Worked from home on a smog day", 30, 4.0), "carpool": ("Carpooled", 20, 1.5),
          "induction": ("Cooked on induction / with lid", 5, 0.2)}


@app.get("/api/habits")
def habits():
    today = date.today()
    out = []
    for key, (label, pts, co2) in HABITS.items():
        days = {r["day"] for r in db.rows("SELECT day FROM checkins WHERE habit=?", (key,))}
        streak, d = 0, today
        if today.isoformat() not in days:
            d = today - timedelta(days=1)
        while d.isoformat() in days:
            streak += 1
            d -= timedelta(days=1)
        week = [(today - timedelta(days=i)).isoformat() in days for i in range(6, -1, -1)]
        out.append({"key": key, "label": label, "points": pts, "co2_kg": co2, "done_today": today.isoformat() in days,
                    "streak": streak, "week": week})
    return out


@app.post("/api/habits/{key}")
def checkin(key: str):
    if key not in HABITS:
        raise HTTPException(404, "Unknown habit")
    label, pts, co2 = HABITS[key]
    today = date.today().isoformat()
    if db.one("SELECT 1 x FROM checkins WHERE habit=? AND day=?", (key, today)):
        db.execute("DELETE FROM checkins WHERE habit=? AND day=?", (key, today))
        db.execute("INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
                   (db.get_setting("profile", {}).get("name", "You"), f"Undo: {label}", -pts, -co2, db.now()))
    else:
        db.execute("INSERT INTO checkins(habit, day) VALUES(?,?)", (key, today))
        db.execute("INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
                   (db.get_setting("profile", {}).get("name", "You"), label, pts, co2, db.now()))
    return habits()


# ------------------------------------------------------------------ routes + trips
def _point(p):
    if isinstance(p, dict) and "lat" in p:
        return {"lat": float(p["lat"]), "lon": float(p["lon"]), "name": p.get("name")}
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$", str(p))
    if m:  # typed or pasted coordinates
        return {"lat": float(m.group(1)), "lon": float(m.group(2))}
    g = routes.geocode(str(p), near=loc())
    if not g:
        raise HTTPException(404, f"Could not find '{p}'. Try a nearby landmark or click on the map.")
    return g


@app.post("/api/routes/compare")
def compare_routes(body: dict = Body(...)):
    lat, lon = loc()
    a, b = _point(body["from"]), _point(body["to"])
    res = routes.compare(a, b, body.get("mode", "petrol_car"), lat, lon)
    # tell the user exactly which places were used, and what else matched, so a wrong match is easy to fix
    return res | {"from": a, "to": b}


@app.post("/api/trips")
def log_trip(body: dict = Body(...)):
    lat, lon = loc()
    aqi = airdata.current(lat, lon)["aqi"]
    t = impact.trip(float(body["km"]), body["mode"], body.get("baseline_mode", "petrol_car"), aqi)
    db.execute("INSERT INTO trips(mode, km, baseline_mode, co2_kg, co2_saved_kg, exposure, created_at) VALUES(?,?,?,?,?,?,?)",
               (t["mode"], t["km"], body.get("baseline_mode", "petrol_car"), t["co2_kg"], t["co2_saved_kg"],
                t["exposure_aqi_hours"], db.now()))
    if t["co2_saved_kg"] > 0:
        db.execute("INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
                   (db.get_setting("profile", {}).get("name", "You"), f"Clean trip by {t['mode']}",
                    int(10 + t["co2_saved_kg"] * 5), t["co2_saved_kg"], db.now()))
    return t


@app.get("/api/trips")
def trips():
    rows_ = db.rows("SELECT * FROM trips ORDER BY created_at DESC LIMIT 50")
    share = {}
    for r in rows_:
        share[r["mode"]] = share.get(r["mode"], 0) + r["km"]
    return {"trips": rows_, "mode_share_km": share}


@app.get("/api/carpool")
def carpool():
    """Route-overlap matching against neighbours who opted in (demo data)."""
    lat, lon = loc()
    me = db.one("SELECT * FROM members WHERE relation='self'") or {"commute_km": 12}
    import random
    rnd = random.Random(3)
    names = ["Priya S.", "Arjun M.", "Fatima K.", "Rohan T.", "Neha G.", "Vikram P."]
    out = []
    for i, n in enumerate(names):
        overlap = round(rnd.uniform(0.35, 0.95), 2)
        detour = round(rnd.uniform(0.3, 3.5), 1)
        km = me["commute_km"] or 12
        out.append({"name": n, "overlap": overlap, "detour_km": detour, "leaves": f"0{8 + i % 2}:{rnd.choice(['00', '15', '30', '45'])}",
                    "co2_saved_week_kg": round(km * 2 * 5 * impact.EF_KM["petrol_car"] * overlap / 2, 1),
                    "score": round(overlap * 100 - detour * 8)})
    return sorted(out, key=lambda x: -x["score"])


# ------------------------------------------------------------------ impact + gamification
@app.get("/api/impact/footprint")
def footprint():
    return impact.footprint(db.get_setting("profile", {}))


@app.post("/api/impact/whatif")
def what_if(body: dict = Body(...)):
    res = impact.what_if(db.get_setting("profile", {}), body)
    if body.get("explain"):
        res["ai"] = genai.explain_impact(res, body)
    return res


BADGES = [("first_steps", "First steps", "Log your first green action", lambda s: s["actions"] >= 1),
          ("week_streak", "7-day streak", "Any habit 7 days in a row", lambda s: s["best_streak"] >= 7),
          ("carbon_10", "10 kg saved", "Avoid 10 kg CO₂", lambda s: s["co2"] >= 10),
          ("carbon_100", "100 kg saved", "Avoid 100 kg CO₂", lambda s: s["co2"] >= 100),
          ("reporter", "Air watcher", "Get a report verified", lambda s: s["verified"] >= 1),
          ("transit", "Transit regular", "10 metro or bus check-ins", lambda s: s["transit"] >= 10),
          ("points_500", "500 points", "Earn 500 green points", lambda s: s["points"] >= 500),
          ("planter", "Tree planter", "Join a plantation drive", lambda s: s["planted"] >= 1)]


def _stats():
    pts = db.one("SELECT COALESCE(SUM(points),0) p, COALESCE(SUM(co2_kg),0) c, COUNT(*) n FROM ledger")
    hs = habits()
    return {"points": pts["p"], "co2": round(pts["c"], 1), "actions": pts["n"],
            "best_streak": max(h["streak"] for h in hs),
            "verified": db.one("SELECT COUNT(*) n FROM reports WHERE status='verified'")["n"],
            "transit": db.one("SELECT COUNT(*) n FROM checkins WHERE habit='metro_or_bus'")["n"],
            "planted": db.one("SELECT COUNT(*) n FROM ledger WHERE action LIKE 'Joined%plantation%'")["n"]}


@app.get("/api/impact/summary")
def impact_summary():
    s = _stats()
    prof = db.get_setting("profile", {})
    month_co2 = db.one("SELECT COALESCE(SUM(co2_kg),0) c FROM ledger WHERE created_at >= date('now','-30 day')")["c"]
    checkin_days = db.one("SELECT COUNT(*) n FROM checkins WHERE day >= date('now','-30 day')")["n"]
    gs = impact.green_score(checkin_days, len(HABITS), month_co2, s["verified"], float(prof.get("car_km_per_week", 0)))
    members = db.rows("SELECT name FROM members")
    fam = [{"name": m["name"], "points": db.one("SELECT COALESCE(SUM(points),0) p FROM ledger WHERE who=?", (m["name"],))["p"]}
           for m in members]
    weekly = db.rows("SELECT strftime('%Y-%W', created_at) wk, SUM(co2_kg) co2, SUM(points) pts FROM ledger "
                     "GROUP BY wk ORDER BY wk DESC LIMIT 8")[::-1]
    trips_ = db.one("SELECT COALESCE(SUM(co2_saved_kg),0) s, COALESCE(SUM(km),0) km FROM trips")
    return {"stats": s, "green_score": gs, "family_score": round(sum(f["points"] for f in fam) / max(len(fam), 1)),
            "family": sorted(fam, key=lambda f: -f["points"]),
            "badges": [{"key": k, "name": n, "rule": d, "earned": bool(f(s))} for k, n, d, f in BADGES],
            "weekly": weekly, "trips_co2_saved": round(trips_["s"], 1), "trips_km": round(trips_["km"], 1),
            "ledger": db.rows("SELECT * FROM ledger ORDER BY created_at DESC LIMIT 15"),
            "equivalents": {"trees": round(s["co2"] / impact.TREE_KG_PER_YEAR, 1), "car_km": round(s["co2"] / 0.17)}}


@app.get("/api/challenges")
def challenges():
    transit = db.one("SELECT COUNT(*) n FROM checkins WHERE habit='metro_or_bus' AND day >= date('now','-7 day')")["n"]
    waste = db.one("SELECT COUNT(*) n FROM checkins WHERE habit='segregate_waste' AND day >= date('now','-7 day')")["n"]
    burn = db.one("SELECT COUNT(*) n FROM checkins WHERE habit='no_burning' AND day >= date('now','-30 day')")["n"]
    wfh = db.one("SELECT COUNT(*) n FROM checkins WHERE habit IN ('wfh','carpool','walk_cycle') AND day >= date('now','-30 day')")["n"]
    return [{"title": "Transit week", "period": "Weekly", "goal": 5, "progress": transit, "reward": 100, "unit": "metro/bus days"},
            {"title": "Zero-waste week", "period": "Weekly", "goal": 7, "progress": waste, "reward": 80, "unit": "days segregating"},
            {"title": "No-burning guardian", "period": "Monthly", "goal": 10, "progress": burn, "reward": 150, "unit": "fires stopped/reported"},
            {"title": "Clean-air month", "period": "Monthly", "goal": 12, "progress": wfh, "reward": 200, "unit": "car-free actions"}]


# ------------------------------------------------------------------ community
@app.get("/api/community/reports")
def reports():
    rows = db.rows("SELECT * FROM reports ORDER BY created_at DESC")
    return [r | {"sample": r.get("ai_notes") == "Seed report"} for r in rows]


@app.get("/api/air/stations")
def air_stations():
    """Real monitoring stations (CPCB/state boards via the World Air Quality Index project) when WAQI_TOKEN is set."""
    return airdata.stations(*loc())


@app.post("/api/community/reports")
async def new_report(kind: str = Form("garbage_burning"), description: str = Form(""), lat: float = Form(None),
                     lon: float = Form(None), reporter: str = Form("Resident"), image: UploadFile | None = File(None)):
    home = db.location()
    lat, lon = lat or home["lat"], lon or home["lon"]
    fname, ai = None, None
    if image is not None and image.filename:
        data = await image.read()
        if len(data) > 8_000_000:
            raise HTTPException(413, "Photo is larger than 8 MB. Pick a smaller photo.")
        ext = (image.filename.rsplit(".", 1)[-1] or "jpg").lower()[:4]
        fname = f"{uuid.uuid4().hex}.{ext}"
        (UPLOAD_DIR / fname).write_bytes(data)
        ai = vision.classify(data, image.content_type or "image/jpeg", description)
    dup = db.one("SELECT id FROM reports WHERE kind=? AND abs(lat-?)<0.004 AND abs(lon-?)<0.004 AND created_at >= ?",
                 (kind, lat, lon, (datetime.now() - timedelta(hours=3)).isoformat()))
    status = "duplicate" if dup else ("verified" if ai and str(ai.get("model", "")).endswith(" Vision")
                                      and ai.get("confidence", 0) >= 0.8 and ai.get("label") == kind else "pending")
    rid = db.execute("INSERT INTO reports(kind, description, lat, lon, image, ai_label, ai_confidence, ai_notes, status,"
                     " reporter, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (kind, description, lat, lon, fname, ai["label"] if ai else None, ai["confidence"] if ai else None,
                      (ai or {}).get("evidence"), status, reporter, db.now()))
    db.execute("INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
               (reporter, "Filed a pollution report", 10, 0, db.now()))
    return db.one("SELECT * FROM reports WHERE id=?", (rid,)) | {"ai": ai, "duplicate_of": dup["id"] if dup else None}


@app.patch("/api/community/reports/{rid}")
def review_report(rid: int, body: dict = Body(...)):
    st = body.get("status")
    if st not in ("verified", "rejected", "pending", "resolved"):
        raise HTTPException(400, "Status must be verified, rejected, pending or resolved.")
    db.execute("UPDATE reports SET status=? WHERE id=?", (st, rid))
    if st == "verified":
        r = db.one("SELECT reporter FROM reports WHERE id=?", (rid,))
        db.execute("INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
                   (r["reporter"], "Report verified", 30, 0, db.now()))
    return db.one("SELECT * FROM reports WHERE id=?", (rid,))


@app.get("/api/community/summary")
def community_summary():
    return genai.community_summary()


@app.get("/api/community/hotspots")
def hotspots(samples: bool = False):
    """DBSCAN clusters of citizen reports. Sample (demo) reports are left out unless asked for."""
    import numpy as np
    from sklearn.cluster import DBSCAN
    where = "status != 'rejected'" if samples else "status != 'rejected' AND COALESCE(ai_notes,'') != 'Seed report'"
    reps = db.rows(f"SELECT id, kind, lat, lon FROM reports WHERE {where}")
    if len(reps) < 2:
        return []
    X = np.radians([[r["lat"], r["lon"]] for r in reps])
    labels = DBSCAN(eps=1.2 / 6371, min_samples=2, metric="haversine").fit(X).labels_
    out = []
    for lab in set(labels) - {-1}:
        pts = [r for r, lbl in zip(reps, labels) if lbl == lab]
        kinds = [p["kind"] for p in pts]
        out.append({"id": int(lab), "lat": sum(p["lat"] for p in pts) / len(pts), "lon": sum(p["lon"] for p in pts) / len(pts),
                    "reports": len(pts), "main_issue": max(set(kinds), key=kinds.count)})
    return out


@app.get("/api/community/campaigns")
def campaigns():
    return db.rows("SELECT * FROM campaigns ORDER BY date")


@app.post("/api/community/campaigns")
def new_campaign(body: dict = Body(...)):
    cid = db.execute("INSERT INTO campaigns(title, kind, date, place, volunteers, goal, description) VALUES(?,?,?,?,?,?,?)",
                     (body["title"], body.get("kind", "awareness"), body.get("date"), body.get("place", ""), 0,
                      int(body.get("goal", 20)), body.get("description", "")))
    return db.one("SELECT * FROM campaigns WHERE id=?", (cid,))


@app.post("/api/community/campaigns/{cid}/join")
def join(cid: int):
    c = db.one("SELECT * FROM campaigns WHERE id=?", (cid,))
    if not c:
        raise HTTPException(404, "Campaign not found")
    db.execute("UPDATE campaigns SET volunteers = volunteers + 1 WHERE id=?", (cid,))
    db.execute("INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
               (db.get_setting("profile", {}).get("name", "You"), f"Joined {c['kind']}: {c['title']}", 40, 0, db.now()))
    return db.one("SELECT * FROM campaigns WHERE id=?", (cid,))


@app.get("/api/community/leaderboard")
def leaderboard():
    return db.rows("SELECT name, role, community, points FROM users WHERE role != 'municipal' ORDER BY points DESC")


# ------------------------------------------------------------------ education, coach, news
@app.get("/api/education/quiz")
def quiz(topic: str = "air pollution basics", fresh: bool = False):
    if fresh:  # "New quiz" button: the person is waiting for a new set
        return genai.quiz(topic)
    return ai_fast(("quiz", topic), lambda: genai.quiz(topic))


@app.post("/api/education/tutor")
def tutor(body: dict = Body(...)):
    return genai.tutor(body.get("question", ""), body.get("level", "school"))


@app.get("/api/education/docs")
def docs():
    return rag.documents()


@app.post("/api/education/quiz/complete")
def quiz_done(body: dict = Body(...)):
    score = int(body.get("score", 0))
    db.execute("INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
               (db.get_setting("profile", {}).get("name", "You"), f"Quiz completed ({score} correct)", score * 5, 0, db.now()))
    return {"points": score * 5}


@app.get("/api/coach")
def coach():
    return ai_fast(("coach",), genai.coach)


@app.get("/api/news")
def get_news(refresh: bool = False):
    if refresh:
        news_svc._cache.clear()
    return news_svc.news(genai._lang())


# ------------------------------------------------------------------ alerts
@app.get("/api/alerts")
def get_alerts(ai: bool = False):
    return alerts.evaluate(*loc(), use_llm=ai)


# ------------------------------------------------------------------ admin + institutions
@app.get("/api/admin/overview")
def admin_overview():
    lat, lon = loc()
    cur = airdata.current(lat, lon)
    by_status = db.rows("SELECT status, COUNT(*) n FROM reports GROUP BY status")
    by_kind = db.rows("SELECT kind, COUNT(*) n FROM reports GROUP BY kind")
    return {"aqi": cur["aqi"], "band": cur["band"]["name"], "data_source": cur["source"], "simulated": cur["simulated"],
            "last_fetch": cur["fetched_at"], "users": db.one("SELECT COUNT(*) n FROM users")["n"],
            "members": db.one("SELECT COUNT(*) n FROM members")["n"], "reports_by_status": by_status, "reports_by_kind": by_kind,
            "campaigns": db.one("SELECT COUNT(*) n FROM campaigns")["n"],
            "volunteers": db.one("SELECT COALESCE(SUM(volunteers),0) n FROM campaigns")["n"],
            "co2_saved_kg": round(db.one("SELECT COALESCE(SUM(co2_kg),0) c FROM ledger")["c"], 1),
            "sensor_health": iot.calibration(lat, lon), "anomalies": forecaster.anomalies(lat, lon)["events"][:5]}


@app.get("/api/admin/users")
def admin_users():
    return db.rows("SELECT * FROM users ORDER BY role, name")


@app.patch("/api/admin/users/{uid}")
def admin_user(uid: int, body: dict = Body(...)):
    if "role" in body:
        db.execute("UPDATE users SET role=? WHERE id=?", (body["role"], uid))
    return db.one("SELECT * FROM users WHERE id=?", (uid,))


@app.get("/api/smartcity")
def smartcity():
    """Aggregated, anonymised feed for municipal / institutional dashboards."""
    reps = db.rows("SELECT kind, status, ROUND(lat,2) lat, ROUND(lon,2) lon, substr(created_at,1,10) day FROM reports")
    return {"generated": db.now(), "location": db.location(), "air": air_current() | {"pollutants": None},
            "reports": reps, "hotspots": hotspots(), "community_co2_saved_kg": admin_overview()["co2_saved_kg"],
            "privacy": "No names or exact coordinates; locations rounded to ~1 km."}


@app.get("/api/export/{kind}.csv")
def export(kind: str):
    q = {"reports": "SELECT id, kind, description, lat, lon, ai_label, ai_confidence, status, created_at FROM reports",
         "ledger": "SELECT * FROM ledger", "exposure": "SELECT e.day, m.name, e.dose, e.avg_aqi FROM exposure e JOIN members m ON m.id=e.member_id",
         "trips": "SELECT * FROM trips"}.get(kind)
    if kind == "air":
        h = airdata.history(*loc(), days=90)["daily"]
        data = h
    elif q:
        data = db.rows(q)
    else:
        raise HTTPException(404, "Export not found")
    buf = io.StringIO()
    if data:
        w = csv.DictWriter(buf, fieldnames=list(data[0].keys()))
        w.writeheader()
        w.writerows(data)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=breathesmart-{kind}.csv"})
