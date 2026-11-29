"""Admin overview, user roles, the smart-city feed and CSV exports."""

import csv
import io

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse

from .. import db
from ..core import loc
from ..services import airdata, forecaster, iot
from .community import hotspots

router = APIRouter()

ROLES = (
    "citizen",
    "family_admin",
    "school",
    "college",
    "workplace",
    "rwa",
    "ngo",
    "community",
    "municipal",
    "super_admin",
)
EXPORT_QUERIES = {
    "reports": "SELECT id, kind, description, lat, lon, ai_label, ai_confidence, status, created_at FROM reports",
    "ledger": "SELECT * FROM ledger",
    "exposure": "SELECT e.day, m.name, e.dose, e.avg_aqi FROM exposure e JOIN members m ON m.id=e.member_id",
    "trips": "SELECT * FROM trips",
}


def _count(sql: str) -> int:
    return db.one(sql)["n"]


def _co2_saved() -> float:
    return round(db.one("SELECT COALESCE(SUM(co2_kg),0) c FROM ledger")["c"], 1)


@router.get("/api/admin/overview")
def admin_overview() -> dict:
    """Air, reports, campaigns, sensors and anomalies for institution admins."""
    lat, lon = loc()
    cur = airdata.current(lat, lon)
    return {
        "aqi": cur["aqi"],
        "band": cur["band"]["name"],
        "data_source": cur["source"],
        "simulated": cur["simulated"],
        "last_fetch": cur["fetched_at"],
        "users": _count("SELECT COUNT(*) n FROM users"),
        "members": _count("SELECT COUNT(*) n FROM members"),
        "reports_by_status": db.rows("SELECT status, COUNT(*) n FROM reports GROUP BY status"),
        "reports_by_kind": db.rows("SELECT kind, COUNT(*) n FROM reports GROUP BY kind"),
        "campaigns": _count("SELECT COUNT(*) n FROM campaigns"),
        "volunteers": _count("SELECT COALESCE(SUM(volunteers),0) n FROM campaigns"),
        "co2_saved_kg": _co2_saved(),
        "sensor_health": iot.calibration(lat, lon),
        "anomalies": forecaster.anomalies(lat, lon)["events"][:5],
    }


@router.get("/api/admin/users")
def admin_users() -> list[dict]:
    """Users and institutions with their roles."""
    return db.rows("SELECT * FROM users ORDER BY role, name")


@router.patch("/api/admin/users/{uid}")
def admin_user(uid: int, body: dict = Body(...)) -> dict:
    """Change a user's role."""
    if "role" in body:
        if body["role"] not in ROLES:
            raise HTTPException(400, f"Role must be one of: {', '.join(ROLES)}.")
        db.execute("UPDATE users SET role=? WHERE id=?", (body["role"], uid))
    user = db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not user:
        raise HTTPException(404, "User not found")
    return user


@router.get("/api/smartcity")
def smartcity() -> dict:
    """Aggregated, anonymised feed for municipal / institutional dashboards."""
    reps = db.rows("SELECT kind, status, ROUND(lat,2) lat, ROUND(lon,2) lon, substr(created_at,1,10) day FROM reports")
    return {
        "generated": db.now(),
        "location": db.location(),
        "air": airdata.current(*loc()) | {"pollutants": None},
        "reports": reps,
        "hotspots": hotspots(),
        "community_co2_saved_kg": _co2_saved(),
        "privacy": "No names or exact coordinates; locations rounded to ~1 km.",
    }


@router.get("/api/export/{kind}.csv")
def export(kind: str) -> StreamingResponse:
    """Download reports, ledger, exposure, trips or 90 days of daily air as CSV."""
    if kind == "air":
        data = airdata.history(*loc(), days=90)["daily"]
    elif kind in EXPORT_QUERIES:
        data = db.rows(EXPORT_QUERIES[kind])
    else:
        raise HTTPException(404, "Export not found")
    buf = io.StringIO()
    if data:
        writer = csv.DictWriter(buf, fieldnames=list(data[0].keys()))
        writer.writeheader()
        writer.writerows(data)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=breathesmart-{kind}.csv"},
    )
