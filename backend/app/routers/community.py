"""Citizen reports with photo checks, hotspots, campaigns and the leaderboard."""

import uuid
from datetime import datetime, timedelta

import numpy as np
from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile
from sklearn.cluster import DBSCAN

from .. import db
from ..config import UPLOAD_DIR
from ..core import add_points
from ..services import genai, vision

router = APIRouter()

MAX_PHOTO_BYTES = 8_000_000
PHOTO_TYPES = {"jpg", "jpeg", "png", "webp", "heic", "gif"}
REPORT_STATUSES = ("verified", "rejected", "pending", "resolved")
SEED_NOTE = "Seed report"  # sample reports that ship with the demo
DUPLICATE_RADIUS_DEG = 0.004  # ~400 m
DUPLICATE_WINDOW = timedelta(hours=3)
AUTO_VERIFY_CONFIDENCE = 0.8
HOTSPOT_RADIUS_KM = 1.2
EARTH_RADIUS_KM = 6371


@router.get("/api/community/reports")
def reports() -> list[dict]:
    """All reports, newest first; sample reports are marked."""
    rows = db.rows("SELECT * FROM reports ORDER BY created_at DESC")
    return [r | {"sample": r.get("ai_notes") == SEED_NOTE} for r in rows]


def _photo_extension(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext if ext in PHOTO_TYPES else "jpg"


def _status(dup: dict | None, ai: dict | None, kind: str) -> str:
    """Duplicate, auto-verified by a confident vision model, or waiting for review."""
    if dup:
        return "duplicate"
    confident = (
        ai is not None
        and str(ai.get("model", "")).endswith(" Vision")
        and ai.get("confidence", 0) >= AUTO_VERIFY_CONFIDENCE
        and ai.get("label") == kind
    )
    return "verified" if confident else "pending"


@router.post("/api/community/reports")
async def new_report(
    kind: str = Form("garbage_burning"),
    description: str = Form(""),
    lat: float = Form(None),
    lon: float = Form(None),
    reporter: str = Form("Resident"),
    image: UploadFile | None = File(None),
) -> dict:
    """File a report; an attached photo is saved under a random name and checked by the vision model."""
    home = db.location()
    lat, lon = lat or home["lat"], lon or home["lon"]
    fname, ai = None, None
    if image is not None and image.filename:
        data = await image.read()
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "Photo is larger than 8 MB. Pick a smaller photo.")
        fname = f"{uuid.uuid4().hex}.{_photo_extension(image.filename)}"
        (UPLOAD_DIR / fname).write_bytes(data)
        ai = vision.classify(data, image.content_type or "image/jpeg", description)
    since = (datetime.now() - DUPLICATE_WINDOW).isoformat()
    dup = db.one(
        "SELECT id FROM reports WHERE kind=? AND abs(lat-?)<? AND abs(lon-?)<? AND created_at >= ?",
        (kind, lat, DUPLICATE_RADIUS_DEG, lon, DUPLICATE_RADIUS_DEG, since),
    )
    rid = db.execute(
        "INSERT INTO reports(kind, description, lat, lon, image, ai_label, ai_confidence, ai_notes, status,"
        " reporter, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            kind,
            description,
            lat,
            lon,
            fname,
            ai["label"] if ai else None,
            ai["confidence"] if ai else None,
            (ai or {}).get("evidence"),
            _status(dup, ai, kind),
            reporter,
            db.now(),
        ),
    )
    add_points("Filed a pollution report", 10, who=reporter)
    return db.one("SELECT * FROM reports WHERE id=?", (rid,)) | {"ai": ai, "duplicate_of": dup["id"] if dup else None}


@router.patch("/api/community/reports/{rid}")
def review_report(rid: int, body: dict = Body(...)) -> dict | None:
    """Verify, reject or resolve a report (RWA / municipal review)."""
    status = body.get("status")
    if status not in REPORT_STATUSES:
        raise HTTPException(400, "Status must be verified, rejected, pending or resolved.")
    report = db.one("SELECT reporter FROM reports WHERE id=?", (rid,))
    if not report:
        raise HTTPException(404, "Report not found")
    db.execute("UPDATE reports SET status=? WHERE id=?", (status, rid))
    if status == "verified":
        add_points("Report verified", 30, who=report["reporter"])
    return db.one("SELECT * FROM reports WHERE id=?", (rid,))


@router.get("/api/community/summary")
def community_summary() -> dict:
    """Summary of local reports with suggested community actions."""
    return genai.community_summary()


@router.get("/api/community/hotspots")
def hotspots(samples: bool = False) -> list[dict]:
    """DBSCAN clusters of citizen reports. Sample (demo) reports are left out unless asked for."""
    where = "status != 'rejected'" if samples else f"status != 'rejected' AND COALESCE(ai_notes,'') != '{SEED_NOTE}'"
    reps = db.rows(f"SELECT id, kind, lat, lon FROM reports WHERE {where}")
    if len(reps) < 2:
        return []
    coords = np.radians([[r["lat"], r["lon"]] for r in reps])
    labels = DBSCAN(eps=HOTSPOT_RADIUS_KM / EARTH_RADIUS_KM, min_samples=2, metric="haversine").fit(coords).labels_
    out = []
    for lab in set(labels) - {-1}:
        pts = [r for r, lbl in zip(reps, labels, strict=True) if lbl == lab]
        kinds = [p["kind"] for p in pts]
        out.append(
            {
                "id": int(lab),
                "lat": sum(p["lat"] for p in pts) / len(pts),
                "lon": sum(p["lon"] for p in pts) / len(pts),
                "reports": len(pts),
                "main_issue": max(set(kinds), key=kinds.count),
            }
        )
    return out


@router.get("/api/community/campaigns")
def campaigns() -> list[dict]:
    """Clean-air campaigns, soonest first."""
    return db.rows("SELECT * FROM campaigns ORDER BY date")


@router.post("/api/community/campaigns")
def new_campaign(body: dict = Body(...)) -> dict | None:
    """Start a campaign."""
    cid = db.execute(
        "INSERT INTO campaigns(title, kind, date, place, volunteers, goal, description) VALUES(?,?,?,?,?,?,?)",
        (
            body["title"],
            body.get("kind", "awareness"),
            body.get("date"),
            body.get("place", ""),
            0,
            int(body.get("goal", 20)),
            body.get("description", ""),
        ),
    )
    return db.one("SELECT * FROM campaigns WHERE id=?", (cid,))


@router.post("/api/community/campaigns/{cid}/join")
def join(cid: int) -> dict | None:
    """Join a campaign as a volunteer."""
    c = db.one("SELECT * FROM campaigns WHERE id=?", (cid,))
    if not c:
        raise HTTPException(404, "Campaign not found")
    db.execute("UPDATE campaigns SET volunteers = volunteers + 1 WHERE id=?", (cid,))
    add_points(f"Joined {c['kind']}: {c['title']}", 40)
    return db.one("SELECT * FROM campaigns WHERE id=?", (cid,))


@router.get("/api/community/leaderboard")
def leaderboard() -> list[dict]:
    """Residents and groups ranked by green points."""
    return db.rows("SELECT name, role, community, points FROM users WHERE role != 'municipal' ORDER BY points DESC")
