"""E6 impact calculator. Deterministic emission factors; the LLM only explains the results.

Factors are indicative values for India (kg CO2e):
- Grid electricity: 0.71 kg/kWh (CEA CO2 baseline database, recent years ~0.7)
- Petrol car: 0.17 kg/km; diesel car 0.18; two-wheeler 0.05; auto-rickshaw (CNG) 0.07;
  bus 0.03 per passenger-km; metro 0.03 per passenger-km; walk/cycle 0
- LPG: 2.98 kg per kg of LPG; a 14.2 kg cylinder ~42 kg CO2
- Mixed solid waste to landfill: ~0.5 kg CO2e per kg; open burning also emits PM2.5 (~8 g/kg)
"""

EF_KM = {
    "petrol_car": 0.17,
    "diesel_car": 0.18,
    "cng_car": 0.12,
    "ev_car": 0.08,
    "two_wheeler": 0.05,
    "auto": 0.07,
    "bus": 0.03,
    "school_bus": 0.02,
    "metro": 0.03,
    "carpool": 0.06,
    "cycle": 0.0,
    "walk": 0.0,
}
# relative in-transit PM2.5 exposure vs. ambient (commuter exposure studies show 1.2-2x in traffic)
EXPOSURE_FACTOR = {
    "petrol_car": 1.3,
    "diesel_car": 1.3,
    "cng_car": 1.3,
    "ev_car": 1.2,
    "two_wheeler": 1.9,
    "auto": 1.9,
    "bus": 1.5,
    "school_bus": 1.4,
    "metro": 0.8,
    "carpool": 1.3,
    "cycle": 1.6,
    "walk": 1.4,
}
SPEED_KMH = {
    "petrol_car": 22,
    "diesel_car": 22,
    "cng_car": 22,
    "ev_car": 22,
    "two_wheeler": 26,
    "auto": 20,
    "bus": 16,
    "school_bus": 18,
    "metro": 32,
    "carpool": 22,
    "cycle": 13,
    "walk": 4.8,
}
GRID_EF = 0.71
LPG_EF_PER_CYL = 42.3
WASTE_EF = 0.5
PETROL_PRICE = 95  # INR/litre, approximate
KM_PER_L = 15
TREE_KG_PER_YEAR = 21  # one mature tree absorbs ~21 kg CO2/yr


def trip(km: float, mode: str, baseline: str = "petrol_car", aqi: float = 150) -> dict:
    """CO2, cost, time and exposure of a trip compared with a baseline mode."""
    co2 = km * EF_KM.get(mode, 0.1)
    base = km * EF_KM.get(baseline, 0.17)
    minutes = km / SPEED_KMH.get(mode, 20) * 60
    exposure = aqi * EXPOSURE_FACTOR.get(mode, 1.3) * minutes / 60
    fuel_l = km / KM_PER_L if baseline.endswith("car") and not mode.endswith("car") else 0
    return {
        "mode": mode,
        "km": km,
        "minutes": round(minutes),
        "co2_kg": round(co2, 2),
        "co2_saved_kg": round(base - co2, 2),
        "exposure_aqi_hours": round(exposure),
        "fuel_saved_l": round(fuel_l, 2),
        "money_saved_inr": round(fuel_l * PETROL_PRICE),
    }


def footprint(p: dict) -> dict:
    """Yearly CO2 footprint by category from the lifestyle profile."""
    car_km = float(p.get("car_km_per_week", 0)) * 52
    vehicle = p.get("vehicle", "petrol_car")
    transport = car_km * EF_KM.get(vehicle, 0.17)
    electricity = float(p.get("kwh_per_month", 0)) * 12 * GRID_EF
    cyl = float(p.get("lpg_cylinders_per_year", 7))
    cooking = cyl * LPG_EF_PER_CYL if p.get("cooking_fuel", "lpg") == "lpg" else 120
    diet = {"vegan": 600, "vegetarian": 800, "eggetarian": 950, "non_vegetarian": 1300}.get(
        p.get("diet", "vegetarian"), 900
    )
    waste = float(p.get("waste_kg_week", 5)) * 52 * WASTE_EF
    total = transport + electricity + cooking + diet + waste
    parts = [
        ("Transport", transport),
        ("Electricity", electricity),
        ("Cooking", cooking),
        ("Food", diet),
        ("Waste", waste),
    ]
    return {
        "total_kg": round(total),
        "per_day_kg": round(total / 365, 1),
        "breakdown": [{"name": n, "kg": round(v)} for n, v in parts],
        "india_avg_kg": 1900,
        "trees_equivalent": round(total / TREE_KG_PER_YEAR),
    }


def what_if(p: dict, changes: dict) -> dict:
    """changes: wfh_days, switch_to (mode), switch_km_week, kwh_cut_pct, induction, waste_cut_pct, carpool"""
    base = footprint(p)
    q = dict(p)
    notes = []
    week_km = float(p.get("car_km_per_week", 0))
    days = 5
    wfh = int(changes.get("wfh_days", 0))
    if wfh:
        cut = week_km * min(wfh, days) / days
        q["car_km_per_week"] = max(week_km - cut, 0)
        notes.append(f"{wfh} WFH day(s) remove {cut:.0f} car-km a week")
    sw_km = float(changes.get("switch_km_week", 0))
    mode = changes.get("switch_to", "metro")
    extra = 0.0
    if sw_km:
        sw_km = min(sw_km, float(q["car_km_per_week"]))
        q["car_km_per_week"] = float(q["car_km_per_week"]) - sw_km
        extra = sw_km * 52 * EF_KM.get(mode, 0.03)
        notes.append(f"{sw_km:.0f} km a week moved from car to {mode}")
    if changes.get("carpool"):
        q["car_km_per_week"] = float(q["car_km_per_week"]) / 2
        notes.append("Carpooling halves the remaining car-km")
    if changes.get("kwh_cut_pct"):
        q["kwh_per_month"] = float(p.get("kwh_per_month", 0)) * (1 - float(changes["kwh_cut_pct"]) / 100)
        notes.append(f"Electricity use cut by {changes['kwh_cut_pct']}%")
    if changes.get("induction"):
        q["cooking_fuel"] = "induction"
        notes.append("Cooking on induction (grid power) instead of LPG")
    if changes.get("waste_cut_pct"):
        q["waste_kg_week"] = float(p.get("waste_kg_week", 5)) * (1 - float(changes["waste_cut_pct"]) / 100)
        notes.append(f"Waste cut by {changes['waste_cut_pct']}% through segregation and composting")
    new = footprint(q)
    new_total = new["total_kg"] + extra
    saved = base["total_kg"] - new_total
    car_km_saved = (week_km - float(q["car_km_per_week"])) * 52
    fuel = car_km_saved / KM_PER_L
    pm_g = car_km_saved * 0.004 * 1000 / 1000  # ~4 mg PM2.5/km tailpipe+non-exhaust per car-km -> grams/yr
    return {
        "before_kg": base["total_kg"],
        "after_kg": round(new_total),
        "saved_kg": round(saved),
        "saved_pct": round(100 * saved / base["total_kg"], 1) if base["total_kg"] else 0,
        "car_km_avoided": round(car_km_saved),
        "fuel_saved_l": round(fuel),
        "money_saved_inr": round(fuel * PETROL_PRICE),
        "pm25_avoided_g": round(pm_g),
        "trees_equivalent": round(saved / TREE_KG_PER_YEAR, 1),
        "breakdown_before": base["breakdown"],
        "breakdown_after": new["breakdown"],
        "notes": notes,
        "method": "Annual kg CO2e from emission factors: car 0.17 kg/km, grid 0.71 kg/kWh, LPG 42 kg/cylinder, "
        "waste 0.5 kg/kg; 1 tree ≈ 21 kg CO2/yr.",
    }


def green_score(
    checkin_days: int, habits_total: int, co2_saved_month: float, reports_verified: int, car_km_week: float
) -> dict:
    """0-100 score from habits, CO2 saved, verified reports and car use."""
    s = 30
    s += min(25, checkin_days * 1.2)
    s += min(20, co2_saved_month / 2)
    s += min(10, reports_verified * 3)
    s += max(0, 15 - car_km_week / 15)
    return {
        "score": round(min(100, s)),
        "formula": "30 base + habits (1.2/check-in, max 25) + CO₂ saved/2 (max 20) + verified reports ×3 (max 10)"
        " + low car use (15 − car-km/15)",
    }
