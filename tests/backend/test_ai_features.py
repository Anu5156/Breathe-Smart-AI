"""Each AI feature with the AI switched ON (fake Groq): uses the model's answer, tags it, and falls back safely."""

import json

from app.services import agents, genai, vision

LAT, LON = 12.97, 77.59


def test_daily_brief_uses_ai_answer(groq):
    groq.reply(
        json.dumps(
            {
                "headline": "Hazy morning, clearer afternoon",
                "why": "Low wind traps smoke.",
                "actions": ["Walk after 3 pm", "Close windows", "N95 outdoors"],
            }
        )
    )
    r = genai.daily_brief(LAT, LON)
    assert r["mode"] == "groq" and r["headline"].startswith("Hazy")
    facts = groq.requests[0]["messages"][-1]["content"]
    assert "Facts (JSON)" in facts and '"aqi"' in facts  # the model receives real numbers


def test_daily_brief_falls_back_when_ai_returns_bad_json(groq):
    groq.reply("this is not json")
    assert genai.daily_brief(LAT, LON)["mode"] == "offline"


def test_quiz_coach_impact_community(groq):
    groq.reply(
        json.dumps({"questions": [{"q": "What is PM2.5?", "options": ["a", "b", "c", "d"], "answer": 0, "why": "x"}]})
    )
    assert genai.quiz()["questions"][0]["q"] == "What is PM2.5?"
    groq.reply(json.dumps({"review": "Good week", "new_habit": "Cycle", "stretch_goal": "No car"}))
    assert genai.coach()["review"] == "Good week"
    groq.reply(json.dumps({"explanation": "You save a lot", "comparison": "like 3 trees", "next_step": "WFH Monday"}))
    res = {
        "before_kg": 2000,
        "after_kg": 1500,
        "saved_pct": 25,
        "car_km_avoided": 900,
        "money_saved_inr": 8000,
        "trees_equivalent": 3,
    }
    assert genai.explain_impact(res, {"wfh_days": 1})["next_step"] == "WFH Monday"
    groq.reply(json.dumps({"summary": "3 burning reports", "action_plan": [], "post": "Join us"}))
    assert genai.community_summary()["summary"] == "3 burning reports"


def test_family_daily_indoor_plans_offline_are_complete():
    assert genai.family_plans(LAT, LON)["plans"]
    assert genai.daily_plan(LAT, LON, {"wake": "06:30", "exercise": "Jog", "exercise_minutes": 30, "commute_km": 10})
    assert genai.indoor_plan(LAT, LON)


def test_tutor_with_ai_gets_live_data(groq):
    groq.reply("Right now it is 24°C with AQI 110.")
    out = genai.tutor("how is the weather today?")
    assert out["mode"] == "groq" and "24°C" in out["answer"]
    assert "LIVE DATA" in groq.requests[0]["messages"][-1]["content"]


def test_alert_text(groq):
    groq.reply("Smog peak at 8 pm: keep windows shut.")
    assert "windows" in genai.alert_text("J1", {"aqi": 320})


def test_assistant_calls_tools_then_answers(groq):
    groq.reply(
        None, tool_calls=[{"id": "t1", "type": "function", "function": {"name": "get_air_quality", "arguments": "{}"}}]
    )
    groq.reply("AQI is moderate; Meera can play 4-6 pm with her inhaler.")
    r = agents.chat("Is it safe for Meera to play outside this evening?", [], "English")
    assert "Meera" in r["answer"]
    assert any(c.get("tool") == "get_air_quality" for step in r["trace"] for c in step.get("calls", []))


def test_assistant_falls_back_offline_when_ai_fails(groq):
    groq.fail(500, {"error": {"message": "server down"}})
    groq.fail(500, {"error": {"message": "server down"}})
    groq.fail(500, {"error": {"message": "server down"}})
    r = agents.chat("What is the AQI now?", [], "English")
    assert "AQI" in r["answer"]


def test_assistant_weather_question_offline():
    r = agents.chat("Will it rain today? Do I need an umbrella?", [], "English")
    assert "Weather now" in r["answer"]


def test_photo_check_with_ai(groq):
    groq.reply(json.dumps({"label": "garbage_burning", "confidence": 0.86, "evidence": "visible flames and smoke"}))
    out = vision.classify(b"\xff\xd8fake-jpeg", "image/jpeg", hint="garbage_burning")
    assert out["label"] == "garbage_burning" and out["model"].endswith("Vision")


def test_photo_check_without_ai():
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (64, 64), (90, 90, 90)).save(buf, "JPEG")
    out = vision.classify(buf.getvalue(), "image/jpeg", hint="dust")
    assert "label" in out
