"""E5 personal risk scorer and exposure model."""

from .. import db
from . import airdata

MODES = {
    "child": {
        "label": "Child protection",
        "weight": 1.5,
        "outdoor_limit_aqi": 150,
        "tips": [
            "Move outdoor play to the cleanest window",
            "Keep the inhaler and spacer in the school bag",
            "Prefer indoor PE on Very poor days",
        ],
    },
    "elderly": {
        "label": "Elderly protection",
        "weight": 1.5,
        "outdoor_limit_aqi": 150,
        "tips": [
            "Skip early-morning walks during smog",
            "Keep blood-pressure and heart medicines on schedule",
            "Use a purifier in the bedroom at night",
        ],
    },
    "outdoor_worker": {
        "label": "Outdoor worker",
        "weight": 1.3,
        "outdoor_limit_aqi": 250,
        "tips": [
            "Wear a well-fitted N95 for the whole shift",
            "Take breaks indoors every 2 hours",
            "Drink water often; report breathlessness early",
        ],
    },
    "student": {
        "label": "Student",
        "weight": 1.2,
        "outdoor_limit_aqi": 200,
        "tips": ["Ask for indoor sports periods on Poor days", "Walk on side lanes, not main roads"],
    },
    "commuter": {
        "label": "Commuter",
        "weight": 1.1,
        "outdoor_limit_aqi": 250,
        "tips": [
            "Use the low-exposure route",
            "Keep car windows up with recirculation on in traffic",
            "Shift travel by 30–60 min out of the peak",
        ],
    },
    "adult": {"label": "Adult", "weight": 1.0, "outdoor_limit_aqi": 300, "tips": ["Limit strenuous outdoor exercise"]},
}
CONDITION_WEIGHT = {
    "asthma": 1.6,
    "copd": 1.8,
    "heart": 1.6,
    "hypertension": 1.25,
    "diabetes": 1.15,
    "pregnancy": 1.4,
    "allergy": 1.2,
    "none": 1.0,
}
# Ways people actually type conditions (spelling slips, other words) -> the condition they mean
CONDITION_WORDS = {
    "asthma": r"asth|astam|astma|asma|wheez|inhaler",
    "copd": r"copd|bronchit|emphysem|lung",
    "heart": r"heart|cardi|angina|bypass",
    "hypertension": r"hypertens|blood ?pressure|\bbp\b",
    "diabetes": r"diabet|sugar",
    "pregnancy": r"pregnan",
    "allergy": r"allerg|sinus|rhinit",
}
# The demo family the app starts with, so the page can mark them as samples
SAMPLE_MEMBERS = {
    ("Anita", "Office, Connaught Place"),
    ("Rahul", "Site supervisor, Okhla"),
    ("Meera", "Modern School, Barakhamba"),
    ("Kamala", "Home"),
}


def conditions_of(text: str) -> list:
    """Air-relevant conditions found in free text ('Astama', 'BP' and 'lungs' are understood)."""
    import re

    t = (text or "").lower()
    return [k for k, pat in CONDITION_WORDS.items() if re.search(pat, t)]


def member_risk(m: dict, aqi: float, day_aqi: float | None = None, peak_aqi: float | None = None) -> dict:
    """Risk for one person.

    aqi      : air right now (decides "is it OK to go out now")
    day_aqi  : average daytime AQI forecast for today (decides today's dose)
    peak_aqi : worst hour expected today
    """
    mode = MODES.get(m.get("mode") or "adult", MODES["adult"])
    found = conditions_of(m.get("conditions"))
    cw = max([CONDITION_WEIGHT[c] for c in found] or [1.0])
    raw_hours = m.get("outdoor_hours")
    hours = float(raw_hours) if raw_hours not in (None, "") else 1.0
    exp_aqi = day_aqi if day_aqi is not None else aqi
    dose = exp_aqi * hours  # AQI-hours: how much polluted air they will breathe today
    sensitive = mode["weight"] >= 1.5 or cw > 1.0
    score = min(100, round((exp_aqi / 5) * mode["weight"] * cw * (0.6 + min(hours, 8) / 10)))
    level = "low" if score < 30 else "moderate" if score < 55 else "high" if score < 80 else "very high"
    limit = min(mode["outdoor_limit_aqi"], 100 if found else mode["outdoor_limit_aqi"])
    safe_outdoor = aqi <= limit
    if aqi > 200 or (sensitive and aqi > 100):
        mask = "N95/FFP2 outdoors"
    elif aqi > 100 or (sensitive and aqi > 60):
        mask = "Mask on busy roads" if not sensitive else "N95 on busy roads and long trips"
    else:
        mask = "Not needed"
    why = [
        f"Air {'today' if day_aqi is not None else 'now'}: AQI {round(exp_aqi)}",
        f"{mode['label']} ×{mode['weight']}",
    ]
    if found:
        why.append(f"{', '.join(found)} ×{cw}")
    why.append(f"{hours:g} h outdoors")
    tips = list(mode["tips"])
    if "asthma" in found and not any("inhaler" in t for t in tips):
        tips.insert(0, "Keep the reliever inhaler (and spacer) with them all day")
    return {
        "member_id": m.get("id"),
        "name": m["name"],
        "mode": m.get("mode"),
        "mode_label": mode["label"],
        "score": score,
        "level": level,
        "dose_today": round(dose),
        "outdoor_ok": safe_outdoor,
        "outdoor_limit_aqi": limit,
        "mask": mask,
        "tips": tips,
        "conditions_found": found,
        "why": why,
        "sample": (m.get("name"), m.get("school_or_work")) in SAMPLE_MEMBERS,
        "factors": {
            "aqi_now": aqi,
            "aqi_today": round(exp_aqi),
            "peak_today": peak_aqi,
            "vulnerability_weight": mode["weight"],
            "condition_weight": cw,
            "outdoor_hours": hours,
        },
        "formula": "score = today's AQI/5 × vulnerability × condition × (0.6 + hours/10), capped at 100",
    }


def _today(lat: float, lon: float) -> tuple:
    """Average and worst daytime (7:00-20:00) AQI for today, from the hourly data + forecast."""
    import pandas as pd

    try:
        df, _ = airdata.get_series(lat, lon)
        t = df.set_index("time")["aqi"]
        day = pd.Timestamp.now().normalize()
        today = t[(t.index >= day + pd.Timedelta(hours=7)) & (t.index <= day + pd.Timedelta(hours=20))].dropna()
        if len(today):
            return round(float(today.mean())), int(today.max())
    except Exception:
        pass
    return None, None


def family_risk(lat: float, lon: float) -> dict:
    """Risk score, reasons and advice for every family member at today's air."""
    cur = airdata.now(lat, lon)
    aqi = cur["aqi"] or 0
    day_aqi, peak = _today(lat, lon)
    members = db.rows("SELECT * FROM members ORDER BY id")
    return {
        "aqi": aqi,
        "band": cur["band"],
        "today_aqi": day_aqi,
        "today_peak": peak,
        "members": [member_risk(m, aqi, day_aqi, peak) | {"member": m} for m in members],
    }
