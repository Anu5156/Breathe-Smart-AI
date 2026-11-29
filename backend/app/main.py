"""BreatheSmart AI — FastAPI application: middleware, start-up warm-up and the API routers."""

import logging
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import db
from .config import UPLOAD_DIR
from .core import _ai_cache, ai_fast, brief_key, loc, log, remember
from .routers import admin, air, assistant, community, family, indoor, lifestyle, system
from .services import airdata, forecaster, genai, llm, news

__all__ = ["app", "ai_fast", "_ai_cache"]

SLOW_REQUEST_MS = 1000

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def _refresh_forecast(lat: float, lon: float) -> None:
    forecaster.forecast(lat, lon)
    forecaster.anomalies(lat, lon)


def _warm_up() -> None:
    """Download data, train the forecaster and write the first AI texts, so the first page is fast."""
    try:
        news.place()  # turn raw coordinates into a place name
    except Exception:
        log.info("Place name lookup skipped", exc_info=True)
    try:
        _refresh_forecast(*loc())
    except Exception as e:
        log.warning("Warm-up skipped: %s", e)
    if not llm.available():
        return
    # one after another, to stay within the AI rate limit
    lat, lon = loc()
    jobs = (
        (brief_key(lat, lon), lambda: genai.daily_brief(lat, lon)),
        (("quiz", "air pollution basics"), lambda: genai.quiz("air pollution basics")),
        (("coach",), genai.coach),
    )
    try:
        for key, make in jobs:
            remember(key, make())
    except Exception as e:
        log.warning("AI warm-up skipped: %s", e)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Create the database, start the background warm-up, and re-forecast after every data refresh."""
    db.init()
    threading.Thread(target=_warm_up, daemon=True).start()
    airdata.on_refresh.append(_refresh_forecast)
    yield


app = FastAPI(title="BreatheSmart AI", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")


@app.middleware("http")
async def timing(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Adds the response time as a header and logs requests slower than one second."""
    t0 = time.perf_counter()
    response = await call_next(request)
    ms = int((time.perf_counter() - t0) * 1000)
    response.headers["X-Response-Time-ms"] = str(ms)
    if ms > SLOW_REQUEST_MS:
        log.info("[slow] %s %s took %.1f s", request.method, request.url.path, ms / 1000)
    return response


for module in (system, air, assistant, family, indoor, lifestyle, community, admin):
    app.include_router(module.router)
