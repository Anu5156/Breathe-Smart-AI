"""Integration tests for FastAPI REST Endpoints."""

from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_api_health_ai_endpoint():
    resp = client.get("/api/health/ai")
    assert resp.status_code == 200
    data = resp.json()
    assert "ok" in data
    assert "providers" in data


def test_api_alerts_rules_endpoint():
    resp = client.get("/api/alerts")
    assert resp.status_code == 200
    data = resp.json()
    assert "alerts" in data
    assert "rules" in data
    assert len(data["rules"]) == 15


def test_api_indoor_purifier_sizing_endpoint():
    resp = client.get("/api/indoor/purifier?volume=60&ach=5")
    assert resp.status_code == 200
    data = resp.json()
    assert data["cadr_m3h"] == 300
    assert data["room_m3"] == 60


def test_api_smartcity_feed():
    resp = client.get("/api/smartcity")
    assert resp.status_code == 200
    data = resp.json()
    assert "location" in data
    assert "reports" in data
