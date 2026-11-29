"""Live weather for the detected location (Open-Meteo, no key), like a phone weather app.
Current conditions, 24 h hourly, 7-day daily, plus what the weather means for air pollution."""

import time
from datetime import datetime
from typing import Any

import httpx

from . import airdata

URL = "https://api.open-meteo.com/v1/forecast"
CURRENT = (
    "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,"
    "cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m"
)
HOURLY = "temperature_2m,precipitation_probability,weather_code,is_day,uv_index,visibility"
DAILY = (
    "weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,uv_index_max,"
    "precipitation_probability_max,precipitation_sum,wind_speed_10m_max"
)

# WMO weather codes -> (description, icon key)
WMO = {
    0: ("Clear sky", "clear"),
    1: ("Mainly clear", "clear"),
    2: ("Partly cloudy", "partly"),
    3: ("Overcast", "cloudy"),
    45: ("Fog", "fog"),
    48: ("Freezing fog", "fog"),
    51: ("Light drizzle", "drizzle"),
    53: ("Drizzle", "drizzle"),
    55: ("Heavy drizzle", "drizzle"),
    56: ("Freezing drizzle", "drizzle"),
    57: ("Freezing drizzle", "drizzle"),
    61: ("Light rain", "rain"),
    63: ("Rain", "rain"),
    65: ("Heavy rain", "rain"),
    66: ("Freezing rain", "rain"),
    67: ("Freezing rain", "rain"),
    71: ("Light snow", "snow"),
    73: ("Snow", "snow"),
    75: ("Heavy snow", "snow"),
    77: ("Snow grains", "snow"),
    80: ("Light showers", "rain"),
    81: ("Showers", "rain"),
    82: ("Violent showers", "rain"),
    85: ("Snow showers", "snow"),
    86: ("Heavy snow showers", "snow"),
    95: ("Thunderstorm", "storm"),
    96: ("Thunderstorm with hail", "storm"),
    99: ("Thunderstorm with hail", "storm"),
}
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
_cache: dict = {}


def describe(code: int) -> tuple:
    """Text for a WMO weather code."""
    return WMO.get(int(code) if code is not None else 0, ("Unknown", "cloudy"))


def compass(deg: float) -> str:
    """Compass direction for a wind bearing."""
    return COMPASS[int(((deg or 0) + 22.5) // 45) % 8]


def _fetch(lat: float, lon: float) -> dict:
    r = httpx.get(
        URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "current": CURRENT,
            "hourly": HOURLY,
            "daily": DAILY,
            "forecast_days": 7,
            "timezone": "auto",
        },
        timeout=httpx.Timeout(20.0, connect=6.0),
    )
    r.raise_for_status()
    return r.json()


def get_weather(lat: float, lon: float) -> dict:
    """Current weather, next 24 hours and 7 days, with what it means for the air."""
    key = (round(lat, 3), round(lon, 3))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 900:  # 15-minute cache, like weather apps
        return hit[1]
    try:
        data = _shape(_fetch(lat, lon))
        data.update(source="Open-Meteo (live weather models)", simulated=False)
    except Exception as e:
        print(f"Live weather unavailable ({type(e).__name__}); using the air-data weather fields instead")
        data = _from_air_series(lat, lon)
    data["air_impact"] = air_impact(data, lat, lon)
    data["fetched_at"] = datetime.now().isoformat(timespec="minutes")
    data = _clean(data)
    _cache[key] = (time.time(), data)
    return data


def _clean(o: Any) -> Any:
    """Replace NaN/inf (which JSON cannot carry) with None, recursively."""
    import math

    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else o
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


def _shape(
    j: dict,
) -> dict:
    c, h, d = j["current"], j["hourly"], j["daily"]
    desc, icon = describe(c.get("weather_code"))
    now = c["time"][:13]
    start = next((i for i, t in enumerate(h["time"]) if t[:13] >= now), 0)
    hourly = []
    for i in range(start, min(start + 24, len(h["time"]))):
        dsc, ic = describe(h["weather_code"][i])
        hourly.append(
            {
                "time": h["time"][i],
                "temp": h["temperature_2m"][i],
                "rain_pct": h["precipitation_probability"][i],
                "icon": ic,
                "desc": dsc,
                "is_day": h["is_day"][i],
            }
        )
    daily = []
    for i, day in enumerate(d["time"]):
        dsc, ic = describe(d["weather_code"][i])
        daily.append(
            {
                "date": day,
                "max": d["temperature_2m_max"][i],
                "min": d["temperature_2m_min"][i],
                "icon": ic,
                "desc": dsc,
                "rain_pct": d["precipitation_probability_max"][i],
                "rain_mm": d["precipitation_sum"][i],
                "uv": d["uv_index_max"][i],
                "wind_max": d["wind_speed_10m_max"][i],
                "sunrise": d["sunrise"][i],
                "sunset": d["sunset"][i],
            }
        )
    vis = h.get("visibility", [None])[start] if h.get("visibility") else None
    return {
        "timezone": j.get("timezone"),
        "current": {
            "time": c["time"],
            "temp": c["temperature_2m"],
            "feels_like": c["apparent_temperature"],
            "humidity": c["relative_humidity_2m"],
            "desc": desc,
            "icon": icon,
            "is_day": c["is_day"],
            "precip_mm": c["precipitation"],
            "cloud_cover": c["cloud_cover"],
            "pressure": c["pressure_msl"],
            "wind_kmh": c["wind_speed_10m"],
            "wind_dir": c["wind_direction_10m"],
            "wind_compass": compass(c["wind_direction_10m"]),
            "gusts_kmh": c["wind_gusts_10m"],
            "uv": h["uv_index"][start] if h.get("uv_index") else None,
            "visibility_km": round(vis / 1000, 1) if vis is not None else None,
        },
        "hourly": hourly,
        "daily": daily,
    }


def _from_air_series(lat: float, lon: float) -> dict:
    """Offline fallback: temperature, humidity and wind from the air-quality series (labelled simulated)."""
    df, meta = airdata.get_series(lat, lon)
    i = airdata.now_index(df)
    row = df.loc[i]
    hourly = [
        {
            "time": str(df.loc[k, "time"])[:16].replace(" ", "T"),
            "temp": round(float(df.loc[k, "temperature_2m"]), 1),
            "rain_pct": 0,
            "icon": "clear" if 6 <= df.loc[k, "time"].hour < 18 else "clear",
            "desc": "Clear",
            "is_day": int(6 <= df.loc[k, "time"].hour < 18),
        }
        for k in range(i, min(i + 24, len(df)))
    ]
    fut = df.loc[i:]
    daily = []
    for day, g in fut.groupby(fut["time"].dt.date):
        daily.append(
            {
                "date": str(day),
                "max": round(float(g["temperature_2m"].max()), 1),
                "min": round(float(g["temperature_2m"].min()), 1),
                "icon": "partly",
                "desc": "Partly cloudy",
                "rain_pct": 0,
                "rain_mm": 0,
                "uv": None,
                "wind_max": round(float(g["wind_speed_10m"].max()), 1),
                "sunrise": f"{day}T06:30",
                "sunset": f"{day}T17:50",
            }
        )
    return {
        "timezone": None,
        "simulated": True,
        "source": meta["source"],
        "current": {
            "time": str(row["time"]),
            "temp": round(float(row["temperature_2m"]), 1),
            "feels_like": round(float(row["temperature_2m"]), 1),
            "humidity": round(float(row["relative_humidity_2m"])),
            "desc": "Partly cloudy",
            "icon": "partly",
            "is_day": int(6 <= row["time"].hour < 18),
            "precip_mm": 0,
            "cloud_cover": None,
            "pressure": None,
            "wind_kmh": round(float(row["wind_speed_10m"]), 1),
            "wind_dir": None,
            "wind_compass": "",
            "gusts_kmh": None,
            "uv": None,
            "visibility_km": None,
        },
        "hourly": hourly,
        "daily": daily[:7],
    }


def air_impact(w: dict, lat: float, lon: float) -> list[str]:
    """Plain-language link between today's weather and air pollution (deterministic rules)."""
    c = w["current"]
    notes = []
    wind = c.get("wind_kmh") or 0
    if wind < 7:
        notes.append(f"Calm wind ({wind:g} km/h): pollution will stay near the ground and build up.")
    elif wind < 15:
        notes.append(f"Light wind ({wind:g} km/h): some dispersal of pollution.")
    else:
        notes.append(f"Breezy ({wind:g} km/h): wind is clearing pollution away.")
    if any((h.get("rain_pct") or 0) >= 50 for h in w["hourly"][:12]):
        notes.append("Rain is likely in the next 12 hours, which washes particles out of the air.")
    if (c.get("humidity") or 0) >= 80 and (c.get("temp") or 30) < 20:
        notes.append("Cold, humid air helps fog and smog form, especially at night and early morning.")
    try:
        cur = airdata.current(lat, lon)
        mix = cur["weather"].get("boundary_layer_m")
        if mix and mix < 500:
            notes.append(f"Low mixing height ({int(mix)} m): the air has a 'lid' on it, trapping smog.")
        notes.append(f"Air quality now: AQI {cur['aqi']} ({cur['band']['name']}).")
    except Exception:
        pass
    return notes


def snapshot(lat: float, lon: float) -> dict:
    """Short live summary (right now + rest of today + tomorrow) for the AI to quote. Uses the 15-minute cache."""
    w = get_weather(lat, lon) or {}
    c = w.get("current") or {}
    today = w["daily"][0] if w.get("daily") else {}
    tom = w["daily"][1] if len(w.get("daily") or []) > 1 else {}
    nxt = [
        {"time": h["time"][11:16], "temp": h["temp"], "rain_pct": h["rain_pct"], "sky": h["desc"]}
        for h in (w.get("hourly") or [])[1:13:3]
    ]
    return {
        "now": {
            "time": c.get("time"),
            "sky": c.get("desc"),
            "temp_c": c.get("temp"),
            "feels_like_c": c.get("feels_like"),
            "humidity_pct": c.get("humidity"),
            "wind_kmh": c.get("wind_kmh"),
            "wind_from": c.get("wind_compass"),
            "rain_mm_now": c.get("precip_mm"),
            "uv": c.get("uv"),
            "visibility_km": c.get("visibility_km"),
        },
        "next_hours": nxt,
        "today": {k: today.get(k) for k in ("desc", "min", "max", "rain_pct", "rain_mm", "uv", "sunrise", "sunset")},
        "tomorrow": {k: tom.get(k) for k in ("desc", "min", "max", "rain_pct")},
        "air_effect": w.get("air_impact"),
        "source": w.get("source"),
        "simulated": w.get("simulated", False),
    }
