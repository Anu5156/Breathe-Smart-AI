"""Every main screen's API answers correctly with simulated data (no internet, no AI)."""

import io

import pytest

GET = [
    "/api/ping",
    "/api/health",
    "/api/air/now",
    "/api/air/current",
    "/api/air/history?days=30",
    "/api/air/grid",
    "/api/forecast",
    "/api/forecast/windows",
    "/api/forecast/anomalies",
    "/api/brief",
    "/api/weather",
    "/api/assistant/emergency",
    "/api/family/risk",
    "/api/family/exposure",
    "/api/indoor",
    "/api/indoor/purifier?volume=40",
    "/api/habits",
    "/api/carpool",
    "/api/impact/footprint",
    "/api/impact/summary",
    "/api/challenges",
    "/api/community/reports",
    "/api/community/summary",
    "/api/community/hotspots",
    "/api/community/campaigns",
    "/api/community/leaderboard",
    "/api/education/quiz",
    "/api/education/docs",
    "/api/coach",
    "/api/alerts",
    "/api/admin/overview",
    "/api/admin/users",
    "/api/smartcity",
    "/api/export/reports.csv",
    "/api/export/air.csv",
    "/api/iot/calibration",
    "/api/air/stations",
]


@pytest.mark.parametrize("path", GET)
def test_get_endpoints(client, path):
    r = client.get(path)
    assert r.status_code == 200, r.text[:300]


@pytest.mark.parametrize(
    "path,body",
    [
        ("/api/forecast/scenario", {"traffic_pct": -30}),
        ("/api/assistant/chat", {"message": "Is it safe for Meera to play outside this evening? She has asthma."}),
        ("/api/family/plans", None),
        ("/api/indoor/plan", None),
        ("/api/planner/daily", {"wake": "06:30", "exercise": "Jog", "exercise_minutes": 45, "commute_km": 12}),
        ("/api/trips", {"km": 12, "mode": "metro"}),
        ("/api/impact/whatif", {"wfh_days": 2, "switch_km_week": 30, "switch_to": "metro", "explain": True}),
        ("/api/education/tutor", {"question": "what is pm2.5"}),
        ("/api/iot/readings", {"room": "Living room", "pm25": 88, "co2": 900}),
    ],
)
def test_post_endpoints(client, path, body):
    r = client.post(path, json=body) if body is not None else client.post(path)
    assert r.status_code == 200, r.text[:300]


def test_chat_answer_uses_tools(client):
    r = client.post("/api/assistant/chat", json={"message": "What is the AQI now?"}).json()
    assert r["answer"] and "AQI" in r["answer"]


def test_route_compare_works_offline(client, monkeypatch):
    from app.services import routes

    def offline(*a, **k):
        raise RuntimeError("no routing service in tests")

    monkeypatch.setattr(routes, "_osrm", offline)
    r = client.post(
        "/api/routes/compare",
        json={"from": {"lat": 12.90, "lon": 77.50}, "to": {"lat": 12.95, "lon": 77.58}, "mode": "cycle"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["routes"] and body["simulated_routing"] is True


def test_citizen_report_with_photo_then_verify(client):
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (120, 120), (120, 120, 125)).save(buf, "JPEG")
    rep = client.post(
        "/api/community/reports",
        data={"kind": "garbage_burning", "description": "burning leaves"},
        files={"image": ("s.jpg", buf.getvalue(), "image/jpeg")},
    ).json()
    assert rep["id"]
    r = client.patch(f"/api/community/reports/{rep['id']}", json={"status": "verified"})
    assert r.status_code == 200


def test_unknown_member_delete_is_404(client):
    assert client.delete("/api/family/999999").status_code == 404
