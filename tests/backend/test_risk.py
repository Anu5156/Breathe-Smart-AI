"""Unit tests for E5 Personal Risk Scorer and Family Vulnerability Model."""

from app.services import risk


def test_conditions_nlp_parser():
    # Test free-text condition detection including spelling slips
    assert "asthma" in risk.conditions_of("Mild astama and wheezing")
    assert "hypertension" in risk.conditions_of("High blood pressure")
    assert "heart" in risk.conditions_of("Cardiac patient with angina")
    assert "copd" in risk.conditions_of("Chronic bronchitis")
    assert len(risk.conditions_of("Healthy and fit")) == 0


def test_member_risk_child_vulnerability():
    child = {
        "id": 1,
        "name": "Meera",
        "age": 6,
        "mode": "child",
        "conditions": "asthma",
        "outdoor_hours": 2.0,
    }
    # During severe AQI = 350
    r = risk.member_risk(child, aqi=350, day_aqi=300, peak_aqi=400)
    assert r["level"] in ("high", "very high")
    assert "N95" in r["mask"]
    assert r["outdoor_ok"] is False
    assert len(r["tips"]) > 0


def test_member_risk_healthy_adult_low_aqi():
    adult = {
        "id": 2,
        "name": "Arjun",
        "age": 28,
        "mode": "adult",
        "conditions": "none",
        "outdoor_hours": 1.0,
    }
    # During good air AQI = 45
    r = risk.member_risk(adult, aqi=45, day_aqi=45, peak_aqi=50)
    assert r["level"] == "low"
    assert r["mask"] == "Not needed"
    assert r["outdoor_ok"] is True
