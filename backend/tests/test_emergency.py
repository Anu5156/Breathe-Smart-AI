"""Emergency help: level follows AQI, danger signs and 112/108 always present, hospitals parsed safely."""

from app.services import emergency


def test_guidance_has_contacts_and_danger_signs():
    g = emergency.guidance(12.97, 77.59)
    assert {c["number"] for c in g["contacts"]} >= {"112", "108"}
    assert g["danger_signs"] and g["steps"]
    assert g["level"] in {"severe", "very_poor", "ready"}


def test_hospitals_parsed_and_sorted(monkeypatch):
    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "elements": [
                    {"lat": 12.70, "lon": 77.40, "tags": {"amenity": "clinic", "name": "Small Clinic"}},
                    {
                        "lat": 12.67,
                        "lon": 77.46,
                        "tags": {"amenity": "hospital", "name": "General Hospital", "emergency": "yes"},
                    },
                    {"lat": 12.66, "lon": 77.45, "tags": {"amenity": "hospital"}},  # no name -> skipped
                ]
            }

    emergency._hcache.clear()
    monkeypatch.setattr(emergency.httpx, "post", lambda *a, **k: R())
    out = emergency.hospitals(12.66, 77.45)
    names = [h["name"] for h in out["items"]]
    assert names[0] == "General Hospital" and "Small Clinic" in names and len(names) == 2
    assert out["items"][0]["directions"].startswith("https://www.google.com/maps/dir/")


def test_hospitals_unreachable_gives_helpful_message(monkeypatch):
    def boom(*a, **k):
        raise emergency.httpx.ConnectError("offline")

    emergency._hcache.clear()
    monkeypatch.setattr(emergency.httpx, "post", boom)
    out = emergency.hospitals(1.0, 1.0)
    assert out["items"] == [] and "Google Maps" in out["error"]
