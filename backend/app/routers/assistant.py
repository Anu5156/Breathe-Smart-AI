"""Chat assistant, emergency help, learning, coach, news and alerts."""

from fastapi import APIRouter, Body, HTTPException

from ..core import add_points, ai_fast, loc, profile
from ..services import agents, alerts, emergency, genai, news, rag

router = APIRouter()

DEFAULT_QUIZ_TOPIC = "air pollution basics"
POINTS_PER_CORRECT_ANSWER = 5


@router.post("/api/assistant/chat")
def chat(body: dict = Body(...)) -> dict:
    """Multi-agent answer with the agents, tools and sources used."""
    msg = (body.get("message") or "").strip()
    if not msg:
        raise HTTPException(400, "Type a question first.")
    lang = body.get("language") or profile().get("language", "en")
    return agents.chat(msg, body.get("history", []), lang)


@router.get("/api/assistant/agents")
def agent_list() -> list[dict]:
    """The specialist agents and their tools."""
    return [{"key": k, "name": v["name"], "role": v["role"], "tools": v["tools"]} for k, v in agents.AGENTS.items()]


@router.get("/api/assistant/emergency")
def emergency_guidance() -> dict:
    """Emergency numbers, danger signs and what to do at today's AQI."""
    return emergency.guidance(*loc())


@router.get("/api/emergency/hospitals")
def emergency_hospitals() -> dict:
    """Nearest hospitals from OpenStreetMap."""
    return emergency.hospitals(*loc())


@router.get("/api/education/quiz")
def quiz(topic: str = DEFAULT_QUIZ_TOPIC, fresh: bool = False) -> dict:
    """Quiz questions; `fresh` asks for a new set right away."""
    if fresh:  # "New quiz" button: the person is waiting for a new set
        return genai.quiz(topic)
    return ai_fast(("quiz", topic), lambda: genai.quiz(topic))


@router.post("/api/education/quiz/complete")
def quiz_done(body: dict = Body(...)) -> dict:
    """Award points for a finished quiz."""
    score = int(body.get("score", 0))
    points = score * POINTS_PER_CORRECT_ANSWER
    add_points(f"Quiz completed ({score} correct)", points)
    return {"points": points}


@router.post("/api/education/tutor")
def tutor(body: dict = Body(...)) -> dict:
    """Explain a question using today's live weather and air."""
    return genai.tutor(body.get("question", ""), body.get("level", "school"))


@router.get("/api/education/docs")
def docs() -> list[dict]:
    """Knowledge-base documents the assistant cites."""
    return rag.documents()


@router.get("/api/coach")
def coach() -> dict:
    """Habit coach message."""
    return ai_fast(("coach",), genai.coach)


@router.get("/api/news")
def get_news(refresh: bool = False) -> dict:
    """Weather and air-quality news from major papers, with short notes."""
    if refresh:
        news.clear_cache()
    return news.news(genai.language_name())


@router.get("/api/alerts")
def get_alerts(ai: bool = False) -> dict:
    """Alerts from the J1–J15 rules."""
    return alerts.evaluate(*loc(), use_llm=ai)
