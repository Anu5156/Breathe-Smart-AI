"""News tab: only weather and air-quality stories, ranked local-first, from known papers."""

from datetime import UTC, datetime

from app.services import news


def test_weather_and_air_headlines_are_kept():
    for t in [
        "Dense fog delays 40 flights at Bengaluru airport",
        "IMD issues yellow alert for heavy rain in coastal Karnataka",
        "GRAP Stage 3 invoked as Delhi air turns severe",
        "Minimum temperature drops to 13°C in Bengaluru",
    ]:
        assert news.relevant(t), t


def test_headlines_that_only_borrow_a_weather_word_are_dropped():
    for t in [
        "Kohli storms into record books as India win match",
        "Sensex heats up as markets rally",
        "Winter session of Parliament to begin Dec 1",
        "Investment climate improving, says minister",
    ]:
        assert not news.relevant(t), t


def test_rank_prefers_local_stories_and_removes_duplicates():
    when = "Thu, 26 Nov 2026 06:00:00 GMT"
    rows = [
        {
            "title": "Delhi AQI poor again - Hindustan Times",
            "link": "https://www.hindustantimes.com/a",
            "date": when,
            "desc": "",
            "source": "Hindustan Times",
            "source_url": "https://www.hindustantimes.com",
            "kind": "national",
        },
        {
            "title": "Bengaluru fog warning - The Hindu",
            "link": "https://www.thehindu.com/b",
            "date": when,
            "desc": "",
            "source": "The Hindu",
            "source_url": "https://www.thehindu.com",
            "kind": "local",
        },
        {
            "title": "Bengaluru fog warning - The Hindu",
            "link": "https://www.thehindu.com/b2",
            "date": when,
            "desc": "",
            "source": "The Hindu",
            "source_url": "https://www.thehindu.com",
            "kind": "local",
        },
    ]
    out = news.rank(rows, "Bengaluru", "Karnataka")
    assert [x["scope"] for x in out][0] == "local"
    assert len(out) == 2  # duplicate headline removed
    assert out[0]["title"] == "Bengaluru fog warning"  # " - The Hindu" stripped
    assert all(isinstance(x["when"], datetime) and x["when"].tzinfo == UTC for x in out)
