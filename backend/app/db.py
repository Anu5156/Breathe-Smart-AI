"""SQLite storage. Zero setup; swap for Postgres/Supabase in production."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any

from .config import DB_PATH, DEFAULT_CITY, DEFAULT_LAT, DEFAULT_LON

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS members (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, relation TEXT, age INTEGER,
  mode TEXT, conditions TEXT, outdoor_hours REAL, commute_mode TEXT, commute_km REAL,
  school_or_work TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS exposure (
  id INTEGER PRIMARY KEY AUTOINCREMENT, member_id INTEGER, day TEXT, dose REAL, avg_aqi REAL);
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, description TEXT, lat REAL, lon REAL,
  image TEXT, ai_label TEXT, ai_confidence REAL, ai_notes TEXT, status TEXT,
  reporter TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS ledger (
  id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, action TEXT, points INTEGER,
  co2_kg REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS checkins (
  id INTEGER PRIMARY KEY AUTOINCREMENT, habit TEXT, day TEXT, UNIQUE(habit, day));
CREATE TABLE IF NOT EXISTS trips (
  id INTEGER PRIMARY KEY AUTOINCREMENT, mode TEXT, km REAL, baseline_mode TEXT,
  co2_kg REAL, co2_saved_kg REAL, exposure REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS campaigns (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, kind TEXT, date TEXT, place TEXT,
  volunteers INTEGER, goal INTEGER, description TEXT);
CREATE TABLE IF NOT EXISTS iot_readings (
  id INTEGER PRIMARY KEY AUTOINCREMENT, device TEXT, room TEXT, pm25 REAL, pm10 REAL,
  co2 REAL, temp REAL, humidity REAL, created_at TEXT);
CREATE TABLE IF NOT EXISTS devices (
  id TEXT PRIMARY KEY, name TEXT, kind TEXT, room TEXT, state TEXT, speed INTEGER,
  filter_hours REAL, auto INTEGER);
CREATE TABLE IF NOT EXISTS alerts_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, severity TEXT, title TEXT, body TEXT,
  audience TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, role TEXT, community TEXT, points INTEGER);
"""


@contextmanager
def conn() -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection that returns rows as dicts."""
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def rows(sql: str, args: tuple = ()) -> list:
    """Run a query and return all rows as dicts."""
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def one(sql: str, args: tuple = ()) -> dict | None:
    """Run a query and return the first row, or None."""
    r = rows(sql, args)
    return r[0] if r else None


def execute(sql: str, args: tuple = ()) -> int | None:
    """Run a write statement and return the new row id."""
    with conn() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


def now() -> str:
    """Current local time as an ISO string (seconds)."""
    return datetime.now().isoformat(timespec="seconds")


def get_setting(key: str, default: Any = None) -> Any:
    """Read a JSON setting, or `default` if it is not set."""
    r = one("SELECT value FROM settings WHERE key=?", (key,))
    if not r:
        return default
    try:
        return json.loads(r["value"])
    except Exception:
        return r["value"]


def set_setting(key: str, value: object) -> None:
    """Save a JSON setting."""
    execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?, ?)", (key, json.dumps(value)))


def location() -> dict:
    """The detected (or chosen) location. First run: .env default if set, else the IP-based city estimate."""
    loc = get_setting("location")
    if loc:
        return loc
    if DEFAULT_LAT is not None and DEFAULT_LON is not None:
        loc = {
            "lat": DEFAULT_LAT,
            "lon": DEFAULT_LON,
            "city": DEFAULT_CITY or f"{DEFAULT_LAT:.3f}, {DEFAULT_LON:.3f}",
            "source": "config",
        }
    else:
        from .services.geoip import locate_by_ip

        loc = locate_by_ip() or {
            "lat": 20.5937,
            "lon": 78.9629,
            "city": "India (location not detected yet)",
            "source": "fallback",
            "accuracy_m": 1500000,
        }
    set_setting("location", loc)
    return loc


def init() -> None:
    """Create the tables and add the demo data on first start."""
    with conn() as c:
        c.executescript(SCHEMA)
    if one("SELECT COUNT(*) n FROM members")["n"] == 0:
        seed()


def seed() -> None:
    """Add sample family members, devices, reports, campaigns and users for the demo."""
    t = now()
    loc = location()
    set_setting("location", loc)
    set_setting(
        "profile",
        {
            "name": "Anita",
            "language": "en",
            "home_type": "apartment",
            "home_size_m2": 85,
            "cooking_fuel": "lpg",
            "vehicle": "petrol_car",
            "car_km_per_week": 120,
            "kwh_per_month": 250,
            "diet": "vegetarian",
            "waste_kg_week": 6,
            "work_from_home_days": 1,
            "notifications": True,
            "consent_location": True,
            "consent_health": True,
            "coarse_location": False,
            "role": "family_admin",
        },
    )
    members = [
        ("Anita", "self", 38, "commuter", "none", 1.5, "petrol_car", 14, "Office, Connaught Place"),
        ("Rahul", "spouse", 41, "outdoor_worker", "none", 6, "two_wheeler", 9, "Site supervisor, Okhla"),
        ("Meera", "daughter", 8, "child", "asthma", 2.5, "school_bus", 6, "Modern School, Barakhamba"),
        ("Kamala", "mother", 69, "elderly", "hypertension", 1, "walk", 0, "Home"),
    ]
    for m in members:
        execute(
            "INSERT INTO members(name, relation, age, mode, conditions, outdoor_hours, commute_mode,"
            " commute_km, school_or_work, created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (*m, t),
        )
    import random

    rnd = random.Random(7)
    for mid in range(1, 5):
        for d in range(14, 0, -1):
            day = (datetime.now() - timedelta(days=d)).date().isoformat()
            aqi = rnd.uniform(160, 420)
            hrs = [1.5, 6, 2.5, 1][mid - 1]
            execute(
                "INSERT INTO exposure(member_id, day, dose, avg_aqi) VALUES(?,?,?,?)",
                (mid, day, round(aqi * hrs * rnd.uniform(0.8, 1.2), 1), round(aqi)),
            )
    lat, lon = loc["lat"], loc["lon"]
    reports = [
        ("garbage_burning", "Pile of leaves and plastic burning behind the market", 0.012, -0.018, "verified"),
        ("construction_dust", "Uncovered sand at the metro construction site", -0.021, 0.009, "verified"),
        ("vehicle_smoke", "Diesel bus with black smoke near the signal", 0.004, 0.025, "pending"),
        ("industrial_smoke", "Chimney smoke from a small unit after 10 pm", -0.035, -0.03, "pending"),
        ("garbage_burning", "Night-time burning near the park", 0.028, 0.011, "verified"),
    ]
    for i, (k, desc, dl, dn, st) in enumerate(reports):
        execute(
            "INSERT INTO reports(kind, description, lat, lon, image, ai_label, ai_confidence, ai_notes,"
            " status, reporter, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                k,
                desc,
                lat + dl,
                lon + dn,
                None,
                k,
                0.8,
                "Seed report",
                st,
                "Resident",
                (datetime.now() - timedelta(hours=6 * i + 2)).isoformat(timespec="seconds"),
            ),
        )
    for who, pts in [("Anita", 340), ("Rahul", 180), ("Meera", 260), ("Kamala", 120)]:
        execute(
            "INSERT INTO ledger(who, action, points, co2_kg, created_at) VALUES(?,?,?,?,?)",
            (who, "Starting balance", pts, pts / 20, t),
        )
    for name, role, com, pts in [
        ("Anita", "family_admin", "Lodhi Colony", 340),
        ("Green Lodhi RWA", "rwa", "Lodhi Colony", 2100),
        ("Modern School", "school", "Barakhamba", 1650),
        ("Jangpura Residents", "rwa", "Jangpura", 1880),
        ("Defence Colony Walkers", "community", "Defence Colony", 1320),
        ("Municipal Ward 142", "municipal", "Lodhi Colony", 0),
    ]:
        execute("INSERT INTO users(name, role, community, points) VALUES(?,?,?,?)", (name, role, com, pts))
    for c in [
        (
            "Tree plantation drive",
            "plantation",
            7,
            "Lodhi Garden gate 1",
            23,
            50,
            "Native neem and peepal saplings along the boundary road.",
        ),
        (
            "No-burning patrol week",
            "awareness",
            3,
            "Jangpura blocks A-D",
            11,
            20,
            "Evening walks to stop leaf and garbage burning; report fires in the app.",
        ),
        (
            "Car-free Sunday",
            "challenge",
            2,
            "Khan Market loop",
            64,
            100,
            "Walk, cycle or take the metro for all Sunday errands.",
        ),
    ]:
        day = (datetime.now() + timedelta(days=c[2])).date().isoformat()
        execute(
            "INSERT INTO campaigns(title, kind, date, place, volunteers, goal, description) VALUES(?,?,?,?,?,?,?)",
            (c[0], c[1], day, c[3], c[4], c[5], c[6]),
        )
    for d in [
        ("purifier-living", "Living room purifier", "purifier", "Living room", "off", 2, 1420, 1),
        ("purifier-kids", "Meera's room purifier", "purifier", "Kids room", "on", 3, 610, 1),
        ("fan-kitchen", "Kitchen exhaust fan", "exhaust", "Kitchen", "off", 1, 0, 1),
    ]:
        execute(
            "INSERT INTO devices(id, name, kind, room, state, speed, filter_hours, auto) VALUES(?,?,?,?,?,?,?,?)", d
        )
    for i, h in enumerate(["metro_or_bus", "no_burning", "mask_outdoors", "lights_off", "segregate_waste"]):
        for d in range(1, 6 - i % 3):
            day = (datetime.now() - timedelta(days=d)).date().isoformat()
            execute("INSERT OR IGNORE INTO checkins(habit, day) VALUES(?,?)", (h, day))
