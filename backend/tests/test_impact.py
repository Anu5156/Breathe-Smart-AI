"""Unit tests for E6 Carbon Impact Accounting and What-If Lifestyle Interventions."""
import pytest
from app.services import impact


def test_trip_carbon_accounting_modes():
    # 10 km commute: Walk/Cycle has 0 emission; Metro 0.3 kg; Petrol car 1.7 kg
    walk = impact.trip(10, mode="walk", baseline="petrol_car")
    assert walk["co2_kg"] == 0.0
    assert walk["co2_saved_kg"] == 1.7

    metro = impact.trip(10, mode="metro", baseline="petrol_car")
    assert metro["co2_kg"] == pytest.approx(0.3, 0.05)
    assert metro["co2_saved_kg"] > 1.3

    car = impact.trip(10, mode="petrol_car", baseline="petrol_car")
    assert car["co2_kg"] == pytest.approx(1.7, 0.05)
    assert car["co2_saved_kg"] == 0.0


def test_footprint_calculation():
    profile = {
        "car_km_per_week": 100,
        "vehicle": "petrol_car",
        "kwh_per_month": 200,
        "lpg_cylinders_per_year": 8,
        "diet": "vegetarian",
    }
    fp = impact.footprint(profile)
    assert fp["total_kg"] > 0
    assert fp["per_day_kg"] > 0
    assert len(fp["breakdown"]) == 5


def test_what_if_scenario_modeling():
    profile = {
        "car_km_per_week": 100,
        "vehicle": "petrol_car",
        "kwh_per_month": 250,
        "lpg_cylinders_per_year": 10,
    }
    changes = {
        "wfh_days": 2,          # 2 days work from home -> ~40% transport cut
        "kwh_cut_pct": 20,       # 20% electricity cut
        "induction": True,       # Switch to electric cooking
    }
    res = impact.what_if(profile, changes)
    assert res["saved_kg"] > 0
    assert res["after_kg"] < res["before_kg"]
    assert res["saved_pct"] > 0
