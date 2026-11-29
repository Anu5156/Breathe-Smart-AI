"""Unit tests for E7 Clean Route Planning and Spatial Exposure Scorer."""

from app.services import routes


def test_haversine_distance():
    # Distance between New Delhi (28.6139, 77.2090) and Connaught Place (28.6315, 77.2167) ~2.1 km
    d = routes._km(28.6139, 77.2090, 28.6315, 77.2167)
    assert 1.5 < d < 3.0


def test_profile_mappings():
    assert routes.PROFILES["car"] == "routed-car"
    assert routes.PROFILES["bike"] == "routed-bike"
    assert routes.PROFILES["foot"] == "routed-foot"
    assert routes.MODE_PROFILE["walk"] == "foot"
    assert routes.MODE_PROFILE["cycle"] == "bike"
    assert routes.MODE_PROFILE["petrol_car"] == "car"
