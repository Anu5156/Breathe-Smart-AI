"""Live air quality, weather, forecasts and the daily brief."""

from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Body, HTTPException

from .. import db
from ..core import ai_fast, brief_key, loc, log
from ..services import airdata, forecaster, genai, weather

router = APIRouter()

MAX_HISTORY_DAYS = 90
CITIES = [
    ("New Delhi", 28.6139, 77.2090),
    ("Lucknow", 26.8467, 80.9462),
    ("Kolkata", 22.5726, 88.3639),
    ("Mumbai", 19.0760, 72.8777),
    ("Bengaluru", 12.9716, 77.5946),
    ("Chennai", 13.0827, 80.2707),
    ("Hyderabad", 17.3850, 78.4867),
    ("Patna", 25.5941, 85.1376),
]


@router.get("/api/air/current")
def air_current() -> dict:
    """Full CPCB AQI with every pollutant, at the saved location."""
    return airdata.current(*loc())


@router.get("/api/air/now")
def air_now() -> dict:
    """Fast reading for the dashboard; never waits for the 92-day download."""
    return airdata.now(*loc())


@router.get("/api/air/history")
def air_history(days: int = 30) -> dict:
    """Hourly and daily history, up to 90 days."""
    return airdata.history(*loc(), days=min(days, MAX_HISTORY_DAYS))


@router.get("/api/air/grid")
def air_grid() -> dict:
    """AQI on a grid of points around the location, for the pollution map."""
    return airdata.grid(*loc())


@router.get("/api/air/stations")
def air_stations() -> dict:
    """Monitoring stations (CPCB/state boards via the World Air Quality Index project) when WAQI_TOKEN is set."""
    return airdata.stations(*loc())


def _city_reading(city: tuple[str, float, float]) -> dict | None:
    name, lat, lon = city
    try:
        r = airdata.current_light(lat, lon)
    except Exception:  # one city failing must not hide the others
        log.debug("City reading failed for %s", name, exc_info=True)
        return None
    return {
        "city": name,
        "lat": lat,
        "lon": lon,
        "aqi": r["aqi"],
        "band": r["band"]["name"],
        "color": r["band"]["color"],
        "pm25": r["pm25"],
        "simulated": r["simulated"],
    }


@router.get("/api/air/cities")
def air_cities() -> list[dict]:
    """AQI in major Indian cities, worst first."""
    with ThreadPoolExecutor(len(CITIES)) as ex:
        out = [r for r in ex.map(_city_reading, CITIES) if r]
    return sorted(out, key=lambda x: -(x["aqi"] or 0))


@router.get("/api/brief")
def brief() -> dict:
    """Today's short air summary for the dashboard (AI-written when available)."""
    lat, lon = loc()
    return ai_fast(brief_key(lat, lon), lambda: genai.daily_brief(lat, lon), ttl=3600)


@router.get("/api/weather")
def get_weather() -> dict:
    """Live weather at the location: current, 24 h, 7 days, and what it means for the air."""
    try:
        return weather.get_weather(*loc()) | {"location": db.location()}
    except Exception as e:
        log.exception("Weather failed")
        raise HTTPException(
            503, f"Weather is unavailable right now ({type(e).__name__}: {e}). Try again in a minute."
        ) from e


@router.get("/api/forecast")
def forecast() -> dict:
    """72-hour ML forecast with range, back-test metrics and smog probability."""
    return forecaster.forecast(*loc())


@router.get("/api/forecast/windows")
def windows(duration: int = 2, start: int = 6, end: int = 21) -> dict:
    """Cleanest and worst time windows of a given length."""
    return forecaster.clean_windows(*loc(), duration, start, end)


@router.get("/api/forecast/anomalies")
def anomalies() -> dict:
    """Pollution spikes found by Isolation Forest and a rolling z-score."""
    return forecaster.anomalies(*loc())


@router.post("/api/forecast/scenario")
def scenario(body: dict = Body(...)) -> dict:
    """What-if: less traffic, less burning or more wind."""
    return forecaster.scenario(
        *loc(),
        float(body.get("traffic_pct", 0)),
        float(body.get("burning_pct", 0)),
        float(body.get("wind_boost", 0)),
    )
