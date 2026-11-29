"""Structured GenAI features. Each function: gather computed facts -> Gemini JSON -> validated output,
with a deterministic fallback so the app works without a key."""

import json
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from .. import db
from . import airdata, forecaster, impact, indoor, iot, llm, rag, risk

_tl = threading.local()


def _ai() -> bool:
    """AI is used unless this thread asked for the instant offline version (see offline())."""
    return llm.available() and not getattr(_tl, "off", False)


@contextmanager
def offline() -> Iterator[None]:
    """Run a generator without calling the AI: used to answer instantly while the AI version is prepared."""
    _tl.off = True
    try:
        yield
    finally:
        _tl.off = False


SYSTEM = (
    "You are BreatheSmart AI, a clean-air assistant for Indian families. Use ONLY the numbers given in the facts. "
    "Be specific (times, actions), warm and brief. Output valid JSON exactly in the requested shape."
)


def language_name() -> str:
    """Name of the language chosen in Settings (for AI answers)."""
    return llm.LANG_NAMES.get(db.get_setting("profile", {}).get("language", "en"), "English")


_lang = language_name


def _ask(task: str, facts: dict, shape: str, temperature: float = 0.5) -> Any:
    prompt = (
        f"Task: {task}\nWrite all user-facing text in {_lang()}.\n\n"
        f"Facts (JSON):\n{json.dumps(facts, default=str)[:12000]}\n\n"
        f"Return JSON with this shape:\n{shape}"
    )
    return llm.generate(prompt, system=SYSTEM, json_mode=True, temperature=temperature)


def _hhmm(t: str) -> str:
    return str(t)[11:16]


# ------------------------------------------------------------- daily brief (dashboard)
def daily_brief(lat: float, lon: float) -> dict:
    """Short summary of today's air with three actions."""
    cur = airdata.current(lat, lon)
    fc = forecaster.forecast(lat, lon)
    win = forecaster.clean_windows(lat, lon, 2, 6, 21)
    facts = {
        "now": {"aqi": cur["aqi"], "band": cur["band"]["name"], "dominant": cur["dominant"], "weather": cur["weather"]},
        "next_24h": [{"t": _hhmm(h["time"]), "aqi": h["aqi"]} for h in fc["hourly"][:24:3]],
        "days": fc["daily"],
        "smog": fc["smog"],
        "best_windows": win["best"][:2],
        "worst": win["worst"],
    }
    if _ai():
        try:
            r = _ask(
                "Write today's air brief for the family dashboard: why the air is like this (use weather), "
                "and the 3 most important actions.",
                facts,
                '{"headline": str (max 12 words), "why": str (max 35 words), "actions": [str, str, str]}',
            )
            return r | {"mode": llm.last_provider()}
        except llm.LLMUnavailable:
            pass
    w = cur["weather"]
    why = (
        (f"Wind is {w['wind_kmh']} km/h" if w["wind_kmh"] is not None else "Calm air")
        + (f" with a mixing height near {int(w['boundary_layer_m'])} m" if w["boundary_layer_m"] else "")
        + ", so pollution builds up near the ground."
        if (w["wind_kmh"] or 0) < 10
        else "Moderate winds are spreading pollution out."
    )
    b = win["best"][0] if win["best"] else None
    return {
        "headline": f"{cur['band']['name']} air today (AQI {cur['aqi']})",
        "why": why,
        "actions": [
            f"Plan outdoor time {_hhmm(b['start'])}–{int(_hhmm(b['end'])[:2]) + 1:02d}:00 (cleanest)"
            if b
            else "Limit time outdoors",
            "Keep windows closed during peaks; run purifiers in bedrooms",
            "N95 for anyone outdoors for long" if (cur["aqi"] or 0) > 200 else "Masks only for sensitive members",
        ],
        "mode": "offline",
    }


# ------------------------------------------------------------- family guardian
def family_plans(lat: float, lon: float) -> dict:
    """Daily protection plan for each family member."""
    fr = risk.family_risk(lat, lon)
    win = forecaster.clean_windows(lat, lon, 2, 6, 20)
    fc = forecaster.forecast(lat, lon)
    facts = {
        "aqi_now": fr["aqi"],
        "band": fr["band"]["name"],
        "clean_windows": win["best"][:3],
        "worst": win["worst"],
        "forecast_days": fc["daily"],
        "members": [
            {k: m[k] for k in ("name", "mode_label", "score", "level", "outdoor_ok", "mask")}
            | {
                "age": m["member"]["age"],
                "conditions": m["member"]["conditions"],
                "outdoor_hours": m["member"]["outdoor_hours"],
                "commute": m["member"]["commute_mode"],
                "place": m["member"]["school_or_work"],
            }
            for m in fr["members"]
        ],
    }
    kb = rag.search("children elderly asthma outdoor workers masks precautions", k=3)
    facts["guidance"] = [{"id": f"S{i + 1}", "text": k["text"][:500], "source": k["source"]} for i, k in enumerate(kb)]
    if _ai():
        try:
            r = _ask(
                "Create a protection plan for TODAY for each family member, tailored to age, condition, routine and "
                "the "
                "clean windows. Include a safety checklist per member. Cite guidance ids where used.",
                facts,
                '{"family_summary": str, "plans": [{"name": str, "headline": str, "schedule": [{"time": "HH:MM", '
                '"action": str}], "checklist": [str], "why": str}]}',
            )
            return r | {"mode": llm.last_provider(), "risk": fr, "sources": kb}
        except llm.LLMUnavailable:
            pass
    plans = []
    b = win["best"][0] if win["best"] else None
    for m in fr["members"]:
        mem = m["member"]
        sched = []
        if mem["mode"] == "child":
            sched = [
                {
                    "time": "07:15",
                    "action": "School bus; N95 if waiting outdoors over 10 min" if fr["aqi"] > 200 else "School bus",
                },
                {"time": _hhmm(b["start"]) if b else "15:00", "action": "Outdoor play only in this window, max 45 min"},
                {"time": "20:30", "action": "Purifier on in the kids room before sleep"},
            ]
        elif mem["mode"] == "elderly":
            sched = [
                {"time": "06:30", "action": "Indoor stretching instead of the morning walk"},
                {"time": _hhmm(b["start"]) if b else "13:00", "action": "Short walk in the cleanest window"},
                {"time": "21:00", "action": "Take evening medicines; purifier on in the bedroom"},
            ]
        elif mem["mode"] == "outdoor_worker":
            sched = [
                {"time": "08:30", "action": "Start shift with a fresh N95"},
                {"time": "11:00", "action": "Indoor break, water"},
                {"time": "14:00", "action": "Indoor break; swap mask if damp"},
                {"time": "17:00", "action": "Wash face and hands after shift"},
            ]
        else:
            sched = [
                {"time": "08:45", "action": "Commute on the low-exposure route; car on recirculation"},
                {"time": _hhmm(b["start"]) if b else "13:00", "action": "Best time for errands or a walk"},
                {"time": "19:00", "action": "Keep windows shut; cook with the exhaust on"},
            ]
        plans.append(
            {
                "name": mem["name"],
                "headline": f"{m['mode_label']}: {m['level']} risk today ({m['score']}/100)",
                "schedule": sched,
                "checklist": m["tips"] + [f"Mask: {m['mask']}"],
                "why": f"AQI {fr['aqi']} with {mem['outdoor_hours']} h outdoors and condition '{mem['conditions']}'.",
            }
        )
    return {
        "family_summary": f"AQI {fr['aqi']} ({fr['band']['name']}). Plans adjusted per member.",
        "plans": plans,
        "mode": "offline",
        "risk": fr,
        "sources": kb,
    }


# ------------------------------------------------------------- routine planner
def daily_plan(lat: float, lon: float, prefs: dict) -> dict:
    """Pollution-aware, low-emission routine for the next day with impact numbers."""
    fc = forecaster.forecast(lat, lon)
    win = forecaster.clean_windows(lat, lon, int(prefs.get("exercise_minutes", 45)) // 60 or 1, 5, 21)
    prof = db.get_setting("profile", {})
    vehicle = prof.get("vehicle", "petrol_car")
    km = float(prefs.get("commute_km", 12))
    trips = {
        m: impact.trip(km, m, vehicle, fc["hourly"][0]["aqi"])
        for m in ["metro", "bus", "carpool", "two_wheeler", "cycle", vehicle]
    }
    facts = {
        "preferences": prefs,
        "profile": {k: prof.get(k) for k in ("vehicle", "cooking_fuel", "work_from_home_days")},
        "hourly_aqi": [{"t": _hhmm(h["time"]), "aqi": h["aqi"]} for h in fc["hourly"][:24]],
        "clean_windows": win["best"],
        "worst": win["worst"],
        "commute_options": trips,
    }
    if _ai():
        try:
            r = _ask(
                "Build a pollution-aware, low-emission routine for the next day from the preferences. Put exercise in "
                "the "
                "cleanest window, suggest the commute mode and time, indoor air actions, and sustainable habits "
                "(cooking, "
                "energy, waste). For each item add impact numbers from commute_options where relevant.",
                facts,
                '{"summary": str, "items": [{"time": "HH:MM", "title": str, "detail": str, "category": '
                '"health"|"commute"|"indoor"|"sustainability"|"work", "impact": str|null}], '
                '"total_co2_saved_kg": number, "exposure_note": str}',
            )
            return r | {"mode": llm.last_provider(), "facts": {"clean_windows": win["best"], "commute_options": trips}}
        except llm.LLMUnavailable:
            pass
    b = win["best"][0] if win["best"] else {"start": "2000-01-01T15:00", "avg_aqi": 0}
    w = win["worst"][0] if win["worst"] else {"start": "2000-01-01T08:00"}
    mode = "metro" if prefs.get("has_metro", True) else "bus"
    t = trips[mode]
    wfh = (fc["hourly"][0]["aqi"] or 0) > 400
    items = [
        {
            "time": prefs.get("wake", "06:30"),
            "title": "Wake up, check air",
            "detail": "Keep windows shut until the window plan says open.",
            "category": "indoor",
            "impact": None,
        },
        {
            "time": "08:30" if not wfh else "09:00",
            "title": "Work from home" if wfh else f"Commute by {mode}",
            "detail": "Severe air: stay home and avoid the trip."
            if wfh
            else f"Leave after {_hhmm(w['start'])} peak if possible; {t['minutes']} min ride.",
            "category": "commute",
            "impact": f"Saves {trips[vehicle]['co2_kg'] if wfh else t['co2_saved_kg']} kg CO₂ vs car",
        },
        {
            "time": _hhmm(b["start"]),
            "title": prefs.get("exercise", "Walk"),
            "detail": f"Cleanest window (AQI ~{b['avg_aqi']}).",
            "category": "health",
            "impact": "Lowest exposure of the day",
        },
        {
            "time": "13:30",
            "title": "Ventilate home 15 min",
            "detail": "Afternoon mixing gives the cleanest outdoor air.",
            "category": "indoor",
            "impact": None,
        },
        {
            "time": "19:30",
            "title": "Cook with lid + exhaust on",
            "detail": "Pressure-cook; avoid deep frying on smog days.",
            "category": "sustainability",
            "impact": "Cuts kitchen PM2.5 spikes",
        },
        {
            "time": "21:30",
            "title": "Lights and devices off at plug",
            "detail": "Standby loads add up.",
            "category": "sustainability",
            "impact": "~0.2 kWh/day = 0.14 kg CO₂",
        },
    ]
    return {
        "summary": "A routine that keeps you indoors at peaks and moves movement to clean hours.",
        "items": items,
        "total_co2_saved_kg": t["co2_saved_kg"] * 2,
        "exposure_note": f"Exercise moved to AQI ~{b['avg_aqi']} window.",
        "mode": "offline",
        "facts": {"clean_windows": win["best"], "commute_options": trips},
    }


# ------------------------------------------------------------- indoor plan
def indoor_plan(lat: float, lon: float) -> dict:
    """7-day indoor air improvement plan with estimated PM2.5 drops."""
    st = iot.latest(lat, lon)
    fc = forecaster.forecast(lat, lon)
    avg_in = sum(r["pm25"] for r in st["rooms"]) / len(st["rooms"])
    plan = indoor.window_plan(fc["hourly"], avg_in)
    sizes = {r["room"]: indoor.purifier_size(r["volume"]) for r in st["rooms"]}
    est = {
        r["room"]: {
            "now": r["pm25"],
            "with_purifier": round(
                indoor.steady_indoor(st["outdoor_pm25"], r["volume"], 0.6, sizes[r["room"]]["cadr_m3h"]), 1
            ),
        }
        for r in st["rooms"]
    }
    facts = {
        "rooms": st["rooms"],
        "outdoor_pm25": st["outdoor_pm25"],
        "best_ventilation": plan["best_hour"],
        "purifier_sizes": sizes,
        "estimated_effect": est,
        "guidance": [k["text"][:400] for k in rag.search("indoor purifier ventilation cooking dust", 3)],
    }
    if _ai():
        try:
            r = _ask(
                "Make a 7-day indoor air improvement plan for this home. Use the estimated_effect numbers to state "
                "expected PM2.5 drops. Include dust, cooking and humidity tips.",
                facts,
                '{"summary": str, "days": [{"day": str, "focus": str, "actions": [str]}], "expected_result": str}',
            )
            return r | {"mode": llm.last_provider(), "estimates": est}
        except llm.LLMUnavailable:
            pass
    worst = max(st["rooms"], key=lambda r: r["pm25"])
    return {
        "summary": f"{worst['room']} is the most polluted room ({worst['pm25']} µg/m³). Start there.",
        "days": [
            {
                "day": "Day 1",
                "focus": "Seal and purify",
                "actions": ["Close windows at peak hours", f"Run a purifier in the {worst['room']}"],
            },
            {
                "day": "Day 2",
                "focus": "Kitchen",
                "actions": ["Exhaust on for every cooking session", "Lids on pots; pressure-cook"],
            },
            {"day": "Day 3", "focus": "Dust", "actions": ["Wet-mop floors", "Damp-wipe window sills"]},
            {
                "day": "Day 4",
                "focus": "Sources",
                "actions": ["No incense or candles on smog days", "No smoking indoors"],
            },
            {
                "day": "Day 5",
                "focus": "Ventilation timing",
                "actions": [f"Ventilate around {_hhmm(plan['best_hour']['time'])}"],
            },
            {"day": "Day 6", "focus": "Humidity", "actions": ["Keep humidity 30–50%"]},
            {"day": "Day 7", "focus": "Review", "actions": ["Compare this week's indoor readings with last week"]},
        ],
        "expected_result": f"With a correctly sized purifier the {worst['room']} could drop to about "
        f"{est[worst['room']]['with_purifier']} µg/m³.",
        "mode": "offline",
        "estimates": est,
    }


# ------------------------------------------------------------- impact explainer
def explain_impact(result: dict, changes: dict) -> dict:
    """Plain-language explanation of a what-if result."""
    if _ai():
        try:
            r = _ask(
                "Explain this what-if result to a family in plain words: what changes, how much CO2, money and "
                "pollution it saves, and a relatable comparison. Then give the single easiest next step.",
                {"changes": changes, "result": result},
                '{"explanation": str (max 80 words), "comparison": str, "next_step": str}',
            )
            return r | {"mode": llm.last_provider()}
        except llm.LLMUnavailable:
            pass
    return {
        "explanation": f"These changes cut your yearly footprint from {result['before_kg']} to "
        f"{result['after_kg']} kg CO₂ ({result['saved_pct']}% less), avoid {result['car_km_avoided']} car-km "
        f"and save about ₹{result['money_saved_inr']}.",
        "comparison": f"That equals the CO₂ that {result['trees_equivalent']} trees absorb in a year.",
        "next_step": "Start with one WFH day on the worst smog day of the week.",
        "mode": "offline",
    }


# ------------------------------------------------------------- community coordinator
def community_summary() -> dict:
    """Summary of local reports with suggested community actions and a post."""
    reps = db.rows("SELECT kind, description, status, created_at FROM reports ORDER BY created_at DESC LIMIT 40")
    camps = db.rows("SELECT title, date, volunteers, goal FROM campaigns")
    counts = {}
    for r in reps:
        counts[r["kind"]] = counts.get(r["kind"], 0) + 1
    facts = {"report_counts": counts, "recent": reps[:12], "campaigns": camps}
    if _ai():
        try:
            r = _ask(
                "Act as the community coordinator. Summarise this week's pollution reports and write a clean-air "
                "action "
                "plan for the residents' association, with owners and a short message to post in the society group.",
                facts,
                '{"summary": str, "action_plan": [{"action": str, "owner": str, "when": str}], "post": str}',
            )
            return r | {"mode": llm.last_provider(), "counts": counts}
        except llm.LLMUnavailable:
            pass
    top = max(counts, key=counts.get).replace("_", " ") if counts else "none"
    return {
        "summary": f"{len(reps)} reports; most common issue: {top}.",
        "action_plan": [
            {"action": f"Night patrol to stop {top}", "owner": "RWA volunteers", "when": "Daily 8–10 pm"},
            {
                "action": "Ask the contractor to cover sand and sprinkle water",
                "owner": "RWA secretary",
                "when": "This week",
            },
            {"action": "Share verified reports with the municipal ward office", "owner": "Admin", "when": "Friday"},
        ],
        "post": f"Neighbours, {top} is our biggest local smog source this week. "
        "Please report it in BreatheSmart and join the patrol.",
        "mode": "offline",
        "counts": counts,
    }


# ------------------------------------------------------------- education
QUIZ_BANK = [
    {
        "q": "Which PM2.5 level (24-hour) marks the start of 'Severe' in India's AQI?",
        "options": ["60", "120", "250", "500"],
        "answer": 2,
        "why": "CPCB classes 24-hour PM2.5 above 250 µg/m³ as Severe.",
    },
    {
        "q": "What is the WHO 2021 annual guideline for PM2.5?",
        "options": ["5 µg/m³", "15 µg/m³", "40 µg/m³", "60 µg/m³"],
        "answer": 0,
        "why": "WHO lowered the annual PM2.5 guideline to 5 µg/m³ in 2021.",
    },
    {
        "q": "Why is smog usually worst at night and early morning in winter?",
        "options": ["More traffic", "Temperature inversion traps air", "Sunlight makes PM2.5", "Rain"],
        "answer": 1,
        "why": "Cold nights create inversions and a low mixing height that trap pollution near the ground.",
    },
    {
        "q": "Which mask gives real protection against PM2.5 when well fitted?",
        "options": ["Cloth", "Surgical", "N95/FFP2", "Scarf"],
        "answer": 2,
        "why": "Only respirators like N95/FFP2 filter most fine particles, if they seal well.",
    },
    {
        "q": "A purifier for a 40 m³ room at 5 air changes/hour needs a CADR of about:",
        "options": ["50 m³/h", "200 m³/h", "800 m³/h", "2000 m³/h"],
        "answer": 1,
        "why": "CADR = volume × ACH = 40 × 5 = 200 m³/h.",
    },
]


def quiz(topic: str = "air pollution basics", n: int = 5) -> dict:
    """Multiple-choice questions on a topic."""
    if _ai():
        try:
            passages = rag.search(topic, k=4)
            r = _ask(
                f"Create {n} multiple-choice questions for school students on '{topic}' using ONLY these passages.",
                {"passages": [p["text"] for p in passages]},
                '{"questions": [{"q": str, "options": [str, str, str, str], "answer": index 0-3, "why": str}]}',
                0.7,
            )
            return {"questions": r["questions"][:n], "mode": llm.last_provider()}
        except (llm.LLMUnavailable, KeyError):
            pass
    return {"questions": QUIZ_BANK[:n], "mode": "offline"}


def live_context(lat: None = None, lon: None = None) -> dict:
    """What the user is living in right now: place, air and weather. Lets the AI answer "today / here" questions."""
    loc = db.location()
    lat = lat if lat is not None else loc["lat"]
    lon = lon if lon is not None else loc["lon"]
    ctx = {"place": loc.get("city"), "local_time": datetime.now().strftime("%A %d %B %Y, %I:%M %p")}
    try:
        a = airdata.now(lat, lon)
        ctx["air_now"] = {
            "aqi": a["aqi"],
            "band": a["band"]["name"],
            "main_pollutant": a.get("dominant"),
            "pm25": next((p["value"] for p in a["pollutants"] if p["key"] == "pm2_5"), None),
        }
    except Exception:
        pass
    try:
        from . import weather

        ctx["weather"] = weather.snapshot(lat, lon)
    except Exception:
        pass
    return ctx


def tutor(question: str, level: str = "school") -> dict:
    """Answer a learning question using today's live weather and air."""
    passages = rag.search(question, k=3)
    live = live_context()
    if _ai():
        try:
            txt = llm.generate(
                f"Student ({level}) asks: {question}\n\nLIVE DATA for the student's location right now "
                "(use it whenever the question is about today, now, here or this week):\n"
                f"{json.dumps(live, default=str)}\n\n"
                f"Guidance passages: {json.dumps([p['text'] for p in passages])}",
                system=f"You are a friendly pollution and weather tutor with the student's live air and weather data. "
                f"If they ask about current weather or air, answer first with the real numbers from LIVE DATA "
                "(place, temperature, sky, rain chance, wind, AQI) and never say you lack real-time data. "
                "Then explain "
                f"what it means for the air with an everyday analogy, and ask one check-for-understanding question. "
                f"Reply in {_lang()}. Under 170 words.",
            )
            return {"answer": txt, "sources": passages, "live": live, "mode": llm.last_provider()}
        except llm.LLMUnavailable:
            pass
    ans = (
        _live_line(live)
        if re.search(r"weather|today|now|current|rain|temperature|hot|cold|aqi|air", question, re.I)
        else ""
    )
    p = passages[0]["text"] if passages else "Ask about AQI, PM2.5, masks or smog."
    return {
        "answer": (ans + "\n\n" if ans else "") + p[:600] + "\n\n**Check:** can you explain this in your own words?",
        "sources": passages,
        "live": live,
        "mode": "offline",
    }


def _live_line(
    live: dict,
) -> str:
    w, a = (live.get("weather") or {}), live.get("air_now") or {}
    n, t = w.get("now") or {}, w.get("today") or {}
    bits = []
    if n:
        bits.append(
            f"**Right now in {live.get('place') or 'your area'}:** {n.get('sky', '').lower() or 'weather'}, "
            f"{n.get('temp_c')}°C (feels {n.get('feels_like_c')}°C), humidity {n.get('humidity_pct')}%, "
            f"wind {n.get('wind_kmh')} km/h" + (f" from the {n['wind_from']}." if n.get("wind_from") else ".")
        )
    if t:
        bits.append(f"Today: {t.get('min')}–{t.get('max')}°C, {t.get('rain_pct')}% chance of rain.")
    if a:
        bits.append(f"Air: AQI {a.get('aqi')} ({a.get('band')}).")
    return " ".join(bits)


# ------------------------------------------------------------- coach + news
def coach() -> dict:
    """One motivating habit tip based on recent check-ins."""
    days = db.rows("SELECT habit, COUNT(*) n FROM checkins WHERE day >= date('now','-7 day') GROUP BY habit")
    pts = db.one("SELECT COALESCE(SUM(points),0) p FROM ledger")["p"]
    facts = {"habits_last_7_days": days, "total_points": pts}
    if _ai():
        try:
            return _ask(
                "Be a supportive sustainability coach. Review the week and suggest one new habit and one stretch goal.",
                facts,
                '{"review": str, "new_habit": str, "stretch_goal": str}',
            ) | {"mode": llm.last_provider()}
        except llm.LLMUnavailable:
            pass
    best = max(days, key=lambda d: d["n"])["habit"].replace("_", " ") if days else "a first habit"
    return {
        "review": f"Strongest habit this week: {best}.",
        "new_habit": "Carry a cloth bag for every shop visit.",
        "stretch_goal": "Two car-free days next week.",
        "mode": "offline",
    }


def alert_text(code: str, facts: dict) -> str | None:
    """LLM writes the alert body in the user's language; template otherwise."""
    if _ai():
        try:
            return llm.generate(
                f"Write one push notification (max 25 words) for alert '{code}' "
                f"with facts {json.dumps(facts, default=str)}. "
                f"Language: {_lang()}. Include one action.",
                system=SYSTEM,
                temperature=0.3,
            )
        except llm.LLMUnavailable:
            pass
    return None
