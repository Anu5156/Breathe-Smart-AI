"""Actions a person takes in the app: settings, location, family edits, habits, devices, campaigns, admin, exports."""

import pytest
from app.services import routes


def test_home_page_and_ai_status(client):
    assert "BreatheSmart" in client.get("/").text
    assert client.get("/api/health/ai").json()["ok"] is False  # no key in tests -> clearly reported


def test_settings_update_merges(client):
    client.put("/api/settings", json={"profile": {"name": "Anushka", "language": "kn"}})
    s = client.get("/api/settings").json()
    assert s["profile"]["name"] == "Anushka" and s["profile"]["language"] == "kn"
    assert "pm25_threshold" in s["alert_prefs"]


def test_detect_location_saves_and_reads_air(client, monkeypatch):
    monkeypatch.setattr(
        routes, "reverse_geocode", lambda la, lo: {"label": "Kiranagere, Harohalli", "city": "Harohalli"}
    )
    r = client.post("/api/location/detect", json={"lat": 12.663, "lon": 77.454, "accuracy": 30})
    assert r.status_code == 200 and r.json()["aqi"] > 0
    assert abs(client.get("/api/settings").json()["location"]["lat"] - 12.663) < 1e-6


@pytest.mark.parametrize("body", [{}, {"lat": "x", "lon": 1}, {"lat": 120, "lon": 10}])
def test_detect_location_rejects_bad_input(client, body):
    assert client.post("/api/location/detect", json=body).status_code == 400


def test_coarse_location_privacy(client, monkeypatch):
    monkeypatch.setattr(routes, "reverse_geocode", lambda la, lo: None)
    client.put("/api/settings", json={"profile": {"coarse_location": True}})
    client.post("/api/location/detect", json={"lat": 12.66345, "lon": 77.45478})
    loc = client.get("/api/settings").json()["location"]
    assert loc["lat"] == 12.66 and loc["lon"] == 77.45
    client.put("/api/settings", json={"profile": {"coarse_location": False}})


def test_ip_location_uses_forwarded_address(client, monkeypatch):
    from app.services import geoip

    seen = {}

    def fake(ip=None):
        seen["ip"] = ip
        return {"lat": 12.97, "lon": 77.59, "city": "Bengaluru", "source": "ip", "accuracy_m": 10000}

    monkeypatch.setattr(geoip, "locate_by_ip", fake)
    monkeypatch.setattr(routes, "reverse_geocode", lambda la, lo: None)
    r = client.post("/api/location/ip", headers={"x-forwarded-for": "49.207.1.2, 10.0.0.1"})
    assert r.status_code == 200 and seen["ip"] == "49.207.1.2"


def test_ip_location_failure_is_explained(client, monkeypatch):
    from app.services import geoip

    monkeypatch.setattr(geoip, "locate_by_ip", lambda ip=None: None)
    r = client.post("/api/location/ip")
    assert r.status_code == 503 and "Settings" in r.json()["detail"]


def test_place_search(client, monkeypatch):
    monkeypatch.setattr(
        routes, "geocode", lambda q, near=None: {"lat": 1, "lon": 2, "name": q} if q == "Mysuru" else None
    )
    assert client.get("/api/geocode", params={"q": "Mysuru"}).json()["name"] == "Mysuru"
    assert client.get("/api/geocode", params={"q": "nowhere"}).status_code == 404


def test_edit_member(client):
    m = client.get("/api/family").json()[0]
    r = client.put(f"/api/family/{m['id']}", json={"outdoor_hours": 4}).json()
    assert r["outdoor_hours"] == 4


def test_habit_toggle_adds_and_undoes_points(client):
    first = client.post("/api/habits/metro_or_bus").json()
    second = client.post("/api/habits/metro_or_bus").json()
    assert first != second
    assert client.post("/api/habits/not_a_habit").status_code == 404


def test_smart_device_control(client):
    dev = client.get("/api/indoor").json()["devices"][0]
    r = client.patch(f"/api/devices/{dev['id']}", json={"state": "on", "speed": 3}).json()
    assert r["state"] == "on" and r["speed"] == 3


def test_trips_listing(client):
    client.post("/api/trips", json={"km": 5, "mode": "cycle"})
    t = client.get("/api/trips").json()
    assert t["trips"] and t["mode_share_km"].get("cycle", 0) >= 5


def test_campaign_create_and_join(client):
    c = client.post("/api/community/campaigns", json={"title": "Tree drive", "kind": "plantation", "goal": 10}).json()
    joined = client.post(f"/api/community/campaigns/{c['id']}/join").json()
    assert joined["volunteers"] == 1
    assert client.post("/api/community/campaigns/99999/join").status_code == 404


def test_hotspots_with_and_without_samples(client):
    assert isinstance(client.get("/api/community/hotspots").json(), (list, dict))
    assert isinstance(client.get("/api/community/hotspots?samples=true").json(), (list, dict))


def test_quiz_complete_gives_points(client):
    assert client.post("/api/education/quiz/complete", json={"score": 4}).json()["points"] == 20
    assert client.get("/api/education/quiz?fresh=true").json()["questions"]


def test_admin_changes_role(client):
    u = client.get("/api/admin/users").json()[0]
    assert client.patch(f"/api/admin/users/{u['id']}", json={"role": "school"}).json()["role"] == "school"


@pytest.mark.parametrize("kind", ["reports", "ledger", "exposure", "trips", "air"])
def test_csv_exports(client, kind):
    r = client.get(f"/api/export/{kind}.csv")
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]


def test_unknown_export_404(client):
    assert client.get("/api/export/secrets.csv").status_code == 404


def test_news_and_hospitals_endpoints_offline(client, net):
    from app.services import emergency, news

    news._cache.clear()
    emergency._hcache.clear()
    assert client.get("/api/news?refresh=true").json()["items"] == []
    assert client.get("/api/emergency/hospitals").json()["items"] == []


def test_cities_comparison(client):
    assert client.get("/api/air/cities").status_code == 200
