"""Health checks, settings and location."""

import threading

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import HTMLResponse

from .. import db
from ..core import forget_briefs, profile
from ..services import airdata, alerts, forecaster, geoip, llm, routes

router = APIRouter()

PRIVATE_PREFIXES = ("127.", "10.", "192.168.", "172.")
LOCAL_HOSTS = ("::1", "localhost", "testclient")


@router.get("/", include_in_schema=False)
def home() -> HTMLResponse:
    """Friendly page for http://127.0.0.1:8000 so the backend never shows a bare 'Not Found'."""
    ai = llm.provider_name() or "offline mode"
    return HTMLResponse(f"""<!doctype html><title>BreatheSmart AI backend</title>
<body style="font-family:system-ui;max-width:640px;margin:48px auto;color:#18222E;line-height:1.6">
<h1 style="margin:0">BreatheSmart AI backend is running</h1>
<p>AI: <b>{ai}</b> · Location: <b>{db.location().get("city", "")}</b></p>
<ul>
<li><a href="http://localhost:5173">Open the app</a>
(start it with <code>npm run dev</code> in the frontend folder)</li>
<li><a href="/api/health/ai">Test the AI connection</a></li>
<li><a href="/api/health">Backend health</a></li>
<li><a href="/docs">All API endpoints</a></li>
</ul></body>""")


@router.get("/api/ping")
def ping() -> dict:
    """Instant check used by the hosting service to see that the server is up."""
    return {"ok": True}


@router.get("/api/health")
def health() -> dict:
    """Server status, AI provider and where the air data comes from."""
    here = db.location()
    cur = airdata.now(here["lat"], here["lon"])  # fast; never waits for the 3-month download
    return {
        "ok": True,
        "ai": (llm.provider_name() or "offline").lower(),
        "model": llm.provider_name(),
        "data_source": cur["source"],
        "simulated": cur["simulated"],
        "location": here,
    }


@router.get("/api/health/ai")
def health_ai() -> dict:
    """Live AI provider check: shows the exact problem if the assistant is not using AI."""
    return llm.ping()


@router.get("/api/settings")
def get_settings() -> dict:
    """Saved location, profile and alert preferences."""
    default_alerts = {"pm25_threshold": 90, "enabled": [r[0] for r in alerts.RULES]}
    return {
        "location": db.location(),
        "profile": profile(),
        "alert_prefs": db.get_setting("alert_prefs", default_alerts),
    }


@router.put("/api/settings")
def put_settings(body: dict = Body(...)) -> dict:
    """Merge the given sections into the saved settings."""
    for k in ("location", "profile", "alert_prefs"):
        if k in body:
            cur = db.location() if k == "location" else db.get_setting(k, {})
            db.set_setting(k, {**cur, **body[k]})
    return get_settings()


@router.post("/api/location/detect")
def detect_location(body: dict = Body(...)) -> dict:
    """Use the device's position: save it, name the area in the background and read the air there."""
    try:
        lat, lon = float(body["lat"]), float(body["lon"])
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(400, "Send lat and lon from the browser's location.") from e
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise HTTPException(400, "Those coordinates are not valid.")
    if profile().get("coarse_location"):
        lat, lon = round(lat, 2), round(lon, 2)  # ~1 km, as chosen in Settings → Privacy
    old = db.location()
    src = body.get("source") if body.get("source") in ("ip", "device") else "device"
    db.set_setting(
        "location",
        {
            "lat": lat,
            "lon": lon,
            "city": body.get("label") or f"{lat:.3f}, {lon:.3f}",
            "source": src,
            "accuracy_m": body.get("accuracy"),
            "updated": db.now(),
            "place": {},
        },
    )

    def name_place() -> None:  # the area name arrives a moment later; nobody waits for the map service
        place = routes.reverse_geocode(lat, lon)
        cur_loc = db.location()
        same = abs(cur_loc["lat"] - lat) < 1e-6 and abs(cur_loc["lon"] - lon) < 1e-6
        if place and place.get("label") and same:
            db.set_setting("location", {**cur_loc, "city": place["label"], "place": place})

    threading.Thread(target=name_place, daemon=True).start()
    # keep the demo's sample community reports around the user (real reports stay where they were filed)
    db.execute(
        "UPDATE reports SET lat = lat + ?, lon = lon + ? WHERE ai_notes = 'Seed report'",
        (lat - old["lat"], lon - old["lon"]),
    )
    forget_briefs()  # new place: write a new brief
    # answer quickly with the current reading; history download and forecast training run in the background
    cur = airdata.now(lat, lon)
    threading.Thread(
        target=lambda: (forecaster.forecast(lat, lon), forecaster.anomalies(lat, lon)), daemon=True
    ).start()
    return {"location": db.location(), "aqi": cur["aqi"], "band": cur["band"]["name"], "simulated": cur["simulated"]}


def _client_ip(request: Request) -> str | None:
    """Visitor address; behind Netlify / Render it is in these headers, not in the connection itself."""
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    client = request.headers.get("x-nf-client-connection-ip") or forwarded
    client = client or (request.client.host if request.client else None)
    if not client or client.startswith(PRIVATE_PREFIXES) or client in LOCAL_HOSTS:
        return None
    return client


@router.post("/api/location/ip")
def detect_by_ip(request: Request) -> dict:
    """Backup when the browser can't share a precise position: city-level location from the connection."""
    found = geoip.locate_by_ip(_client_ip(request))
    if not found:
        raise HTTPException(
            503, "Could not estimate your location from the internet connection. Set your city in Settings."
        )
    return detect_location(
        {
            "lat": found["lat"],
            "lon": found["lon"],
            "accuracy": found["accuracy_m"],
            "label": found["city"],
            "source": "ip",
        }
    )


@router.get("/api/geocode")
def geocode(q: str) -> dict:
    """Search for a place by name."""
    r = routes.geocode(q)
    if not r:
        raise HTTPException(404, "Place not found. Check the spelling or pick on the map.")
    return r
