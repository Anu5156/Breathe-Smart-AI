"""Pages never wait for the AI: an instant offline answer first, the AI version swapped in later."""

from app import main
from app.services import genai, llm


def test_offline_answer_when_ai_is_off():
    res = main.ai_fast(("test", 1), lambda: {"mode": "offline", "text": "x"})
    assert res["mode"] == "offline"


def test_instant_answer_while_ai_is_writing(monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    main._ai_cache.pop(("test", 2), None)

    def make():
        return {"mode": "groq" if genai._ai() else "offline"}

    res = main.ai_fast(("test", 2), make)
    assert res["mode"] == "offline" and res.get("ai_pending") is True  # answered at once, AI version on its way


def test_tutor_uses_live_weather_offline():
    out = genai.tutor("how is the weather today?")
    assert out["mode"] == "offline"
    assert "live" in out and "weather" in out["live"]
