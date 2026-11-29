"""Shared helpers for the API routers: current location, points ledger and instant-then-AI answers."""

import logging
import threading
import time
from collections.abc import Callable, Hashable
from datetime import datetime

from . import db
from .services import genai, llm

log = logging.getLogger("breathesmart")

# ---- instant answers, AI upgrade in the background -------------------------------------------
# A page never waits for the AI: if no AI answer is ready yet, it gets the offline answer at once
# (marked ai_pending) while the AI version is written in a background thread; the page asks again
# a few seconds later and gets the AI version.
_ai_cache: dict[Hashable, tuple[float, dict]] = {}
_ai_running: set[Hashable] = set()
_ai_lock = threading.Lock()


def loc() -> tuple[float, float]:
    """Latitude and longitude of the saved location."""
    here = db.location()
    return here["lat"], here["lon"]


def profile() -> dict:
    """The user's saved profile (lifestyle, language, privacy choices)."""
    return db.get_setting("profile", {})


def add_points(action: str, points: int, co2_kg: float = 0, who: str | None = None) -> None:
    """Record a green action in the points ledger."""
    db.execute(
        "INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
        (who or profile().get("name", "You"), action, points, co2_kg, db.now()),
    )


def brief_key(lat: float, lon: float) -> tuple:
    """Cache key for the daily brief: one AI brief per place per hour."""
    return ("brief", round(lat, 2), round(lon, 2), datetime.now().strftime("%Y-%m-%d %H"))


def ai_fast(key: Hashable, make: Callable[[], dict], ttl: int = 1800) -> dict:
    """Return a cached AI answer, or the offline answer now while the AI answer is prepared in the background."""
    now_t = time.time()
    hit = _ai_cache.get(key)
    if hit and hit[1].get("mode") != "offline" and now_t - hit[0] < ttl:
        return hit[1]
    if not llm.available():
        return make()

    def job() -> None:
        try:
            res = make()
            if res.get("mode") != "offline":
                _ai_cache[key] = (time.time(), res)
        finally:
            with _ai_lock:
                _ai_running.discard(key)

    with _ai_lock:
        if key not in _ai_running:
            _ai_running.add(key)
            threading.Thread(target=job, daemon=True).start()
    if hit:  # an older AI answer is better than an offline one
        return hit[1]
    with genai.offline():
        return make() | {"ai_pending": True}


def forget_briefs() -> None:
    """Drop cached daily briefs (used when the location changes)."""
    for k in [k for k in _ai_cache if isinstance(k, tuple) and k and k[0] == "brief"]:
        _ai_cache.pop(k, None)


def remember(key: Hashable, result: dict) -> None:
    """Store an AI answer produced outside ai_fast (start-up warm-up)."""
    if result.get("mode") != "offline":
        _ai_cache[key] = (time.time(), result)
