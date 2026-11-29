"""Indoor air hacks: every effect comes from the indoor model, and the API checks its inputs."""

from app.routers.community import _photo_extension
from app.services import indoor


def test_every_hack_has_a_computed_effect():
    res = indoor.hacks(120, 40, "lpg")
    assert res["baseline"] > 0
    assert {h["key"] for h in res["hacks"]} == {"seal", "box_fan", "exhaust", "wet_mop", "no_incense", "hepa"}
    for h in res["hacks"]:
        assert h["before"] > 0 and h["after"] >= 0
        assert h["drop_pct"] == round(100 * (h["before"] - h["after"]) / h["before"])
        assert h["how"] and h["cost"]
    assert "mass balance" in res["method"].lower()


def test_purifier_and_box_fan_cut_indoor_pm25_the_most():
    top_two = {h["key"] for h in indoor.hacks(150, 40, "lpg")["hacks"][:2]}
    assert top_two == {"hepa", "box_fan"}


def test_hepa_hack_matches_the_steady_state_model():
    res = indoor.hacks(100, 50, "induction")  # induction: no cooking smoke, so only outdoor air counts
    hepa = next(h for h in res["hacks"] if h["key"] == "hepa")
    expected = indoor.steady_indoor(100, 50, indoor.LEAKY_ACH, cadr=5 * 50)
    assert abs(hepa["after"] - round(expected, 1)) < 0.11


def test_sealing_alone_is_flagged_when_cooking_smoke_gets_trapped():
    seal = next(h for h in indoor.hacks(60, 40, "biomass")["hacks"] if h["key"] == "seal")
    assert seal["drop_pct"] < 0 and "exhaust" in seal["note"].lower()


def test_sealing_helps_when_the_pollution_comes_from_outside():
    seal = next(h for h in indoor.hacks(200, 40, "induction")["hacks"] if h["key"] == "seal")
    assert seal["drop_pct"] > 0 and seal["note"] is None


def test_combined_low_cost_hacks_beat_any_single_free_hack():
    res = indoor.hacks(120, 40, "lpg")
    free = [h["drop_pct"] for h in res["hacks"] if h["cost"].startswith("₹0")]
    assert res["combined_low_cost"]["drop_pct"] > max(free)


def test_plants_myth_is_explained():
    assert "plants" in indoor.hacks(100)["myth"].lower()


def test_hacks_endpoint_uses_room_volume(client):
    small = client.get("/api/indoor/hacks?volume=20").json()
    large = client.get("/api/indoor/hacks?volume=120").json()
    assert small["room_m3"] == 20 and large["room_m3"] == 120
    assert small["hacks"] and large["hacks"]


def test_photo_extension_is_whitelisted():
    assert _photo_extension("smoke.PNG") == "png"
    assert _photo_extension("../../evil.py") == "jpg"
    assert _photo_extension("noextension") == "jpg"


def test_unknown_role_is_rejected(client):
    uid = client.get("/api/admin/users").json()[0]["id"]
    assert client.patch(f"/api/admin/users/{uid}", json={"role": "hacker"}).status_code == 400


def test_missing_device_and_report_return_404(client):
    assert client.patch("/api/devices/does-not-exist", json={"state": "on"}).status_code == 404
    assert client.patch("/api/community/reports/999999", json={"status": "verified"}).status_code == 404
