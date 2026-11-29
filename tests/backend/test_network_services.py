"""Place names, routing and news collection with a fake internet."""

from app.services import news, routes

from tests.backend.conftest import FakeResponse


def test_reverse_geocode_falls_back_to_photon(net):
    net.get(
        "photon.komoot.io/reverse",
        FakeResponse(
            {
                "features": [
                    {
                        "properties": {
                            "district": "Kiranagere",
                            "city": "Harohalli",
                            "state": "Karnataka",
                            "country": "India",
                        }
                    }
                ]
            }
        ),
    )
    r = routes.reverse_geocode(12.66, 77.45)
    assert r["label"] == "Kiranagere, Harohalli" and r["state"] == "Karnataka"


def test_reverse_geocode_nominatim(net):
    net.get(
        "nominatim.openstreetmap.org/reverse",
        FakeResponse({"address": {"suburb": "Jayanagar", "city": "Bengaluru", "state": "Karnataka"}}),
    )
    assert routes.reverse_geocode(12.93, 77.58)["label"] == "Jayanagar, Bengaluru"


def test_place_candidates_from_all_services(net):
    net.get(
        "nominatim.openstreetmap.org/search",
        FakeResponse([{"lat": "12.68", "lon": "77.47", "display_name": "Harohalli, Ramanagara", "importance": 0.4}]),
    )
    net.get(
        "photon.komoot.io/api",
        FakeResponse(
            {
                "features": [
                    {"geometry": {"coordinates": [76.64, 12.28]}, "properties": {"name": "Harohalli", "city": "Mysuru"}}
                ]
            }
        ),
    )
    got = routes.geocode("Harohalli", near=(12.66, 77.45))
    assert "Ramanagara" in got["name"] and got["alternatives"]


def test_osrm_routes_parsed(net):
    net.get(
        "routing.openstreetmap.de",
        FakeResponse(
            {
                "routes": [
                    {"geometry": {"coordinates": [[77.45, 12.66], [77.50, 12.70]]}, "distance": 8200, "duration": 900}
                ]
            }
        ),
    )
    out = routes._osrm({"lat": 12.66, "lon": 77.45}, {"lat": 12.70, "lon": 77.50}, "car")
    assert out[0]["km"] == 8.2 and out[0]["coords"][0] == [12.66, 77.45]


RSS = """<rss><channel>
<item><title>Dense fog delays flights at Bengaluru airport - The Hindu</title><link>https://news.google.com/a</link>
<pubDate>Sat, 28 Nov 2026 06:00:00 GMT</pubDate><description>Fog</description>
<source url="https://www.thehindu.com">The Hindu</source></item>
<item><title>Sensex heats up as markets rally - Mint</title><link>https://news.google.com/b</link>
<pubDate>Sat, 28 Nov 2026 06:00:00 GMT</pubDate><source url="https://www.livemint.com">Mint</source></item>
</channel></rss>"""


def test_news_collects_filters_and_summarises(net, groq):
    import json

    net.get("news.google.com", FakeResponse(text=RSS))
    groq.reply(
        json.dumps(
            {
                "relevant": [True],
                "summary": ["Fog this morning", "Drive slowly"],
                "notes": ["Fog delayed flights at Bengaluru airport."],
            }
        )
    )
    news._cache.clear()
    r = news.news()
    titles = [x["title"] for x in r["items"]]
    assert titles == ["Dense fog delays flights at Bengaluru airport"]  # Sensex story removed
    assert r["mode"] == "groq" and r["items"][0]["note"].startswith("Fog delayed")


def test_news_offline_message(net):
    news._cache.clear()
    r = news.news()
    assert r["items"] == [] and "internet" in r["summary"]
