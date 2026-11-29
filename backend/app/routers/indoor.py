"""Indoor air: rooms, sensors, devices, window plan, purifier sizing and air hacks."""

from fastapi import APIRouter, Body, HTTPException

from .. import db
from ..core import loc, profile
from ..services import forecaster, genai, indoor, iot

router = APIRouter()

DEVICE_FIELDS = ("state", "speed", "auto", "filter_hours")


@router.get("/api/indoor")
def indoor_status() -> dict:
    """Room readings, devices with filter life, and the 24-hour window plan."""
    lat, lon = loc()
    st = iot.latest(lat, lon)
    fc = forecaster.forecast(lat, lon)
    avg_in = sum(r["pm25"] for r in st["rooms"]) / len(st["rooms"])
    devices = db.rows("SELECT * FROM devices")
    for d in devices:
        d["filter"] = indoor.filter_due(d["filter_hours"], st["outdoor_pm25"]) if d["kind"] == "purifier" else None
    return st | {"window_plan": indoor.window_plan(fc["hourly"], avg_in), "devices": devices}


@router.post("/api/indoor/plan")
def indoor_plan() -> dict:
    """7-day indoor improvement plan (AI-written when available)."""
    return genai.indoor_plan(*loc())


@router.get("/api/indoor/purifier")
def purifier(volume: float = 40, ach: float = 5) -> dict:
    """Purifier size (CADR) for a room."""
    return indoor.purifier_size(volume, ach)


@router.get("/api/indoor/hacks")
def hacks(volume: float = 40) -> dict:
    """Low-cost indoor air hacks, each with its effect on indoor PM2.5 worked out by the indoor model."""
    st = iot.latest(*loc())
    return indoor.hacks(st["outdoor_pm25"], volume, profile().get("cooking_fuel", "lpg"))


@router.patch("/api/devices/{did}")
def device(did: str, body: dict = Body(...)) -> dict:
    """Switch a device, change its speed or auto mode, or reset its filter."""
    for field in DEVICE_FIELDS:  # column names come only from this fixed list
        if field in body:
            db.execute(f"UPDATE devices SET {field}=? WHERE id=?", (body[field], did))
    found = db.one("SELECT * FROM devices WHERE id=?", (did,))
    if not found:
        raise HTTPException(404, "Device not found")
    return found


@router.post("/api/iot/readings")
def iot_ingest(body: dict = Body(...)) -> dict:
    """Readings from an ESP32 sensor or the simulator."""
    return iot.ingest(body)


@router.get("/api/iot/calibration")
def iot_cal() -> list[dict]:
    """Sensor health and calibration against outdoor data."""
    return iot.calibration(*loc())
