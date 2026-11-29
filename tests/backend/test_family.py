"""Family Care: condition spelling, honest outdoor hours, full exposure history, safe deletion."""
from app.services import risk


def test_misspelled_conditions_are_recognised():
    assert risk.conditions_of("Astama") == ["asthma"]
    assert "hypertension" in risk.conditions_of("high BP")
    assert risk.conditions_of("anxiety, stress") == []


def test_zero_hours_outdoors_means_zero_dose():
    r = risk.member_risk({"name": "A", "mode": "adult", "conditions": "", "outdoor_hours": 0}, aqi=150, day_aqi=150)
    assert r["dose_today"] == 0


def test_child_with_asthma_scores_higher_than_healthy_adult():
    child = risk.member_risk({"name": "C", "mode": "child", "conditions": "asthma", "outdoor_hours": 3}, 150, 150)
    adult = risk.member_risk({"name": "A", "mode": "adult", "conditions": "none", "outdoor_hours": 3}, 150, 150)
    assert child["score"] > adult["score"]
    assert child["why"]                       # every score explains itself


def test_exposure_history_has_every_day_for_every_member(client):
    data = client.get("/api/family/exposure?days=7").json()
    names = {m["name"] for m in client.get("/api/family/risk").json()["members"]}
    days = {r["day"] for r in data["rows"]}
    assert len(days) >= 6
    for d in days:
        assert {r["name"] for r in data["rows"] if r["day"] == d} == names


def test_add_and_remove_member(client):
    new = client.post("/api/family", json={"name": "Test", "relation": "friend", "age": 30, "mode": "adult",
                                          "conditions": "", "outdoor_hours": 1}).json()
    mid = new.get("id") or new.get("member", {}).get("id")
    assert client.delete(f"/api/family/{mid}").status_code == 200
    assert client.delete(f"/api/family/{mid}").status_code == 404   # already gone -> clear error
