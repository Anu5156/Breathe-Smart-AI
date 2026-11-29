"""Unit tests for CPCB AQI Calculation, Breakpoints, and Atmospheric Data Processing."""
import pandas as pd
import pytest
from app.services import airdata


def test_sub_index_pm25():
    # Good band: 0-30 ug/m3 -> AQI 0-50
    assert airdata.sub_index("pm2_5", 15) == 25
    assert airdata.sub_index("pm2_5", 30) == 50

    # Satisfactory: 31-60 ug/m3 -> AQI 51-100
    assert 51 <= airdata.sub_index("pm2_5", 45) <= 100

    # Moderate: 61-90 ug/m3 -> AQI 101-200
    assert 101 <= airdata.sub_index("pm2_5", 75) <= 200

    # Poor: 91-120 ug/m3 -> AQI 201-300
    assert 201 <= airdata.sub_index("pm2_5", 105) <= 300

    # Very Poor: 121-250 ug/m3 -> AQI 301-400
    assert 301 <= airdata.sub_index("pm2_5", 200) <= 400

    # Severe: 251-500 ug/m3 -> AQI 401-500
    assert 401 <= airdata.sub_index("pm2_5", 350) <= 500

    # Above max capped
    assert airdata.sub_index("pm2_5", 600) == 500


def test_sub_index_carbon_monoxide_unit_conversion():
    # CO: Open-Meteo gives ug/m3, sub_index divides by 1000 to get mg/m3
    # 2.0 mg/m3 (2000 ug/m3) falls in (1.1, 2.0) -> AQI 51-100
    si = airdata.sub_index("carbon_monoxide", 2000)
    assert si is not None
    assert 51 <= si <= 100


def test_sub_index_none_or_nan():
    assert airdata.sub_index("pm2_5", None) is None
    assert airdata.sub_index("pm2_5", float("nan")) is None


def test_bands_mapping():
    assert airdata.band(25)["name"] == "Good"
    assert airdata.band(75)["name"] == "Satisfactory"
    assert airdata.band(150)["name"] == "Moderate"
    assert airdata.band(250)["name"] == "Poor"
    assert airdata.band(350)["name"] == "Very poor"
    assert airdata.band(450)["name"] == "Severe"
    assert airdata.band(550)["name"] == "Severe"

    # Color and health advisory must be present
    b = airdata.band(250)
    assert b["color"].startswith("#")
    assert len(b["health"]) > 0


def test_aqi_from_row():
    row = {
        "pm2_5": 75.0,     # Moderate (AQI ~150)
        "pm10": 40.0,      # Good
        "nitrogen_dioxide": 20.0,
        "ozone": 30.0,
        "sulphur_dioxide": 15.0,
        "carbon_monoxide": 500.0,
    }
    aqi, dominant = airdata.aqi_from_row(row)
    assert aqi is not None
    assert 100 <= aqi <= 200
    assert dominant == "pm2_5"


def test_simulate_generates_valid_dataframe():
    df = airdata.simulate(28.6139, 77.2090)
    assert isinstance(df, pd.DataFrame)
    assert len(df) > 500
    expected_cols = ["time", "pm2_5", "pm10", "carbon_monoxide", "nitrogen_dioxide", "sulphur_dioxide", "ozone"]
    for col in expected_cols:
        assert col in df.columns
        assert df[col].notna().sum() > 0


def test_cigarette_equivalence_math():
    # 22 ug/m3 of PM2.5 in 24 hours equals 1 cigarette
    pm25_clean = 11.0
    pm25_severe = 220.0
    assert pm25_clean / 22.0 == pytest.approx(0.5, 0.01)
    assert pm25_severe / 22.0 == pytest.approx(10.0, 0.01)
