"""E8 indoor air model: single-zone mass balance + window rules + purifier sizing.

Steady state indoor PM2.5:  C_in = (P * a * C_out + S/V) / (a + k + CADR/V)
  a = air changes per hour (infiltration/ventilation), P = penetration (0.8),
  k = deposition (0.2 /h), S = indoor source (ug/h), V = volume (m3), CADR in m3/h.
"""

P, K = 0.8, 0.2
SOURCES = {
    "none": 0,
    "cooking_lpg": 60000,
    "cooking_biomass": 900000,
    "incense": 150000,
    "frying": 250000,
    "smoking": 400000,
    "cleaning_dust": 80000,
}


def steady_indoor(c_out: float, volume: float = 40, ach: float = 0.6, cadr: float = 0, source: str = "none") -> float:
    """Steady-state indoor PM2.5 from the single-zone mass balance above."""
    s = SOURCES.get(source, 0)
    return (P * ach * c_out + s / volume) / (ach + K + cadr / volume)


def purifier_size(volume: float, target_ach: float = 5) -> dict:
    """Minimum purifier CADR for a room (volume × target air changes per hour)."""
    cadr_m3h = volume * target_ach
    return {
        "room_m3": volume,
        "target_ach": target_ach,
        "cadr_m3h": round(cadr_m3h),
        "cadr_cfm": round(cadr_m3h / 1.699),
        "advice": f"Pick a HEPA purifier with CADR of at least {round(cadr_m3h)} m³/h "
        f"({round(cadr_m3h / 1.699)} CFM) for {volume} m³ at {target_ach} air changes per hour.",
    }


def window_plan(hourly: list[dict], indoor_pm25: float) -> dict:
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
    return {
        "hours": plan,
        "best_hour": best,
        "rule": "Open when outdoor PM2.5 is below indoor and below 60; short purge when below indoor but under 120; "
        "otherwise keep closed and run the purifier.",
    }


def filter_due(filter_hours: float, avg_pm25: float, rated_hours: float = 4000) -> dict:
    """Remaining filter life, weighted by how polluted the air has been."""
    load = filter_hours * (avg_pm25 / 100)
    remaining = max(rated_hours - load, 0)
    return {
        "used_load_hours": round(load),
        "remaining_hours": round(remaining),
        "days_left_at_12h": round(remaining / 12),
        "replace_now": remaining < 200,
    }


def co2_advice(co2: float | None, outdoor_aqi: float) -> str | None:
    """Ventilation advice from indoor CO2 and outdoor AQI."""
    if co2 is None:
        return None
    if co2 < 800:
        return "CO₂ fine. No ventilation needed."
    if outdoor_aqi > 300:
        return "CO₂ high but outdoor air is Severe: ventilate 5 minutes, then close and run the purifier on high."
    if co2 < 1200:
        return "CO₂ rising. Open a window for 10 minutes."
    return "CO₂ high (stuffy air, poor concentration). Ventilate now for 10–15 minutes."


# Low-cost indoor air hacks. Each one changes one input of the mass-balance model above, so its
# effect on indoor PM2.5 is calculated, not guessed. Costs are rough Indian retail prices.
LEAKY_ACH, SEALED_ACH = 1.0, 0.5  # air changes per hour through gaps, before and after sealing
BOX_FAN_CADR = 170  # m3/h: 20-inch box fan with a MERV-13 filter taped on (about 100 CFM, conservative)
EXHAUST_CAPTURE = 0.6  # share of cooking smoke a running exhaust fan or chimney removes at the source
COOKING_SOURCE = {"lpg": "cooking_lpg", "png": "cooking_lpg", "biomass": "cooking_biomass", "induction": "none"}
HACKS = [
    {
        "key": "seal",
        "title": "Seal gaps in windows and doors",
        "how": "Foam draught strips on window frames; a rolled towel under the door on smog days.",
        "cost": "₹200–500",
        "change": {"ach": SEALED_ACH},
    },
    {
        "key": "box_fan",
        "title": "DIY box-fan filter",
        "how": "Tape a MERV-13 (or better) furnace filter to the back of a 20-inch box fan; run it on medium.",
        "cost": "₹2,000–3,000",
        "change": {"cadr": BOX_FAN_CADR},
    },
    {
        "key": "exhaust",
        "title": "Exhaust fan or chimney on while cooking",
        "how": "Switch it on before you light the stove and keep it on 10 minutes after; cook with lids on.",
        "cost": "₹0 if you have one",
        "change": {"source_factor": 1 - EXHAUST_CAPTURE},
    },
    {
        "key": "wet_mop",
        "title": "Wet-mop instead of sweeping",
        "how": "Dry sweeping throws settled dust back into the air; a damp mop and cloth trap it.",
        "cost": "₹0",
        "change": {"extra_source": "cleaning_dust", "remove_extra": True},
    },
    {
        "key": "no_incense",
        "title": "Skip incense, mosquito coils and candles on smog days",
        "how": "Use an electric diffuser or mosquito net instead; one coil can emit as much as many cigarettes.",
        "cost": "₹0",
        "change": {"extra_source": "incense", "remove_extra": True},
    },
    {
        "key": "hepa",
        "title": "HEPA purifier sized for the room",
        "how": "Pick a CADR of at least room volume × 5 per hour; keep doors closed while it runs.",
        "cost": "₹8,000–15,000",
        "change": {"cadr_per_m3": 5},
    },
]
# typical hours per day each indoor source runs; turns the per-hour emission into a daily average
SOURCE_HOURS = {"cooking_lpg": 2, "cooking_biomass": 2, "incense": 1, "cleaning_dust": 0.5}
PLANTS_NOTE = (
    "House plants do not measurably clean indoor air: you would need hundreds per room "
    "to match one purifier (Cummings & Waring, 2019)."
)


def _with(base: dict, change: dict, volume: float) -> dict:
    """Model inputs after applying one hack to the baseline."""
    cfg = dict(base)
    if "ach" in change:
        cfg["ach"] = change["ach"]
    if "cadr" in change:
        cfg["cadr"] = change["cadr"]
    if "cadr_per_m3" in change:
        cfg["cadr"] = change["cadr_per_m3"] * volume
    if "source_factor" in change:
        cfg["source_scale"] = change["source_factor"]
    return cfg


def _daily(source: str | None) -> float:
    """Average emission over the day (µg/h) for a source that runs SOURCE_HOURS a day."""
    return SOURCES.get(source, 0) * SOURCE_HOURS.get(source, 0) / 24


def _level(c_out: float, volume: float, cfg: dict, extra: str | None = None) -> float:
    """Indoor PM2.5 for a configuration, optionally with an extra indoor source (e.g. incense)."""
    s = _daily(cfg["source"]) * cfg.get("source_scale", 1) + _daily(extra)
    return (P * cfg["ach"] * c_out + s / volume) / (cfg["ach"] + K + cfg["cadr"] / volume)


def hacks(c_out: float, volume: float = 40, cooking_fuel: str = "lpg") -> dict:
    """Indoor PM2.5 before and after each hack for a room of `volume` m³ at outdoor PM2.5 `c_out`."""
    base = {"ach": LEAKY_ACH, "cadr": 0, "source": COOKING_SOURCE.get(cooking_fuel, "cooking_lpg")}
    before = _level(c_out, volume, base)
    out = []
    for h in HACKS:
        ch = h["change"]
        if ch.get("remove_extra"):  # avoided rise: with the habit vs without it
            with_habit = _level(c_out, volume, base, ch["extra_source"])
            b, a = with_habit, before
        else:
            b, a = before, _level(c_out, volume, _with(base, ch, volume))
        drop = round(100 * (b - a) / b) if b else 0
        note = (
            "On its own this traps smoke from cooking inside. Do it together with the exhaust fan."
            if drop < 0
            else None
        )
        out.append(
            {
                "key": h["key"],
                "title": h["title"],
                "how": h["how"],
                "cost": h["cost"],
                "before": round(b, 1),
                "after": round(a, 1),
                "drop_pct": drop,
                "note": note,
            }
        )
    combined = _level(
        c_out,
        volume,
        {
            **_with(_with(base, {"ach": SEALED_ACH}, volume), {"cadr": BOX_FAN_CADR}, volume),
            "source_scale": 1 - EXHAUST_CAPTURE,
        },
    )
    return {
        "outdoor_pm25": round(c_out, 1),
        "room_m3": volume,
        "cooking_fuel": cooking_fuel,
        "baseline": round(before, 1),
        "hacks": sorted(out, key=lambda x: -x["drop_pct"]),
        "combined_low_cost": {
            "titles": ["Seal gaps", "DIY box-fan filter", "Exhaust while cooking"],
            "after": round(combined, 1),
            "drop_pct": round(100 * (before - combined) / before) if before else 0,
        },
        "method": "Single-zone mass balance: C_in = (P·a·C_out + S/V) / (a + k + CADR/V), P=0.8, k=0.2/h. "
        "Baseline: leaky room (1 air change/h), no purifier, cooking 2 h a day (incense 1 h, sweeping 30 min), "
        "averaged over 24 h.",
        "myth": PLANTS_NOTE,
    }
