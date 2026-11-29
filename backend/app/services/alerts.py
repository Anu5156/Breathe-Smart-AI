"""Alert rule engine (J1-J15). Each rule: condition on computed state -> alert. Messages by LLM when available."""

from datetime import datetime

from .. import db
from . import airdata, forecaster, genai, indoor, iot, risk

RULES = [
    ("J1", "Real-time AQI alert", "AQI crosses into Poor or worse"),
    ("J2", "Severe smog", "AQI above 400"),
    ("J3", "PM2.5 warning", "PM2.5 above your threshold"),
    ("J4", "Weather alert", "Calm wind (< 7 km/h) and low mixing height forecast"),
    ("J5", "Family safety", "A family member's risk is high or very high"),
    ("J6", "Outdoor activity warning", "Planned outdoor slot has a poor forecast"),
    ("J7", "Spike alert", "Anomaly detector flags a spike"),
    ("J8", "School activity", "School hours forecast is Very poor or worse"),
    ("J9", "Outdoor worker", "Shift break and mask reminder"),
    ("J10", "Smart ventilation", "A clean ventilation window is coming"),
    ("J11", "Daily summary", "Morning digest"),
    ("J12", "Weekly report", "Sunday environmental report"),
    ("J13", "Location-specific", "Saved place is in a hotspot"),
    ("J14", "Predictive smog warning", "Smog-episode probability high in next 48 h"),
    ("J15", "Emergency guidance", "Severe+ conditions"),
]


def evaluate(lat: float, lon: float, use_llm: bool = False) -> dict:
    """Check the J1-J15 alert rules for a location; optionally let the AI word the messages."""
    cur = airdata.current(lat, lon)
    fc = forecaster.forecast(lat, lon)
    an = forecaster.anomalies(lat, lon)
    prefs = db.get_setting("alert_prefs", {"pm25_threshold": 90, "enabled": [r[0] for r in RULES]})
    aqi = cur["aqi"] or 0
    pm25 = next((p["value"] for p in cur["pollutants"] if p["key"] == "pm2_5"), 0)
    alerts = []

    def add(code: str, sev: str, title: str, body: str, audience: str = "Family", facts: dict | None = None) -> None:
        if code not in prefs.get("enabled", []):
            return
        if use_llm and facts is not None:
            body = genai.alert_text(title, facts) or body
        alerts.append(
            {
                "code": code,
                "severity": sev,
                "title": title,
                "body": body,
                "audience": audience,
                "time": datetime.now().isoformat(timespec="minutes"),
            }
        )

    if aqi > 200:
        add("J1", "warning", f"Air is {cur['band']['name']} (AQI {aqi})", cur["band"]["health"], facts={"aqi": aqi})
    if aqi > 400:
        add("J2", "critical", "Severe smog now", "Stay indoors, purifiers on high, N95 if going out.")
        add("J15", "critical", "Emergency guidance active", "Open the emergency checklist in AI Assistant.")
    if pm25 > prefs.get("pm25_threshold", 90):
        add("J3", "warning", f"PM2.5 at {pm25} µg/m³", f"Above your limit of {prefs.get('pm25_threshold', 90)}.")
    nxt = fc["hourly"][:12]
    calm = [h for h in nxt if (h["aqi"] or 0) > 200]
    w = cur["weather"]
    if (w["wind_kmh"] or 99) < 7:
        add("J4", "info", "Calm air will trap pollution", f"Wind {w['wind_kmh']} km/h; expect build-up tonight.")
    for m in risk.family_risk(lat, lon)["members"]:
        if m["level"] in ("high", "very high"):
            add("J5", "warning", f"{m['name']}: {m['level']} risk", f"{m['mode_label']}. Mask: {m['mask']}.", m["name"])
    if calm:
        add("J6", "info", "Skip outdoor plans at peak", f"{len(calm)} of the next 12 hours are Poor or worse.")
    if an["spike_now"]:
        add("J7", "warning", "Sudden pollution spike", "A local source may be nearby. Close windows.")
    school = [h for h in fc["hourly"][:36] if 7 <= int(h["time"][11:13]) <= 14 and (h["aqi"] or 0) > 300]
    if school:
        add(
            "J8", "warning", "School hours look Very poor", "Ask school for indoor activities; inhaler in bag.", "Meera"
        )
    if aqi > 150:
        add("J9", "info", "Shift reminder", "Indoor break every 2 hours, fresh N95.", "Rahul")
    st = iot.latest(lat, lon)
    avg_in = sum(r["pm25"] for r in st["rooms"]) / len(st["rooms"])
    best = indoor.window_plan(fc["hourly"], avg_in)["best_hour"]
    add("J10", "good", f"Ventilate at {best['time'][11:16]}", f"Outdoor PM2.5 drops to ~{best['outdoor_pm25']}.")
    add("J11", "info", "Daily summary ready", f"Today {fc['daily'][0]['band']} (avg AQI {fc['daily'][0]['aqi']}).")
    if datetime.now().weekday() == 6:
        add("J12", "info", "Weekly report", "Your weekly impact report is ready in Green Impact.")
    hot = db.one("SELECT COUNT(*) n FROM reports WHERE status='verified'")["n"]
    if hot >= 3:
        add("J13", "info", "Hotspot near Home", f"{hot} verified reports around your saved places.")
    if fc["smog"]["level"] != "low":
        when = fc["smog"]["very_poor"]["most_likely_start"]
        add(
            "J14",
            "warning",
            "Smog episode likely",
            f"Probability {int(fc['smog']['very_poor']['probability'] * 100)}% "
            f"of 3+ hours Very poor from {str(when)[5:16]}.",
        )
    return {
        "alerts": alerts,
        "rules": [
            {"code": c, "name": n, "condition": d, "enabled": c in prefs.get("enabled", [])} for c, n, d in RULES
        ],
        "prefs": prefs,
    }
