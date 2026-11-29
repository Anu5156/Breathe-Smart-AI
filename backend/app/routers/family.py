"""Family members, their risk, protection plans and exposure history."""

from datetime import date

import pandas as pd
from fastapi import APIRouter, Body, HTTPException

from .. import db
from ..core import loc
from ..services import airdata, genai, risk

router = APIRouter()

MEMBER_FIELDS = [
    "name",
    "relation",
    "age",
    "mode",
    "conditions",
    "outdoor_hours",
    "commute_mode",
    "commute_km",
    "school_or_work",
]
DAYTIME_HOURS = (7, 20)
DEFAULT_OUTDOOR_HOURS = 1.0


@router.get("/api/family")
def family() -> list[dict]:
    """All family members."""
    return db.rows("SELECT * FROM members ORDER BY id")


@router.post("/api/family")
def add_member(body: dict = Body(...)) -> dict | None:
    """Add a family member."""
    cols = ",".join(MEMBER_FIELDS)
    marks = ",".join("?" * len(MEMBER_FIELDS))
    mid = db.execute(
        f"INSERT INTO members({cols}, created_at) VALUES({marks}, ?)",
        (*[body.get(f) for f in MEMBER_FIELDS], db.now()),
    )
    return db.one("SELECT * FROM members WHERE id=?", (mid,))


@router.put("/api/family/{mid}")
def edit_member(mid: int, body: dict = Body(...)) -> dict | None:
    """Change some fields of a member (column names come only from MEMBER_FIELDS)."""
    sets = [f for f in MEMBER_FIELDS if f in body]
    if sets:
        assignments = ", ".join(f"{f}=?" for f in sets)
        db.execute(f"UPDATE members SET {assignments} WHERE id=?", (*[body[f] for f in sets], mid))
    return db.one("SELECT * FROM members WHERE id=?", (mid,))


@router.delete("/api/family/{mid}")
def delete_member(mid: int) -> dict:
    """Remove a member and their exposure history."""
    if not db.one("SELECT id FROM members WHERE id=?", (mid,)):
        raise HTTPException(404, "That family member no longer exists.")
    db.execute("DELETE FROM exposure WHERE member_id=?", (mid,))
    db.execute("DELETE FROM members WHERE id=?", (mid,))
    return {"ok": True}


@router.get("/api/family/risk")
def family_risk() -> dict:
    """Risk score and reasons for each member at today's air."""
    return risk.family_risk(*loc())


@router.post("/api/family/plans")
def family_plans() -> dict:
    """Daily protection plan per member (AI-written when available)."""
    return genai.family_plans(*loc())


def _hours_outdoors(member: dict) -> float:
    value = member.get("outdoor_hours")
    return float(value) if value not in (None, "") else DEFAULT_OUTDOOR_HOURS


@router.get("/api/family/exposure")
def exposure(days: int = 14) -> dict:
    """Daily dose per member for the last `days` days, every day filled.

    Built from the real hourly air history at your location (daytime 7:00-20:00 average AQI) times each
    member's usual hours outdoors, so members added today still get a full history.
    """
    df, meta = airdata.get_series(*loc())
    s = df.set_index("time")["aqi"]
    first, last = DAYTIME_HOURS
    s = s[(s.index.hour >= first) & (s.index.hour <= last)]
    daily = s.resample("D").mean().dropna()
    today = pd.Timestamp(date.today())
    daily = daily[(daily.index > today - pd.Timedelta(days=days)) & (daily.index <= today)]
    members = db.rows("SELECT * FROM members ORDER BY id")
    rows = [
        {"day": d.strftime("%Y-%m-%d"), "name": m["name"], "dose": round(a * _hours_outdoors(m)), "avg_aqi": round(a)}
        for d, a in daily.items()
        for m in members
    ]
    return {
        "rows": rows,
        "unit": "AQI-hours (daytime AQI × usual hours outdoors)",
        "simulated": meta.get("simulated", False),
        "method": "Daytime (7:00-20:00) average AQI at your location each day × each member's usual hours outdoors.",
    }
