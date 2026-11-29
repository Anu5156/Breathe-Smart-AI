"""E8 indoor air model: single-zone mass balance + window rules + purifier sizing.

Steady state indoor PM2.5:  C_in = (P * a * C_out + S/V) / (a + k + CADR/V)
  a = air changes per hour (infiltration/ventilation), P = penetration (0.8),
  k = deposition (0.2 /h), S = indoor source (ug/h), V = volume (m3), CADR in m3/h.
"""
P, K = 0.8, 0.2
SOURCES = {"none": 0, "cooking_lpg": 60000, "cooking_biomass": 900000, "incense": 150000, "frying": 250000,
           "smoking": 400000, "cleaning_dust": 80000}


def steady_indoor(c_out, volume=40, ach=0.6, cadr=0, source="none"):
    s = SOURCES.get(source, 0)
    return (P * ach * c_out + s / volume) / (ach + K + cadr / volume)


def purifier_size(volume, target_ach=5):
    cadr_m3h = volume * target_ach
    return {"room_m3": volume, "target_ach": target_ach, "cadr_m3h": round(cadr_m3h),
            "cadr_cfm": round(cadr_m3h / 1.699),
            "advice": f"Pick a HEPA purifier with CADR of at least {round(cadr_m3h)} m³/h "
                      f"({round(cadr_m3h / 1.699)} CFM) for {volume} m³ at {target_ach} air changes per hour."}


def window_plan(hourly, indoor_pm25):
    """For each hour, recommend open/closed by comparing forecast outdoor PM2.5 to indoor level."""
    plan = []
    for h in hourly[:24]:
        out = h["pm25"]
        if out < min(indoor_pm25, 60):
            act = "open"
        elif out < indoor_pm25 and out < 120:
            act = "short"  # 10-15 minute purge
        else:
            act = "closed"
        plan.append({"time": h["time"], "outdoor_pm25": out, "action": act})
    best = sorted(plan, key=lambda p: p["outdoor_pm25"])[0]
    return {"hours": plan, "best_hour": best,
            "rule": "Open when outdoor PM2.5 is below indoor and below 60; short purge when below indoor but under 120; "
                    "otherwise keep closed and run the purifier."}


def filter_due(filter_hours, avg_pm25, rated_hours=4000):
    load = filter_hours * (avg_pm25 / 100)
    remaining = max(rated_hours - load, 0)
    return {"used_load_hours": round(load), "remaining_hours": round(remaining),
            "days_left_at_12h": round(remaining / 12), "replace_now": remaining < 200}


def co2_advice(co2, outdoor_aqi):
    if co2 is None:
        return None
    if co2 < 800:
        return "CO₂ fine. No ventilation needed."
    if outdoor_aqi > 300:
        return "CO₂ high but outdoor air is Severe: ventilate 5 minutes, then close and run the purifier on high."
    if co2 < 1200:
        return "CO₂ rising. Open a window for 10 minutes."
    return "CO₂ high (stuffy air, poor concentration). Ventilate now for 10–15 minutes."
