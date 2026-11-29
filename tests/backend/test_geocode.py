"""Place search picks the match nearest the user (many Indian towns share a name)."""

from app.services import routes


def test_nearest_same_name_place_wins(monkeypatch):
    user = (12.66, 77.45)  # Harohalli, Ramanagara
    cands = [
        {"lat": 12.285, "lon": 76.64, "name": "Harohalli, Mysuru, Karnataka", "importance": 0.4},
        {"lat": 12.68, "lon": 77.474, "name": "Harohalli, Ramanagara, Karnataka", "importance": 0.35},
    ]
    monkeypatch.setattr(routes, "_candidates", lambda q, near: [dict(c) for c in cands])
    got = routes.geocode("Harohalli", near=user)
    assert "Ramanagara" in got["name"]
    assert got["km"] < 5
    assert got["alternatives"] and "Mysuru" in got["alternatives"][0]["name"]


def test_no_matches_returns_none(monkeypatch):
    monkeypatch.setattr(routes, "_candidates", lambda q, near: [])
    assert routes.geocode("zzzz-not-a-place", near=(12.9, 77.5)) is None
