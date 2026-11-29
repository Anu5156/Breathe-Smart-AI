"""AQI follows the CPCB method: sub-index per pollutant, averaged over the official periods, AQI = highest."""

import pandas as pd
from app.services import airdata


def test_sub_index_band_edges():
    assert airdata.sub_index("pm2_5", 30) == 50  # top of Good
    assert airdata.sub_index("pm2_5", 60) == 100  # top of Satisfactory
    assert airdata.sub_index("pm10", 100) == 100
    assert airdata.sub_index("pm2_5", None) is None


def test_carbon_monoxide_converted_from_micrograms():
    # Open-Meteo gives CO in µg/m³; CPCB breakpoints are mg/m³ (1000 µg = 1 mg -> top of Good)
    assert airdata.sub_index("carbon_monoxide", 1000) == 50


def test_aqi_is_the_highest_sub_index():
    aqi, dominant = airdata.aqi_from_row({"pm2_5": 20, "pm10": 40, "ozone": 150})
    assert dominant == "ozone" and aqi == airdata.sub_index("ozone", 150)


def test_ozone_uses_8_hour_average_not_single_hour_peak():
    # a single 1-hour ozone spike must not decide the AQI on its own
    hours = pd.date_range("2026-11-01", periods=24, freq="h")
    ozone = [40.0] * 23 + [200.0]
    df = pd.DataFrame(
        {
            "time": hours,
            "pm2_5": 10.0,
            "pm10": 20.0,
            "ozone": ozone,
            "nitrogen_dioxide": 5.0,
            "sulphur_dioxide": 5.0,
            "carbon_monoxide": 300.0,
        }
    )
    out = airdata.apply_aqi(df)
    spike_alone = airdata.sub_index("ozone", 200)
    assert out["aqi"].iloc[-1] < spike_alone


def test_band_names_follow_cpcb():
    assert airdata.band(45)["name"] == "Good"
    assert airdata.band(150)["name"] == "Moderate"
    assert airdata.band(450)["name"] == "Severe"
