"""Live data parsing with a fake internet: Open-Meteo air + weather, multi-point grid, stations, IP location."""

import pandas as pd
from app.services import airdata, geoip, weather

from tests.backend.conftest import FakeResponse


def _hourly(n=72):
    t = pd.date_range(pd.Timestamp.now().normalize() - pd.Timedelta(hours=48), periods=n, freq="h")
    return [x.strftime("%Y-%m-%dT%H:%M") for x in t]


def test_fetch_live_merges_air_and_weather(net):
    times = _hourly()
    net.get(
        "air-quality-api",
        FakeResponse(
            {
                "timezone": "Asia/Kolkata",
                "hourly": {
                    "time": times,
                    "pm2_5": [40.0] * len(times),
                    "pm10": [80.0] * len(times),
                    "carbon_monoxide": [400.0] * len(times),
                    "nitrogen_dioxide": [20.0] * len(times),
                    "sulphur_dioxide": [5.0] * len(times),
                    "ozone": [30.0] * len(times),
                },
            }
        ),
    )
    net.get(
        "api.open-meteo.com",
        FakeResponse(
            {
                "hourly": {
                    "time": times,
                    "temperature_2m": [22.0] * len(times),
                    "relative_humidity_2m": [60] * len(times),
                    "wind_speed_10m": [5.0] * len(times),
                }
            }
        ),
    )
    df, tz = airdata._fetch_live(12.97, 77.59)
    assert tz == "Asia/Kolkata" and len(df) == 72
    assert {"pm2_5", "temperature_2m", "boundary_layer_height"} <= set(df.columns)


def test_quick_reading_uses_current_values(net, monkeypatch):
    monkeypatch.setattr(airdata, "FORCE_SIMULATED", False)
    airdata._cache.clear()
    net.get("air-quality-api", FakeResponse({"current": {"time": "2026-11-29T10:00", "pm2_5": 70.0, "pm10": 110.0}}))
    net.get("api.open-meteo.com", FakeResponse({"current": {"temperature_2m": 24.0, "wind_speed_10m": 6.0}}))
    monkeypatch.setattr(airdata, "get_series", lambda *a, **k: None)  # background download not needed here
    r = airdata.now(10.0, 10.0)
    assert r["quick"] and not r["simulated"] and r["aqi"] > 0 and r["weather"]["temperature"] == 24.0


def test_live_grid_one_request_many_points(net, monkeypatch):
    monkeypatch.setattr(airdata, "FORCE_SIMULATED", False)
    airdata._cache.clear()

    def many(url, kwargs):
        n = len(kwargs["params"]["latitude"].split(","))
        return FakeResponse([{"current": {"pm2_5": 20.0 + i, "pm10": 40.0}} for i in range(n)])

    net.get("air-quality-api", many)
    g = airdata.grid(11.0, 11.0, n=5, span=0.1)
    assert g["live"] and len(g["points"]) == 25 and g["min_aqi"] <= g["max_aqi"]


def test_monitoring_stations(net, monkeypatch):
    from app import config

    monkeypatch.setattr(config, "WAQI_TOKEN", "t")
    airdata._st_cache.clear()
    net.get(
        "api.waqi.info",
        FakeResponse(
            {
                "status": "ok",
                "data": [
                    {
                        "lat": 12.9,
                        "lon": 77.5,
                        "aqi": "88",
                        "station": {"name": "Jayanagar", "time": "2026-11-29T09:00"},
                    },
                    {"lat": 12.8, "lon": 77.4, "aqi": "-", "station": {"name": "Offline station"}},
                ],
            }
        ),
    )
    s = airdata.stations(12.9, 77.5)
    assert s["enabled"] and [x["name"] for x in s["items"]] == ["Jayanagar"]


def test_stations_need_a_token():
    assert airdata.stations(12.9, 77.5)["enabled"] is False


def test_weather_snapshot_from_open_meteo(net):
    weather._cache.clear()
    times = _hourly(48)
    days = [t[:10] for t in times[::24]]
    net.get(
        "api.open-meteo.com",
        FakeResponse(
            {
                "current": {
                    "time": times[24],
                    "temperature_2m": 23.0,
                    "apparent_temperature": 24.0,
                    "relative_humidity_2m": 70,
                    "wind_speed_10m": 8.0,
                    "wind_direction_10m": 90,
                    "wind_gusts_10m": 15.0,
                    "precipitation": 0,
                    "weather_code": 2,
                    "is_day": 1,
                    "uv_index": 4,
                    "visibility": 9000,
                    "pressure_msl": 1012,
                    "cloud_cover": 40,
                },
                "hourly": {
                    "time": times,
                    "temperature_2m": [22.0] * 48,
                    "precipitation_probability": [10] * 48,
                    "weather_code": [2] * 48,
                    "is_day": [1] * 48,
                    "uv_index": [3] * 48,
                    "visibility": [9000] * 48,
                },
                "daily": {
                    "time": days,
                    "weather_code": [2] * len(days),
                    "temperature_2m_max": [29.0] * len(days),
                    "temperature_2m_min": [18.0] * len(days),
                    "precipitation_probability_max": [20] * len(days),
                    "precipitation_sum": [0.0] * len(days),
                    "uv_index_max": [6] * len(days),
                    "wind_speed_10m_max": [12.0] * len(days),
                    "sunrise": [d + "T06:20" for d in days],
                    "sunset": [d + "T17:55" for d in days],
                },
            }
        ),
    )
    snap = weather.snapshot(1.5, 1.5)
    assert snap["now"]["temp_c"] == 23.0 and snap["today"]["max"] == 29.0


def test_ip_location_two_services(net):
    net.get("ipapi.co", FakeResponse({"error": True}))
    net.get(
        "ipwho.is",
        FakeResponse(
            {"success": True, "latitude": 12.66, "longitude": 77.45, "city": "Harohalli", "region": "Karnataka"}
        ),
    )
    loc = geoip.locate_by_ip("49.207.0.1")
    assert loc["city"] == "Harohalli, Karnataka" and loc["source"] == "ip"


def test_ip_location_unavailable(net):
    assert geoip.locate_by_ip() is None
