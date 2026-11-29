"""The AI client (Groq REST): text, JSON, tool calling, vision, error handling and failover."""
import json

import pytest

from app.services import llm


def test_generate_text(groq):
    groq.reply("Hello from the model")
    assert llm.generate("Say hello") == "Hello from the model"
    assert llm.last_provider() == "groq"
    assert groq.requests[0]["model"] == llm.GROQ_MODEL


def test_generate_json_mode_parses_and_asks_for_json(groq):
    groq.reply('```json\n{"headline": "Clean morning"}\n```')
    out = llm.generate("Plan the day", json_mode=True)
    assert out == {"headline": "Clean morning"}
    assert groq.requests[0]["response_format"] == {"type": "json_object"}


def test_tool_calling_loop_runs_our_tools(groq):
    groq.reply(None, tool_calls=[{"id": "c1", "type": "function",
                                  "function": {"name": "get_air_quality", "arguments": "{}"}}])
    groq.reply("AQI is 120, moderate.")
    seen = []

    def executor(name, args):
        seen.append(name)
        return {"aqi": 120}
    text, calls = llm.run_tools("system", [], [{"name": "get_air_quality", "description": "x"}], executor)
    assert text == "AQI is 120, moderate."
    assert seen == ["get_air_quality"] and calls[0]["result"] == {"aqi": 120}
    tool_msg = groq.requests[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and json.loads(tool_msg["content"]) == {"aqi": 120}


def test_tool_errors_are_returned_to_the_model(groq):
    groq.reply(None, tool_calls=[{"id": "c1", "type": "function", "function": {"name": "boom", "arguments": "bad json"}}])
    groq.reply("Sorry, that tool failed.")

    def executor(name, args):
        raise RuntimeError("tool crashed")
    text, calls = llm.run_tools("system", [], [{"name": "boom"}], executor)
    assert "failed" in text and calls[0]["result"] == {"error": "tool crashed"}


def test_vision_returns_parsed_json(groq):
    groq.reply('{"label": "garbage_burning", "confidence": 0.8}')
    out = llm.vision(b"\xff\xd8fake", "image/jpeg", "What is in this photo?")
    assert out["label"] == "garbage_burning"
    content = groq.requests[0]["messages"][0]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_rejected_key_pauses_provider(groq):
    groq.fail(401, {"error": {"message": "Invalid API key"}})
    with pytest.raises(llm.LLMUnavailable):
        llm.generate("hi")
    assert not llm.available()                     # circuit breaker: no more calls with a bad key
    with pytest.raises(llm.LLMUnavailable, match="rejected recently"):
        llm.generate("hi again")


def test_long_rate_limit_gives_up_quickly(groq):
    """Groq says 'retry in 30 s': we answer offline at once instead of making the user wait."""
    import time
    groq.fail(429, {"error": {"message": "rate limit"}}, retry_after=30)
    t0 = time.time()
    with pytest.raises(llm.LLMUnavailable, match="rate limit"):
        llm.generate("hi")
    assert time.time() - t0 < 1.5


def test_no_key_configured(monkeypatch):
    monkeypatch.setattr(llm, "GROQ_API_KEY", "")
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "")
    with pytest.raises(llm.LLMUnavailable, match="No AI key"):
        llm.generate("hi")
    assert "No AI key" in llm.ping()["error"]


def test_ping_reports_working_provider(groq):
    groq.reply("OK")
    res = llm.ping()
    assert res["ok"] and res["providers"]["Groq"]["ok"] and res["using"] == "Groq"


def test_parse_json_rejects_garbage():
    with pytest.raises(llm.LLMUnavailable):
        llm.parse_json("not json at all")
