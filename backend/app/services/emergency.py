"""Smog emergency help: level-based steps, family-specific warnings, danger signs and nearby hospitals.

Fast by design: the checklist uses the quick current reading (no 92-day download, no AI call),
and hospitals come from OpenStreetMap (Overpass API, free, no key) in a separate request.
"""

import math
import time

import httpx

from .. import db
from . import airdata, rag

UA = {"User-Agent": "BreatheSmartAI/1.0 (student hackathon project)"}
OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

LEVELS = [
    (
        401,
        "severe",
        "Severe smog: emergency steps are on",
        [
            "Stay indoors; cancel all outdoor exercise, walks and play",
            "Close windows and doors; seal gaps with a wet towel",
            "Run the purifier on high in one room and keep the family together there",
            "Wear an N95 if anyone must go out; keep trips short",
            "Work and study from home if you can",
            "No incense, candles, mosquito coils or frying without the kitchen fan",
        ],
    ),
    (
        301,
        "very_poor",
        "Very poor air: be ready",
        [
            "Move outdoor activity to the cleanest hours, or indoors",
            "Keep windows closed during the morning and evening peaks",
            "Run purifiers in bedrooms; check filters",
            "Carry an N95 when going out",
            "Keep inhalers and regular medicines within reach",
        ],
    ),
    (
        0,
        "ready",
        "Prepare before the smog arrives",
        [
            "Stock a week of regular medicines and a spare inhaler with spacer",
            "Keep 2–3 N95 masks per person at home",
            "Keep spare purifier filters",
            "Save the nearest hospital and the numbers below in your phone",
        ],
    ),
]

DANGER_SIGNS = [
    "Severe breathlessness, or cannot speak a full sentence",
    "Chest pain or tightness",
    "Blue or grey lips or fingertips",
    "Confusion, unusual drowsiness or fainting",
    "Asthma inhaler not helping, or needed more often than every 4 hours",
    "A child breathing very fast, or the skin pulling in between the ribs",
]

CONTACTS = [
    {"label": "Emergency (police, fire, ambulance)", "number": "112"},
    {"label": "Ambulance", "number": "108"},
]

WATCH = {  # condition -> what to watch for and what to do
    "asthma": "Keep the reliever inhaler and spacer on them; if it is needed more than every 4 hours, see a doctor "
    "today.",
    "copd": "Watch for more breathlessness or mucus colour change; follow the action plan and call the doctor early.",
    "heart": "Chest pain, unusual tiredness or swelling are warning signs; avoid exertion and do not skip medicines.",
    "hypertension": "Keep medicines on schedule and avoid heavy exertion outdoors.",
    "pregnancy": "Stay in the cleanest room; get help quickly for breathlessness or dizziness.",
    "diabetes": "Keep regular meals and medicines; smog stress can upset sugar levels.",
    "allergy": "Keep antihistamines ready; rinse eyes and nose after coming indoors.",
}
MODE_WATCH = {
    "child": "Children breathe faster: keep them indoors and watch for fast breathing or coughing at night.",
    "elderly": "Older adults: no early-morning walks; check on them for breathlessness or confusion.",
    "outdoor_worker": "Outdoor work: N95 for the whole shift and indoor breaks every 2 hours.",
}


def guidance(lat: float, lon: float) -> dict:
    """Emergency numbers, danger signs and actions for today's AQI."""
    now = airdata.now(lat, lon)
    aqi = int(now.get("aqi") or 0)
    lvl, title, steps = next((k, t, s) for floor, k, t, s in LEVELS if aqi >= floor)
    family = []
    for m in db.rows("SELECT * FROM members ORDER BY id"):
        cond = (m.get("conditions") or "").lower()
        notes = [w for k, w in WATCH.items() if k in cond]
        if m.get("mode") in MODE_WATCH:
            notes.append(MODE_WATCH[m["mode"]])
        if notes:
            family.append(
                {
                    "name": m["name"],
                    "relation": m.get("relation"),
                    "conditions": m.get("conditions") or "",
                    "notes": notes,
                }
            )
    return {
        "aqi": aqi,
        "band": now.get("band"),
        "level": lvl,
        "active": lvl == "severe",
        "title": title,
        "steps": steps,
        "family": family,
        "danger_signs": DANGER_SIGNS,
        "contacts": CONTACTS,
        "simulated": now.get("simulated", False),
        "sources": rag.search("severe smog emergency stay indoors symptoms help", k=2),
    }


def _km(a: float, b: float, c: float, d: float) -> float:
    r = 6371
    p1, p2 = math.radians(a), math.radians(c)
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(x))


_hcache: dict = {}


def hospitals(lat: float, lon: float, radius_m: int = 8000, limit: int = 8) -> dict:
    """Nearest hospitals and clinics from OpenStreetMap (Overpass), cached."""
    key = (round(lat, 2), round(lon, 2))
    hit = _hcache.get(key)
    if hit and time.time() - hit[0] < 24 * 3600:
        return hit[1]
    q = (
        f"[out:json][timeout:15];("
        f'node["amenity"~"hospital|clinic"](around:{radius_m},{lat},{lon});'
        f'way["amenity"~"hospital|clinic"](around:{radius_m},{lat},{lon});'
        f'node["healthcare"="hospital"](around:{radius_m},{lat},{lon});'
        f");out center tags 60;"
    )
    els, err = None, "No map service reachable"
    for url in OVERPASS:
        try:
            r = httpx.post(url, data={"data": q}, headers=UA, timeout=18)
            r.raise_for_status()
            els = r.json().get("elements", [])
            break
        except Exception as e:
            err = f"{type(e).__name__}"
    if els is None:
        return {
            "items": [],
            "error": f"Could not reach OpenStreetMap ({err}). Search 'hospital near me' in Google Maps.",
            "maps": f"https://www.google.com/maps/search/hospital/@{lat},{lon},14z",
        }
    seen, out = set(), []
    for e in els:
        t = e.get("tags", {})
        name = t.get("name") or t.get("name:en")
        la = e.get("lat") or (e.get("center") or {}).get("lat")
        lo = e.get("lon") or (e.get("center") or {}).get("lon")
        if not name or la is None or name.lower() in seen:
            continue
        seen.add(name.lower())
        kind = "Hospital" if t.get("amenity") == "hospital" or t.get("healthcare") == "hospital" else "Clinic"
        out.append(
            {
                "name": name,
                "kind": kind,
                "km": round(_km(lat, lon, la, lo), 1),
                "lat": la,
                "lon": lo,
                "emergency": t.get("emergency") == "yes",
                "phone": t.get("phone") or t.get("contact:phone") or t.get("emergency:phone"),
                "address": ", ".join(x for x in (t.get("addr:street"), t.get("addr:city")) if x) or None,
                "directions": f"https://www.google.com/maps/dir/?api=1&destination={la},{lo}",
            }
        )
    # hospitals with an emergency department first, then nearest
    out.sort(key=lambda h: (h["kind"] != "Hospital", not h["emergency"], h["km"]))
    hosp = sorted(out[:limit], key=lambda h: (h["kind"] != "Hospital", h["km"]))
    res = {
        "items": hosp,
        "radius_km": radius_m / 1000,
        "source": "OpenStreetMap",
        "maps": f"https://www.google.com/maps/search/hospital/@{lat},{lon},14z",
    }
    if hosp:
        _hcache[key] = (time.time(), res)
    return res
