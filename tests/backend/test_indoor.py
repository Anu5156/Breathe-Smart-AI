"""Unit tests for E8 Indoor Mass-Balance Dynamics, CADR Sizing, and Window Aeration."""

import pytest
from app.services import indoor


def test_purifier_size_cadr_calculation():
    # Room volume 60 m3, target 5 ACH -> CADR = 60 * 5 = 300 m3/h
    res = indoor.purifier_size(60, target_ach=5)
    assert res["cadr_m3h"] == 300
    assert res["room_m3"] == 60
    assert res["target_ach"] == 5
    assert "300 m³/h" in res["advice"]


def test_steady_indoor_mass_balance():
    # Steady indoor with zero source and no purifier: C_in = (P * a * C_out) / (a + k)
    # P=0.8, k=0.2, a=0.6, C_out=100
    # C_in = (0.8 * 0.6 * 100) / (0.6 + 0.2) = 48 / 0.8 = 60
    cin = indoor.steady_indoor(c_out=100, volume=50, ach=0.6, cadr=0, source="none")
    assert cin == pytest.approx(60.0, 0.1)

    # With high CADR purifier (300 m3/h), indoor concentration should drop dramatically
    cin_purified = indoor.steady_indoor(c_out=100, volume=50, ach=0.6, cadr=300, source="none")
    assert cin_purified < 10.0


def test_window_plan_logic():
    hourly = [
        {"time": "2026-11-29T10:00", "pm25": 40},  # < min(indoor, 60) -> open
        {"time": "2026-11-29T11:00", "pm25": 90},  # < indoor but > 60 -> short
        {"time": "2026-11-29T12:00", "pm25": 250},  # severe -> closed
    ]
    plan = indoor.window_plan(hourly, indoor_pm25=100)
    assert plan["hours"][0]["action"] == "open"
    assert plan["hours"][1]["action"] == "short"
    assert plan["hours"][2]["action"] == "closed"
    assert plan["best_hour"]["outdoor_pm25"] == 40


def test_filter_due_calculation():
    # Filter used 1000 hours at 150 ug/m3 avg PM2.5
    # load = 1000 * 1.5 = 1500 load hours, remaining = 4000 - 1500 = 2500
    res = indoor.filter_due(filter_hours=1000, avg_pm25=150, rated_hours=4000)
    assert res["used_load_hours"] == 1500
    assert res["remaining_hours"] == 2500
    assert not res["replace_now"]

    # Filter with remaining < 200 should signal replacement
    res_due = indoor.filter_due(filter_hours=2600, avg_pm25=150, rated_hours=4000)
    assert res_due["replace_now"]
