"""Air quality + weather data: Open-Meteo (no key), CPCB AQI calculation, simulated fallback."""

import math
import os
import pickle
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
from pandas import DataFrame

from ..config import BASE_DIR, FORCE_SIMULATED

# CPCB National AQI breakpoints: (conc_lo, conc_hi, aqi_lo, aqi_hi)
BREAKPOINTS = {
    "pm2_5": [
        (0, 30, 0, 50),
        (31, 60, 51, 100),
        (61, 90, 101, 200),
        (91, 120, 201, 300),
        (121, 250, 301, 400),
        (251, 500, 401, 500),
    ],
    "pm10": [
        (0, 50, 0, 50),
        (51, 100, 51, 100),
        (101, 250, 101, 200),
        (251, 350, 201, 300),
        (351, 430, 301, 400),
        (431, 600, 401, 500),
    ],
    "nitrogen_dioxide": [
        (0, 40, 0, 50),
        (41, 80, 51, 100),
        (81, 180, 101, 200),
        (181, 280, 201, 300),
        (281, 400, 301, 400),
        (401, 1000, 401, 500),
    ],
    "ozone": [
        (0, 50, 0, 50),
        (51, 100, 51, 100),
        (101, 168, 101, 200),
        (169, 208, 201, 300),
        (209, 748, 301, 400),
        (749, 1000, 401, 500),
    ],
    "carbon_monoxide": [
        (0, 1, 0, 50),
        (1.1, 2, 51, 100),
        (2.1, 10, 101, 200),
        (10.1, 17, 201, 300),
        (17.1, 34, 301, 400),
        (34.1, 50, 401, 500),
    ],  # mg/m3
    "sulphur_dioxide": [
        (0, 40, 0, 50),
        (41, 80, 51, 100),
        (81, 380, 101, 200),
        (381, 800, 201, 300),
        (801, 1600, 301, 400),
        (1601, 2000, 401, 500),
    ],
}

BANDS = [
    (50, "Good", "#55A84F", "Minimal impact."),
    (100, "Satisfactory", "#A3C853", "Minor breathing discomfort for sensitive people."),
    (
        200,
        "Moderate",
        "#E8C441",
        "Breathing discomfort for people with lung or heart disease, children and older adults.",
    ),
    (300, "Poor", "#F29C33", "Breathing discomfort for most people on prolonged exposure."),
    (400, "Very poor", "#E5482F", "Respiratory illness on prolonged exposure."),
    (500, "Severe", "#A8261C", "Affects healthy people; serious impact on those with existing disease."),
]

POLLUTANT_NAMES = {
    "pm2_5": "PM2.5",
    "pm10": "PM10",
    "nitrogen_dioxide": "NO₂",
    "ozone": "O₃",
    "carbon_monoxide": "CO",
    "sulphur_dioxide": "SO₂",
}

_cache: dict = {}
_locks: dict = {}
CACHE_SECONDS = 1800  # data older than this is refreshed in the background
RETRY_SIM_SECONDS = 300  # if the live download failed, try again every 5 minutes
DISK_MAX_AGE = 6 * 3600  # saved data is reused after a restart for up to 6 hours
CACHE_DIR = Path(os.getenv("BREATHESMART_CACHE") or BASE_DIR / "cache")  # tests point this at a temp folder
CACHE_DIR.mkdir(exist_ok=True)
on_refresh: list = []  # callbacks(lat, lon) run after a background refresh (e.g. re-forecast)
_refreshing: set = set()


def sub_index(pollutant: str, conc: float | None) -> int | None:
    """CPCB sub-index for one pollutant concentration (piecewise linear breakpoints)."""
    if conc is None or (isinstance(conc, float) and math.isnan(conc)):
        return None
    if pollutant == "carbon_monoxide":
        conc = conc / 1000.0  # Open-Meteo gives ug/m3; CPCB uses mg/m3
    for lo, hi, alo, ahi in BREAKPOINTS[pollutant]:
        if conc <= hi:
            conc = max(conc, lo)
            return round(alo + (ahi - alo) * (conc - lo) / (hi - lo))
    return 500


def band(aqi: float) -> dict:
    """CPCB band (name, colour, health message) for an AQI value."""
    aqi = 0 if aqi is None else aqi
    for limit, name, color, health in BANDS:
        if aqi <= limit:
            return {"name": name, "color": color, "health": health, "max": limit}
    return {"name": "Severe", "color": BANDS[-1][2], "health": BANDS[-1][3], "max": 500}


# CPCB averaging periods: PM2.5, PM10, NO2, SO2 over 24 hours; CO and O3 over 8 hours.
AVG_HOURS = {"pm2_5": 24, "pm10": 24, "nitrogen_dioxide": 24, "sulphur_dioxide": 24, "carbon_monoxide": 8, "ozone": 8}


def apply_aqi(df: DataFrame) -> DataFrame:
    """Official CPCB method on an hourly frame: average each pollutant over its CPCB period, take each
    sub-index, AQI = the highest. (Using single-hour values would exaggerate, e.g. the midday ozone peak.)"""
    avg = {}
    for p, h in AVG_HOURS.items():
        if p in df:
            avg[p] = df[p].rolling(h, min_periods=max(1, h * 2 // 3)).mean().fillna(df[p])
    rows = pd.DataFrame(avg).to_dict("records")
    res = [aqi_from_row(r) for r in rows]
    df["aqi"] = [a for a, _ in res]
    df["dominant"] = [d for _, d in res]
    return df


def aqi_from_row(row: dict) -> tuple:
    """AQI and dominant pollutant for one row of averaged concentrations."""
    subs = {p: sub_index(p, row.get(p)) for p in BREAKPOINTS}
    subs = {k: v for k, v in subs.items() if v is not None}
    if not subs:
        return None, None
    dominant = max(subs, key=lambda k: subs[k])
    return subs[dominant], dominant


# ---------------------------------------------------------------- fetching

AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WX_URL = "https://api.open-meteo.com/v1/forecast"
AQ_VARS = "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone"
WX_VARS = "temperature_2m,relative_humidity_2m,wind_speed_10m,boundary_layer_height"


def _get(url: str, params: dict, timeout: float | None = None) -> list[dict]:
    # quick to fail when there is no connection (6 s), patient while a slow connection downloads (25 s)
    t = httpx.Timeout(timeout or 25.0, connect=6.0)
    last: Exception = RuntimeError("air data request failed")
    for _attempt in range(2):
        try:
            r = httpx.get(url, params=params, timeout=t)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError:
            raise
        except httpx.HTTPError as e:  # network hiccup: one quick retry
            last = e
            time.sleep(1)
    raise last


def _fetch_live(lat: float, lon: float) -> tuple:
    from concurrent.futures import ThreadPoolExecutor

    common = {"latitude": lat, "longitude": lon, "past_days": 92, "forecast_days": 4, "timezone": "auto"}

    def weather() -> list[dict]:
        try:
            return _get(WX_URL, {**common, "hourly": WX_VARS})
        except httpx.HTTPStatusError:
            return _get(WX_URL, {**common, "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m"})

    with ThreadPoolExecutor(2) as ex:  # air quality and weather download at the same time
        fa = ex.submit(_get, AQ_URL, {**common, "hourly": AQ_VARS})
        fw = ex.submit(weather)
        aq, wx = fa.result(), fw.result()
    a = pd.DataFrame(aq["hourly"])
    w = pd.DataFrame(wx["hourly"])
    df = a.merge(w, on="time", how="left")
    df["time"] = pd.to_datetime(df["time"])
    if "boundary_layer_height" not in df:
        df["boundary_layer_height"] = np.nan
    return df, aq.get("timezone", "auto")


def simulate(lat: float, lon: float, days_back: int = 92, days_fwd: int = 4) -> DataFrame:
    """Physically plausible synthetic series used when the internet/API is unavailable."""
    rng = np.random.default_rng(int(abs(lat * 1000 + lon * 100)) % 2**32)
    start = datetime.now().replace(minute=0, second=0, microsecond=0) - timedelta(days=days_back)
    idx = pd.date_range(start, periods=24 * (days_back + days_fwd), freq="h")
    stamps = idx.to_pydatetime()
    hours = np.array([t.hour for t in stamps])
    doy = np.array([t.timetuple().tm_yday for t in stamps])
    north = 1.0 if lat > 23 else 0.35
    winter = 0.55 + 0.45 * np.cos((doy - 5) / 365 * 2 * np.pi)  # peaks early Jan
    diurnal = (
        1
        + 0.35 * np.exp(-(((hours - 8) % 24) ** 2) / 8)
        + 0.45 * np.exp(-(((hours - 22) % 24) ** 2) / 10)
        - 0.35 * np.exp(-(((hours - 15) % 24) ** 2) / 10)
    )
    wind = np.clip(
        2.5
        + 2.2 * np.sin((hours - 9) / 24 * 2 * np.pi)
        + rng.normal(0, 0.9, len(idx))
        + 1.2 * np.sin(np.arange(len(idx)) / 70),
        0.3,
        None,
    )
    synoptic = 1 + 0.35 * np.sin(np.arange(len(idx)) / 53) + 0.2 * np.sin(np.arange(len(idx)) / 131)
    pm25 = 40 + 210 * north * winter * diurnal * synoptic / (0.6 + 0.25 * wind)
    pm25 = np.clip(pm25 * rng.lognormal(0, 0.12, len(idx)), 8, 650)
    temp = 22 - 9 * north * winter + 6 * np.sin((hours - 9) / 24 * 2 * np.pi) + rng.normal(0, 0.8, len(idx))
    rh = np.clip(
        65 + 15 * north * winter - 18 * np.sin((hours - 9) / 24 * 2 * np.pi) + rng.normal(0, 4, len(idx)), 20, 100
    )
    blh = np.clip(
        250 + 900 * np.clip(np.sin((hours - 7) / 12 * np.pi), 0, None) * (1.2 - 0.5 * winter) + wind * 40, 80, None
    )
    return pd.DataFrame(
        {
            "time": idx,
            "pm2_5": pm25.round(1),
            "pm10": (pm25 * rng.uniform(1.5, 1.9, len(idx))).round(1),
            "carbon_monoxide": (300 + pm25 * 9 + rng.normal(0, 60, len(idx))).clip(100).round(0),
            "nitrogen_dioxide": (15 + pm25 * 0.22 + 18 * diurnal + rng.normal(0, 5, len(idx))).clip(3).round(1),
            "sulphur_dioxide": (8 + pm25 * 0.05 + rng.normal(0, 2, len(idx))).clip(1).round(1),
            "ozone": (20 + 60 * np.clip(np.sin((hours - 8) / 12 * np.pi), 0, None) + rng.normal(0, 6, len(idx)))
            .clip(2)
            .round(1),
            "temperature_2m": temp.round(1),
            "relative_humidity_2m": rh.round(0),
            "wind_speed_10m": (wind * 3.6).round(1),
            "boundary_layer_height": blh.round(0),
        }
    )


def _disk(key: tuple) -> Path:
    return CACHE_DIR / f"series_{key[0]}_{key[1]}.pkl"


def _from_disk(key: tuple) -> tuple | None:
    try:
        f = _disk(key)
        if f.exists() and time.time() - f.stat().st_mtime < DISK_MAX_AGE:
            with open(f, "rb") as fh:
                ts, df, meta = pickle.load(fh)
            if meta.get("aqi_method") != "cpcb-avg":  # saved by an older version: recompute the AQI properly
                df = apply_aqi(df)
                meta = {**meta, "aqi_method": "cpcb-avg"}
            return ts, df, meta
    except Exception:
        pass
    return None


def _refresh_bg(lat: float, lon: float, key: tuple) -> None:
    """Stale-while-revalidate: keep serving the old data while new data downloads."""
    if key in _refreshing:
        return
    _refreshing.add(key)

    def run() -> None:
        try:
            with _locks.setdefault(key, threading.Lock()):
                _load(lat, lon, key)
            for cb in on_refresh:
                cb(lat, lon)
        except Exception as e:
            print("Background refresh failed:", e)
        finally:
            _refreshing.discard(key)

    threading.Thread(target=run, daemon=True).start()


def area(lat: float, lon: float) -> tuple:
    """Cache key: a ~11 km cell. The CAMS air-quality model itself works at ~10 km, so moving a few
    kilometres (home -> college) reuses the data already downloaded instead of fetching 3 months again."""
    return (round(lat, 1), round(lon, 1))


def get_series(lat: float, lon: float) -> tuple:
    """Hourly history (~92 days) + forecast (~4 days). Returns (df, meta). Never blocks once data exists."""
    key = area(lat, lon)
    hit = _cache.get(key)
    if hit is None:
        hit = _from_disk(key)
        if hit:
            _cache[key] = hit
    if hit:
        age = time.time() - hit[0]
        retry_live = hit[2].get("simulated") and not FORCE_SIMULATED and age >= RETRY_SIM_SECONDS
        if age >= CACHE_SECONDS or retry_live:
            _refresh_bg(lat, lon, key)
        return hit[1], hit[2]
    with _locks.setdefault(key, threading.Lock()):  # first ever load: parallel requests share one download
        hit = _cache.get(key)
        if hit:
            return hit[1], hit[2]
        return _load(lat, lon, key)


def _load(lat: float, lon: float, key: tuple) -> tuple:
    source, simulated = "Open-Meteo (CAMS air quality + weather)", False
    df = None
    if not FORCE_SIMULATED:
        try:
            df, _ = _fetch_live(lat, lon)
            if df["pm2_5"].notna().sum() < 200:
                df = None
        except Exception as e:
            print(f"Live air data unavailable ({type(e).__name__}: {e}); using simulated data, retrying in 5 min")
            df = None
    if df is None:
        df = simulate(lat, lon)
        source, simulated = "Simulated (offline mode — no live data reachable)", True
    for col in [
        "pm2_5",
        "pm10",
        "carbon_monoxide",
        "nitrogen_dioxide",
        "sulphur_dioxide",
        "ozone",
        "temperature_2m",
        "relative_humidity_2m",
        "wind_speed_10m",
        "boundary_layer_height",
    ]:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.sort_values("time").reset_index(drop=True)
    df[["pm2_5", "pm10"]] = df[["pm2_5", "pm10"]].interpolate(limit_direction="both")
    df = apply_aqi(df)
    meta = {
        "source": source,
        "simulated": simulated,
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "aqi_method": "cpcb-avg",
    }
    _cache[key] = (time.time(), df, meta)
    try:
        with open(_disk(key), "wb") as fh:
            pickle.dump(_cache[key], fh)
    except Exception as e:
        print("Could not save data cache:", e)
    return df, meta


def now_index(df: DataFrame) -> int:
    """Row number of the current hour (the series is indexed 0..n)."""
    now = pd.Timestamp(datetime.now().replace(minute=0, second=0, microsecond=0))
    past = df[df["time"] <= now]
    return int(past.index[-1]) if len(past) else 0


def current(lat: float, lon: float) -> dict:
    """Current AQI, pollutants, weather and cigarette equivalent at a location."""
    df, meta = get_series(lat, lon)
    i = now_index(df)
    row = df.loc[i].to_dict()
    pollutants = []
    for p, name in POLLUTANT_NAMES.items():
        v = row.get(p)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        unit = "µg/m³"
        si = sub_index(p, v)
        pollutants.append(
            {
                "key": p,
                "name": name,
                "value": round(float(v), 1),
                "unit": unit,
                "sub_index": si,
                "band": band(si)["name"],
            }
        )
    aqi = int(row["aqi"]) if row.get("aqi") is not None else None
    prev = df.loc[max(i - 3, 0), "aqi"]
    last24 = df.loc[max(i - 23, 0) : i]
    return {
        "time": str(row["time"]),
        "aqi": aqi,
        "band": band(aqi),
        "dominant": POLLUTANT_NAMES.get(row.get("dominant"), ""),
        "trend_3h": None if prev is None else int(aqi - prev),
        "pollutants": pollutants,
        "weather": {
            "temperature": _num(row.get("temperature_2m")),
            "humidity": _num(row.get("relative_humidity_2m")),
            "wind_kmh": _num(row.get("wind_speed_10m")),
            "boundary_layer_m": _num(row.get("boundary_layer_height")),
        },
        "avg_24h_pm25": round(float(last24["pm2_5"].mean()), 1),
        "co2_note": "Outdoor CO₂ is not measured by air-quality stations; see Indoor Air for CO₂.",
        **meta,
    }


def _num(v: float | None) -> float | None:
    try:
        f = float(v)
        return None if math.isnan(f) else round(f, 1)
    except Exception:
        return None


def current_light(lat: float, lon: float) -> dict:
    """Current AQI only (1 day of data): used for the multi-city comparison so it stays fast."""
    key = ("light", round(lat, 2), round(lon, 2))
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 2 * CACHE_SECONDS:
        return hit[1]
    row, simulated = None, False
    if not FORCE_SIMULATED:
        try:
            aq = _get(AQ_URL, {"latitude": lat, "longitude": lon, "current": AQ_VARS, "timezone": "auto"}, timeout=10)
            row = aq.get("current")
        except Exception:
            row = None
    if not row:
        df = simulate(lat, lon, days_back=2, days_fwd=1)
        row = df.loc[now_index(df)].to_dict()
        simulated = True
    aqi, _ = aqi_from_row(row)
    res = {"aqi": aqi, "band": band(aqi), "pm25": round(float(row.get("pm2_5") or 0), 1), "simulated": simulated}
    _cache[key] = (time.time(), res)
    return res


def now(lat: float, lon: float) -> dict:
    """Fast "right now" reading for the dashboard hero.

    If the 92-day series is already in memory or on disk this is just current() (milliseconds).
    On a cold start (new place, first run) it asks Open-Meteo only for the *current* values
    (two tiny requests in parallel, ~1 s) instead of waiting for the full 92-day download,
    and starts that download in the background so the rest of the dashboard follows.
    """
    key = area(lat, lon)
    if key in _cache or _from_disk(key):
        return current(lat, lon) | {"quick": False}
    hit = _cache.get(("now", *key))
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    threading.Thread(target=get_series, args=(lat, lon), daemon=True).start()
    aq = wx = None
    if not FORCE_SIMULATED:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(2) as ex:
            fa = ex.submit(_get, AQ_URL, {"latitude": lat, "longitude": lon, "current": AQ_VARS, "timezone": "auto"}, 8)
            fw = ex.submit(_get, WX_URL, {"latitude": lat, "longitude": lon, "current": WX_VARS, "timezone": "auto"}, 8)
            try:
                aq = fa.result().get("current")
            except Exception:
                aq = None
            try:
                wx = fw.result().get("current")
            except Exception:
                wx = None
    simulated = not aq
    if simulated:
        df = simulate(lat, lon, days_back=2, days_fwd=1)
        row = df.loc[now_index(df)].to_dict()
    else:
        row = dict(aq) | (wx or {})
    aqi, dom = aqi_from_row(row)
    pollutants = []
    for p, name in POLLUTANT_NAMES.items():
        v = row.get(p)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        si = sub_index(p, v)
        pollutants.append(
            {
                "key": p,
                "name": name,
                "value": round(float(v), 1),
                "unit": "µg/m³",
                "sub_index": si,
                "band": band(si)["name"],
            }
        )
    res = {
        "time": str(row.get("time", datetime.now().isoformat(timespec="minutes"))),
        "aqi": aqi,
        "band": band(aqi),
        "dominant": POLLUTANT_NAMES.get(dom, ""),
        "trend_3h": None,
        "pollutants": pollutants,
        "weather": {
            "temperature": _num(row.get("temperature_2m")),
            "humidity": _num(row.get("relative_humidity_2m")),
            "wind_kmh": _num(row.get("wind_speed_10m")),
            "boundary_layer_m": _num(row.get("boundary_layer_height")),
        },
        "avg_24h_pm25": round(float(row.get("pm2_5") or 0), 1),
        "co2_note": "Outdoor CO₂ is not measured by air-quality stations; see Indoor Air for CO₂.",
        "source": "Simulated (offline mode — no live data reachable)" if simulated else "Open-Meteo (CAMS current)",
        "simulated": simulated,
        "quick": True,
    }
    _cache[("now", *key)] = (time.time(), res)
    return res


def history(lat: float, lon: float, days: int = 30) -> dict:
    """Hourly and daily AQI for the last `days` days."""
    df, meta = get_series(lat, lon)
    i = now_index(df)
    h = df.loc[max(0, i - days * 24) : i]
    daily = (
        h.set_index("time")
        .resample("D")
        .agg({"pm2_5": "mean", "pm10": "mean", "aqi": "mean", "wind_speed_10m": "mean", "temperature_2m": "mean"})
        .dropna()
    )
    hourly_profile = h.groupby(h["time"].dt.hour)["pm2_5"].mean().round(1)
    full = df.loc[:i]
    corr = {}
    for c, label in [
        ("wind_speed_10m", "Wind speed"),
        ("temperature_2m", "Temperature"),
        ("relative_humidity_2m", "Humidity"),
        ("boundary_layer_height", "Mixing height"),
    ]:
        if c in full and full[c].notna().sum() > 50:
            corr[label] = round(float(full["pm2_5"].corr(full[c])), 2)
    weekday = full.groupby(full["time"].dt.dayofweek)["pm2_5"].mean().round(1)
    return {
        "daily": [
            {
                "date": str(d.date()),
                "pm25": round(r.pm2_5, 1),
                "pm10": round(r.pm10, 1),
                "aqi": round(r.aqi),
                "wind": round(r.wind_speed_10m, 1),
                "temp": round(r.temperature_2m, 1),
            }
            for d, r in daily.iterrows()
        ],
        "hourly_profile": [{"hour": int(k), "pm25": float(v)} for k, v in hourly_profile.items()],
        "weekday_profile": [
            {"day": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][int(k)], "pm25": float(v)}
            for k, v in weekday.items()
        ],
        "weather_correlation": corr,
        **meta,
    }


def _live_points(lat: float, lon: float, n: int, span: float) -> list[dict]:
    """Real current PM2.5/PM10 on an n×n grid, in ONE Open-Meteo request (it accepts lists of coordinates)."""
    key = ("grid", round(lat, 2), round(lon, 2), n, span)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    lats, lons = [], []
    for i in range(n):
        for j in range(n):
            lats.append(round(lat - span + 2 * span * i / (n - 1), 4))
            lons.append(round(lon - span + 2 * span * j / (n - 1), 4))
    d = _get(
        AQ_URL,
        {
            "latitude": ",".join(map(str, lats)),
            "longitude": ",".join(map(str, lons)),
            "current": "pm2_5,pm10,nitrogen_dioxide,ozone,carbon_monoxide,sulphur_dioxide",
            "timezone": "auto",
        },
        timeout=12,
    )
    rows = d if isinstance(d, list) else [d]
    pts = []
    for la, lo, r in zip(lats, lons, rows, strict=True):
        cur = (r or {}).get("current") or {}
        if cur.get("pm2_5") is None:
            continue
        aqi, dom = aqi_from_row(cur)
        pts.append(
            {
                "lat": la,
                "lon": lo,
                "aqi": aqi,
                "pm25": round(float(cur["pm2_5"]), 1),
                "dominant": POLLUTANT_NAMES.get(dom, ""),
            }
        )
    if len(pts) < n * n // 2:
        raise RuntimeError("too few grid values")
    _cache[key] = (time.time(), pts)
    return pts


def grid(lat: float, lon: float, n: int = 7, span: float = 0.12) -> dict:
    """AQI around a point for the map and route exposure.

    Live: real CAMS values for every cell (one request), plus a small bump near verified citizen reports.
    Offline: an indicative field seeded by the local reading.
    """
    pts = None
    if not FORCE_SIMULATED:
        try:
            pts = _live_points(lat, lon, n, span)
        except Exception:
            pts = None
    if pts:
        reps = _reports()
        out = []
        for p in pts:
            bump = sum(
                p["aqi"] * 0.15 * math.exp(-((math.hypot(p["lat"] - r["lat"], p["lon"] - r["lon"]) / 0.015) ** 2))
                for r in reps
            )
            out.append({**p, "aqi": round(min(500, p["aqi"] + bump)), "model_aqi": p["aqi"]})
        vals = [p["aqi"] for p in out]
        return {
            "points": out,
            "base_aqi": round(sum(vals) / len(vals)),
            "min_aqi": min(vals),
            "max_aqi": max(vals),
            "span": span,
            "n": n,
            "live": True,
            "simulated": False,
            "method": "Live CAMS air-quality values for each cell (Open-Meteo), raised slightly near citizen reports.",
        }
    base = now(lat, lon)["aqi"] or 150
    out = []
    for i in range(n):
        for j in range(n):
            la = lat - span + 2 * span * i / (n - 1)
            lo = lon - span + 2 * span * j / (n - 1)
            out.append({"lat": round(la, 4), "lon": round(lo, 4), "aqi": round(field(la, lo, lat, lon, base))})
    vals = [p["aqi"] for p in out]
    return {
        "points": out,
        "base_aqi": base,
        "min_aqi": min(vals),
        "max_aqi": max(vals),
        "span": span,
        "n": n,
        "live": False,
        "simulated": True,
        "method": "Offline: indicative field seeded by the local reading and citizen reports.",
    }


def grid_value(la: float, lo: float, g: dict) -> float:
    """AQI at any point from a grid (inverse-distance weighting of the 4 nearest cells)."""
    pts = sorted(g["points"], key=lambda p: (p["lat"] - la) ** 2 + (p["lon"] - lo) ** 2)[:4]
    w = [1 / max(1e-6, math.hypot(p["lat"] - la, p["lon"] - lo)) ** 2 for p in pts]
    return sum(p["aqi"] * x for p, x in zip(pts, w, strict=True)) / sum(w)


def _reports() -> list[dict]:
    from .. import db

    # real reports only: the sample (demo) reports must never change the AQI on the map
    return db.rows("SELECT lat, lon FROM reports WHERE status != 'rejected' AND COALESCE(ai_notes,'') != 'Seed report'")


def field(la: float, lo: float, lat0: float, lon0: float, base: float) -> float:
    """Estimated AQI at a point when the live grid is unavailable: today's AQI with gentle variation,
    a rise near citizen reports and a cleaner park belt. The map labels this as an estimate."""
    from .. import db

    v = base * (1 + 0.12 * math.sin(la * 90) * math.cos(lo * 70) + 0.08 * math.sin((la + lo) * 140))
    # major roads / hotspots modelled as reports: each adds a local bump
    for r in db.rows(
        "SELECT lat, lon FROM reports WHERE status != 'rejected' AND COALESCE(ai_notes,'') != 'Seed report'"
    ):
        d = math.hypot(la - r["lat"], lo - r["lon"])
        v += base * 0.25 * math.exp(-((d / 0.015) ** 2))
    # greener band to the south-west of the centre, typical of park belts
    v -= base * 0.1 * math.exp(-((math.hypot(la - (lat0 - 0.03), lo - (lon0 - 0.02)) / 0.03) ** 2))
    return max(10, min(500, v))


_st_cache: dict = {}


def stations(lat: float, lon: float, radius_deg: float = 0.45) -> dict:
    """Ground monitoring stations near the user, from the World Air Quality Index project (needs a free WAQI_TOKEN).

    WAQI reports each station on the US-EPA AQI scale, so values are labelled that way.
    """
    from ..config import WAQI_TOKEN

    if not WAQI_TOKEN:
        return {
            "enabled": False,
            "items": [],
            "note": "Add a free WAQI_TOKEN to backend/.env (get one at aqicn.org/data-platform/token) to show real "
            "monitoring stations.",
        }
    key = (round(lat, 2), round(lon, 2))
    hit = _st_cache.get(key)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    try:
        r = httpx.get(
            "https://api.waqi.info/map/bounds/",
            timeout=10,
            params={
                "latlng": f"{lat - radius_deg},{lon - radius_deg},{lat + radius_deg},{lon + radius_deg}",
                "token": WAQI_TOKEN,
            },
        )
        d = r.json()
        if d.get("status") != "ok":
            return {"enabled": True, "items": [], "error": f"WAQI: {d.get('data')}"}
        items = []
        for st in d.get("data", []):
            try:
                aqi = int(st["aqi"])
            except (TypeError, ValueError, KeyError):
                continue  # station offline ("-")
            items.append(
                {
                    "name": (st.get("station") or {}).get("name", "Station"),
                    "lat": st["lat"],
                    "lon": st["lon"],
                    "us_aqi": aqi,
                    "time": (st.get("station") or {}).get("time"),
                }
            )
        res = {
            "enabled": True,
            "items": items,
            "scale": "US-EPA AQI",
            "source": "World Air Quality Index project (CPCB and state board stations)",
        }
        _st_cache[key] = (time.time(), res)
        return res
    except Exception as e:
        return {"enabled": True, "items": [], "error": f"Could not reach WAQI ({type(e).__name__})"}
