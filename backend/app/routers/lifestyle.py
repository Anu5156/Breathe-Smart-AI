"""Low-emission routines, habits, trips, carpool, impact and challenges."""

import random
import re
from datetime import date, timedelta

from fastapi import APIRouter, Body, HTTPException

from .. import db
from ..core import add_points, loc, profile
from ..services import airdata, genai, impact, routes

router = APIRouter()

# key: (label, points, kg CO2 avoided per check-in)
HABITS = {
    "metro_or_bus": ("Took metro or bus", 20, 1.8),
    "walk_cycle": ("Walked or cycled a short trip", 15, 0.8),
    "no_burning": ("Stopped or reported burning", 25, 0.5),
    "mask_outdoors": ("Wore N95 outdoors", 5, 0),
    "lights_off": ("Switched off standby power", 5, 0.15),
    "segregate_waste": ("Segregated waste", 10, 0.4),
    "wfh": ("Worked from home on a smog day", 30, 4.0),
    "carpool": ("Carpooled", 20, 1.5),
    "induction": ("Cooked on induction / with lid", 5, 0.2),
}

BADGES = [
    ("first_steps", "First steps", "Log your first green action", lambda s: s["actions"] >= 1),
    ("week_streak", "7-day streak", "Any habit 7 days in a row", lambda s: s["best_streak"] >= 7),
    ("carbon_10", "10 kg saved", "Avoid 10 kg CO₂", lambda s: s["co2"] >= 10),
    ("carbon_100", "100 kg saved", "Avoid 100 kg CO₂", lambda s: s["co2"] >= 100),
    ("reporter", "Air watcher", "Get a report verified", lambda s: s["verified"] >= 1),
    ("transit", "Transit regular", "10 metro or bus check-ins", lambda s: s["transit"] >= 10),
    ("points_500", "500 points", "Earn 500 green points", lambda s: s["points"] >= 500),
    ("planter", "Tree planter", "Join a plantation drive", lambda s: s["planted"] >= 1),
]

CARPOOL_DEMO_NEIGHBOURS = ["Priya S.", "Arjun M.", "Fatima K.", "Rohan T.", "Neha G.", "Vikram P."]
COORDS = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


@router.post("/api/planner/daily")
def planner(body: dict = Body(default={})) -> dict:
    """Pollution-aware, low-emission routine for the next day."""
    return genai.daily_plan(*loc(), body)


def _streak(days: set[str], today: date) -> int:
    d = today if today.isoformat() in days else today - timedelta(days=1)
    streak = 0
    while d.isoformat() in days:
        streak += 1
        d -= timedelta(days=1)
    return streak


@router.get("/api/habits")
def habits() -> list[dict]:
    """Each habit with today's check-in, streak and last 7 days."""
    today = date.today()
    out = []
    for key, (label, pts, co2) in HABITS.items():
        days = {r["day"] for r in db.rows("SELECT day FROM checkins WHERE habit=?", (key,))}
        out.append(
            {
                "key": key,
                "label": label,
                "points": pts,
                "co2_kg": co2,
                "done_today": today.isoformat() in days,
                "streak": _streak(days, today),
                "week": [(today - timedelta(days=i)).isoformat() in days for i in range(6, -1, -1)],
            }
        )
    return out


@router.post("/api/habits/{key}")
def checkin(key: str) -> list[dict]:
    """Check in a habit for today, or undo today's check-in."""
    if key not in HABITS:
        raise HTTPException(404, "Unknown habit")
    label, pts, co2 = HABITS[key]
    today = date.today().isoformat()
    if db.one("SELECT 1 x FROM checkins WHERE habit=? AND day=?", (key, today)):
        db.execute("DELETE FROM checkins WHERE habit=? AND day=?", (key, today))
        add_points(f"Undo: {label}", -pts, -co2)
    else:
        db.execute("INSERT INTO checkins(habit, day) VALUES(?,?)", (key, today))
        add_points(label, pts, co2)
    return habits()


def _point(p: dict | str) -> dict:
    """A place from a {lat, lon} object, typed coordinates, or a name to search for."""
    if isinstance(p, dict) and "lat" in p:
        return {"lat": float(p["lat"]), "lon": float(p["lon"]), "name": p.get("name")}
    m = COORDS.match(str(p))
    if m:
        return {"lat": float(m.group(1)), "lon": float(m.group(2))}
    g = routes.geocode(str(p), near=loc())
    if not g:
        raise HTTPException(404, f"Could not find '{p}'. Try a nearby landmark or click on the map.")
    return g


@router.post("/api/routes/compare")
def compare_routes(body: dict = Body(...)) -> dict:
    """Road routes ranked by pollution exposure, with time and CO2, plus the places that were matched."""
    a, b = _point(body["from"]), _point(body["to"])
    res = routes.compare(a, b, body.get("mode", "petrol_car"), *loc())
    return res | {"from": a, "to": b}


@router.post("/api/trips")
def log_trip(body: dict = Body(...)) -> dict:
    """Log a trip; a cleaner mode than the usual one earns points."""
    aqi = airdata.current(*loc())["aqi"]
    baseline = body.get("baseline_mode", "petrol_car")
    t = impact.trip(float(body["km"]), body["mode"], baseline, aqi)
    db.execute(
        "INSERT INTO trips(mode, km, baseline_mode, co2_kg, co2_saved_kg, exposure, created_at) VALUES(?,?,?,?,?,?,?)",
        (t["mode"], t["km"], baseline, t["co2_kg"], t["co2_saved_kg"], t["exposure_aqi_hours"], db.now()),
    )
    if t["co2_saved_kg"] > 0:
        add_points(f"Clean trip by {t['mode']}", int(10 + t["co2_saved_kg"] * 5), t["co2_saved_kg"])
    return t


@router.get("/api/trips")
def trips() -> dict:
    """Recent trips and km per mode."""
    rows = db.rows("SELECT * FROM trips ORDER BY created_at DESC LIMIT 50")
    share: dict[str, float] = {}
    for r in rows:
        share[r["mode"]] = share.get(r["mode"], 0) + r["km"]
    return {"trips": rows, "mode_share_km": share}


@router.get("/api/carpool")
def carpool() -> list[dict]:
    """Route-overlap matching with neighbours (demo data, fixed seed)."""
    me = db.one("SELECT * FROM members WHERE relation='self'") or {"commute_km": 12}
    km = me["commute_km"] or 12
    rnd = random.Random(3)
    out = []
    for i, name in enumerate(CARPOOL_DEMO_NEIGHBOURS):
        overlap = round(rnd.uniform(0.35, 0.95), 2)
        detour = round(rnd.uniform(0.3, 3.5), 1)
        out.append(
            {
                "name": name,
                "overlap": overlap,
                "detour_km": detour,
                "leaves": f"0{8 + i % 2}:{rnd.choice(['00', '15', '30', '45'])}",
                "co2_saved_week_kg": round(km * 2 * 5 * impact.EF_KM["petrol_car"] * overlap / 2, 1),
                "score": round(overlap * 100 - detour * 8),
            }
        )
    return sorted(out, key=lambda x: -x["score"])


@router.get("/api/impact/footprint")
def footprint() -> dict:
    """Yearly CO2 footprint from the lifestyle profile."""
    return impact.footprint(profile())


@router.post("/api/impact/whatif")
def what_if(body: dict = Body(...)) -> dict:
    """CO2 and exposure saved by lifestyle changes, optionally explained by the AI."""
    res = impact.what_if(profile(), body)
    if body.get("explain"):
        res["ai"] = genai.explain_impact(res, body)
    return res


def _count(sql: str) -> int:
    return db.one(sql)["n"]


def _stats() -> dict:
    totals = db.one("SELECT COALESCE(SUM(points),0) p, COALESCE(SUM(co2_kg),0) c, COUNT(*) n FROM ledger")
    return {
        "points": totals["p"],
        "co2": round(totals["c"], 1),
        "actions": totals["n"],
        "best_streak": max(h["streak"] for h in habits()),
        "verified": _count("SELECT COUNT(*) n FROM reports WHERE status='verified'"),
        "transit": _count("SELECT COUNT(*) n FROM checkins WHERE habit='metro_or_bus'"),
        "planted": _count("SELECT COUNT(*) n FROM ledger WHERE action LIKE 'Joined%plantation%'"),
    }


@router.get("/api/impact/summary")
def impact_summary() -> dict:
    """Points, CO2 saved, green score, badges, family scores and the ledger."""
    s = _stats()
    month_co2 = db.one("SELECT COALESCE(SUM(co2_kg),0) c FROM ledger WHERE created_at >= date('now','-30 day')")["c"]
    checkin_days = _count("SELECT COUNT(*) n FROM checkins WHERE day >= date('now','-30 day')")
    gs = impact.green_score(
        checkin_days, len(HABITS), month_co2, s["verified"], float(profile().get("car_km_per_week", 0))
    )
    fam = [
        {
            "name": m["name"],
            "points": db.one("SELECT COALESCE(SUM(points),0) p FROM ledger WHERE who=?", (m["name"],))["p"],
        }
        for m in db.rows("SELECT name FROM members")
    ]
    weekly = db.rows(
        "SELECT strftime('%Y-%W', created_at) wk, SUM(co2_kg) co2, SUM(points) pts FROM ledger "
        "GROUP BY wk ORDER BY wk DESC LIMIT 8"
    )[::-1]
    trip_totals = db.one("SELECT COALESCE(SUM(co2_saved_kg),0) s, COALESCE(SUM(km),0) km FROM trips")
    return {
        "stats": s,
        "green_score": gs,
        "family_score": round(sum(f["points"] for f in fam) / max(len(fam), 1)),
        "family": sorted(fam, key=lambda f: -f["points"]),
        "badges": [{"key": k, "name": n, "rule": d, "earned": bool(rule(s))} for k, n, d, rule in BADGES],
        "weekly": weekly,
        "trips_co2_saved": round(trip_totals["s"], 1),
        "trips_km": round(trip_totals["km"], 1),
        "ledger": db.rows("SELECT * FROM ledger ORDER BY created_at DESC LIMIT 15"),
        "equivalents": {
            "trees": round(s["co2"] / impact.TREE_KG_PER_YEAR, 1),
            "car_km": round(s["co2"] / impact.EF_KM["petrol_car"]),
        },
    }


@router.get("/api/challenges")
def challenges() -> list[dict]:
    """Weekly and monthly challenges with progress."""
    transit = _count("SELECT COUNT(*) n FROM checkins WHERE habit='metro_or_bus' AND day >= date('now','-7 day')")
    waste = _count("SELECT COUNT(*) n FROM checkins WHERE habit='segregate_waste' AND day >= date('now','-7 day')")
    burn = _count("SELECT COUNT(*) n FROM checkins WHERE habit='no_burning' AND day >= date('now','-30 day')")
    car_free = _count(
        "SELECT COUNT(*) n FROM checkins WHERE habit IN ('wfh','carpool','walk_cycle') AND day >= date('now','-30 day')"
    )
    return [
        {
            "title": "Transit week",
            "period": "Weekly",
            "goal": 5,
            "progress": transit,
            "reward": 100,
            "unit": "metro/bus days",
        },
        {
            "title": "Zero-waste week",
            "period": "Weekly",
            "goal": 7,
            "progress": waste,
            "reward": 80,
            "unit": "days segregating",
        },
        {
            "title": "No-burning guardian",
            "period": "Monthly",
            "goal": 10,
            "progress": burn,
            "reward": 150,
            "unit": "fires stopped/reported",
        },
        {
            "title": "Clean-air month",
            "period": "Monthly",
            "goal": 12,
            "progress": car_free,
            "reward": 200,
            "unit": "car-free actions",
        },
    ]
