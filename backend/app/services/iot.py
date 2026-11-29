"""IoT layer: accepts readings from ESP32 devices (or iot/simulator.py) and simulates rooms when none exist.
Smart purifier / ventilation automation rules run on each reading."""

import math
import random
from datetime import datetime, timedelta

from .. import db
from . import airdata, indoor

ROOMS = [
    {"room": "Living room", "volume": 60, "ach": 0.7, "source": "none", "device": "esp32-living"},
    {"room": "Kids room", "volume": 35, "ach": 0.5, "source": "none", "device": "esp32-kids"},
    {"room": "Kitchen", "volume": 25, "ach": 1.2, "source": "cooking_lpg", "device": "esp32-kitchen"},
    {"room": "Bedroom", "volume": 40, "ach": 0.5, "source": "none", "device": "esp32-bedroom"},
]


def _simulated_reading(room: dict, out_pm25: float, hour: int) -> dict:
    dev = db.one("SELECT * FROM devices WHERE room=? AND kind='purifier'", (room["room"],))
    cadr = 300 if dev and dev["state"] == "on" else 0
    src = room["source"]
    if room["room"] == "Kitchen" and hour in (7, 8, 13, 19, 20):
        src = "frying" if hour == 20 else "cooking_lpg"
    elif room["room"] == "Kitchen":
        src = "none"
    if room["room"] == "Living room" and hour in (18, 19):
        src = "incense"
    pm = indoor.steady_indoor(out_pm25, room["volume"], room["ach"], cadr, src)
    occupied = 2 if room["room"] in ("Bedroom", "Kids room") and (hour >= 21 or hour < 7) else 1
    co2 = 420 + occupied * 9000 / (room["volume"] * max(room["ach"], 0.3))
    rnd = random.Random(hash((room["room"], hour, datetime.now().minute // 5)))
    return {
        "device": room["device"],
        "room": room["room"],
        "pm25": round(pm * rnd.uniform(0.92, 1.08), 1),
        "pm10": round(pm * 1.4 * rnd.uniform(0.9, 1.1), 1),
        "co2": round(co2 * rnd.uniform(0.95, 1.05)),
        "temp": round(22 + 2 * math.sin(hour / 24 * 6.28) + rnd.uniform(-0.5, 0.5), 1),
        "humidity": round(48 + rnd.uniform(-6, 8)),
        "source_guess": src,
    }


def latest(lat: float, lon: float) -> dict:
    """Latest reading per room (live sensors, else the model) with ratios and advice."""
    cur = airdata.current(lat, lon)
    out_pm25 = next((p["value"] for p in cur["pollutants"] if p["key"] == "pm2_5"), 100)
    cutoff = (datetime.now() - timedelta(minutes=15)).isoformat(timespec="seconds")
    real = db.rows("SELECT * FROM iot_readings WHERE created_at > ? ORDER BY created_at DESC", (cutoff,))
    rooms, seen = [], set()
    for r in real:
        if r["room"] not in seen:
            seen.add(r["room"])
            rooms.append(r | {"live": True})
    hour = datetime.now().hour
    for room in ROOMS:
        if room["room"] not in seen:
            rooms.append(_simulated_reading(room, out_pm25, hour) | {"live": False})
    for r in rooms:
        r["ratio"] = round(r["pm25"] / out_pm25, 2) if out_pm25 else None
        r["band"] = airdata.band(airdata.sub_index("pm2_5", r["pm25"]))["name"]
        r["co2_advice"] = indoor.co2_advice(r.get("co2"), cur["aqi"] or 0)
        r["source_guess"] = r.get("source_guess") or classify_source(r)
        meta = next((x for x in ROOMS if x["room"] == r["room"]), {"volume": 40})
        r["volume"] = meta["volume"]
    automation = run_automation(rooms)
    return {
        "rooms": rooms,
        "outdoor_pm25": out_pm25,
        "outdoor_aqi": cur["aqi"],
        "automation": automation,
        "simulated": not real,
        "note": "Readings from ESP32 devices when connected; otherwise simulated from the "
        "indoor mass-balance model using live outdoor PM2.5.",
    }


def classify_source(r: dict) -> str:
    """Rule classifier on the sensor signature (E8 extension)."""
    pm, co2 = r.get("pm25") or 0, r.get("co2") or 0
    if r["room"] == "Kitchen" and pm > 150:
        return "cooking_lpg"
    if pm > 200 and co2 < 900:
        return "incense"
    if co2 > 1400:
        return "crowding / poor ventilation"
    return "outdoor infiltration"


def run_automation(rooms: list[dict]) -> list[dict]:
    """Turn purifiers and exhaust fans on or off from room readings."""
    actions = []
    for r in rooms:
        for dev in db.rows("SELECT * FROM devices WHERE room=? AND auto=1", (r["room"],)):
            want = None
            if dev["kind"] == "purifier":
                want = "on" if r["pm25"] > 35 else "off"
            elif dev["kind"] == "exhaust":
                want = "on" if r["pm25"] > 120 else "off"
            if want and want != dev["state"]:
                db.execute("UPDATE devices SET state=? WHERE id=?", (want, dev["id"]))
                actions.append({"device": dev["name"], "action": want, "reason": f"{r['room']} PM2.5 {r['pm25']}"})
    return actions


def ingest(data: dict) -> dict:
    """Save one sensor reading."""
    db.execute(
        "INSERT INTO iot_readings(device, room, pm25, pm10, co2, temp, humidity, created_at) VALUES(?,?,?,?,?,?,?,?)",
        (
            data.get("device", "esp32"),
            data.get("room", "Living room"),
            data.get("pm25"),
            data.get("pm10"),
            data.get("co2"),
            data.get("temp"),
            data.get("humidity"),
            db.now(),
        ),
    )
    return {"ok": True}


def calibration(lat: float, lon: float) -> list[dict]:
    """Compare each live device with the outdoor model when windows are open (I/O ratio drift check)."""
    rows = db.rows("SELECT room, AVG(pm25) pm25, COUNT(*) n FROM iot_readings GROUP BY room")
    out = airdata.current(lat, lon)
    res = []
    for r in rows:
        ratio = r["pm25"] / max(next(p["value"] for p in out["pollutants"] if p["key"] == "pm2_5"), 1)
        res.append(
            {
                "room": r["room"],
                "samples": r["n"],
                "io_ratio": round(ratio, 2),
                "status": "check sensor" if ratio > 1.5 or ratio < 0.1 else "ok",
            }
        )
    return res
