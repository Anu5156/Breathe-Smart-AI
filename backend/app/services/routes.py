"""E7 clean route scorer: OSM routing (OSRM) + exposure along each route from the AQI field."""

import math
import re

import httpx

from . import airdata, impact

PROFILES = {"car": "routed-car", "bike": "routed-bike", "foot": "routed-foot"}
MODE_PROFILE = {
    "petrol_car": "car",
    "two_wheeler": "car",
    "carpool": "car",
    "auto": "car",
    "bus": "car",
    "school_bus": "car",
    "cycle": "bike",
    "walk": "foot",
    "metro": "car",
}
UA = {"User-Agent": "BreatheSmartAI/1.0 (student hackathon project)"}


def _km(a: float, b: float, c: float, d: float) -> float:
    p1, p2 = math.radians(a), math.radians(c)
    x = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(x))


def _candidates(q: str, near: tuple) -> list[dict]:
    """Up to ~20 matches for a place name from three free geocoders, biased to the user's area."""
    out = []
    reqs = []
    if near:
        la, lo = near
        # 1) Nominatim restricted to ~80 km around the user, 2) Nominatim anywhere in India
        reqs.append(
            {
                "q": q,
                "format": "json",
                "limit": 8,
                "viewbox": f"{lo - 0.8},{la + 0.8},{lo + 0.8},{la - 0.8}",
                "bounded": 1,
            }
        )
    reqs.append({"q": q, "format": "json", "limit": 8, "countrycodes": "in"})
    for params in reqs:
        try:
            for d in httpx.get(
                "https://nominatim.openstreetmap.org/search", params=params, headers=UA, timeout=8
            ).json():
                out.append(
                    {
                        "lat": float(d["lat"]),
                        "lon": float(d["lon"]),
                        "name": d["display_name"],
                        "importance": float(d.get("importance") or 0),
                    }
                )
        except Exception:
            pass
    try:
        params = {"q": q, "limit": 8, "lang": "en"}
        if near:
            params |= {"lat": near[0], "lon": near[1], "location_bias_scale": 0.6}
        for f in (
            httpx.get("https://photon.komoot.io/api/", params=params, headers=UA, timeout=8).json().get("features", [])
        ):
            lo, la = f["geometry"]["coordinates"]
            pr = f.get("properties", {})
            name = ", ".join(
                x
                for x in (pr.get("name"), pr.get("district") or pr.get("locality"), pr.get("city"), pr.get("state"))
                if x
            )
            out.append({"lat": float(la), "lon": float(lo), "name": name or q, "importance": 0.3})
    except Exception:
        pass
    if not out:
        try:
            res = httpx.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": q.split(",")[0], "count": 8, "countryCode": "IN"},
                headers=UA,
                timeout=8,
            ).json()
            for x in res.get("results") or []:
                out.append(
                    {
                        "lat": x["latitude"],
                        "lon": x["longitude"],
                        "importance": 0.2,
                        "name": ", ".join(v for v in (x.get("name"), x.get("admin2"), x.get("admin1")) if v),
                    }
                )
        except Exception:
            pass
    return out


def geocode(q: str, near: tuple | None = None) -> dict | None:
    """Place name -> best match, preferring places near the user (there are many 'Harohalli's in Karnataka).

    Returns the chosen place plus up to 4 other matches the user can switch to.
    """
    cands = _candidates(q, near)
    if not cands:
        return None
    words = [w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 2]
    seen, uniq = set(), []
    for c in cands:
        key = (round(c["lat"], 3), round(c["lon"], 3))
        if key in seen:
            continue
        seen.add(key)
        c["km"] = round(_km(near[0], near[1], c["lat"], c["lon"]), 1) if near else None
        hit = sum(w in c["name"].lower() for w in words) / max(1, len(words))
        # score: name match first, then closeness to the user, then how well-known the place is
        dist_pen = min(1.0, (c["km"] or 0) / 120)
        c["score"] = hit * 2 - dist_pen * 1.5 + c["importance"] * 0.3
        uniq.append(c)
    uniq.sort(key=lambda c: -c["score"])
    best = uniq[0]
    alts = [{"name": c["name"], "lat": c["lat"], "lon": c["lon"], "km": c["km"]} for c in uniq[1:5]]
    return {"lat": best["lat"], "lon": best["lon"], "name": best["name"], "km": best["km"], "alternatives": alts}


def reverse_geocode(lat: float, lon: float) -> dict | None:
    """Coordinates -> 'Area, City'. OpenStreetMap Nominatim first, Photon (OpenStreetMap, keyless) as backup."""
    try:
        r = httpx.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lon, "format": "json", "zoom": 15, "addressdetails": 1},
            headers=UA,
            timeout=8,
        )
        a = r.json().get("address", {})
        area = (
            a.get("suburb") or a.get("neighbourhood") or a.get("city_district") or a.get("quarter") or a.get("village")
        )
        city = a.get("city") or a.get("town") or a.get("municipality") or a.get("county") or a.get("state_district")
        if city or a.get("state"):
            return {
                "area": area,
                "city": city,
                "state": a.get("state"),
                "country": a.get("country"),
                "label": ", ".join(x for x in (area, city) if x) or a.get("state") or None,
            }
    except Exception:
        pass
    try:
        f = (
            httpx.get(
                "https://photon.komoot.io/reverse", params={"lat": lat, "lon": lon, "lang": "en"}, headers=UA, timeout=8
            )
            .json()
            .get("features", [])
        )
        pr = f[0].get("properties", {}) if f else {}
        city = pr.get("city") or pr.get("county") or pr.get("district")
        area = pr.get("district") or pr.get("locality") or pr.get("name")
        area = area if area and area != city else None
        state = pr.get("state")
        if city or state:
            return {
                "area": area,
                "city": city,
                "state": state,
                "country": pr.get("country"),
                "label": ", ".join(x for x in (area, city) if x) or state,
            }
    except Exception:
        pass
    return None


def _osrm(a: dict, b: dict, profile: str) -> list[dict]:
    url = (
        f"https://routing.openstreetmap.de/{PROFILES[profile]}/route/v1/driving/"
        f"{a['lon']},{a['lat']};{b['lon']},{b['lat']}"
    )
    r = httpx.get(
        url, params={"alternatives": "3", "overview": "full", "geometries": "geojson"}, headers=UA, timeout=10
    )
    r.raise_for_status()
    out = []
    for rt in r.json().get("routes", [])[:3]:
        coords = [[c[1], c[0]] for c in rt["geometry"]["coordinates"]]
        out.append({"coords": coords, "km": rt["distance"] / 1000, "minutes": rt["duration"] / 60})
    return out


def _synthetic(a: dict, b: dict) -> list[dict]:
    """Offline fallback: three plausible paths bending around the straight line."""
    out = []
    dist = _hav(a["lat"], a["lon"], b["lat"], b["lon"])
    for bend in (0.0, 0.18, -0.22):
        coords = []
        for i in range(41):
            t = i / 40
            la = a["lat"] + (b["lat"] - a["lat"]) * t
            lo = a["lon"] + (b["lon"] - a["lon"]) * t
            off = bend * math.sin(math.pi * t) * dist / 111
            la += off * (b["lon"] - a["lon"]) / max(dist / 111, 1e-6)
            lo -= off * (b["lat"] - a["lat"]) / max(dist / 111, 1e-6)
            coords.append([la, lo])
        km = sum(_hav(*coords[i], *coords[i + 1]) for i in range(40)) * 1.25
        out.append({"coords": coords, "km": km, "minutes": km / 22 * 60})
    return out


def _hav(la1: float, lo1: float, la2: float, lo2: float) -> float:
    r = 6371
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def compare(
    a: dict, b: dict, mode: str = "petrol_car", home_lat: float | None = None, home_lon: float | None = None
) -> dict:
    """Road routes between two places ranked by exposure, with time and CO2 for each mode."""
    profile = MODE_PROFILE.get(mode, "car")
    simulated = False
    try:
        routes = _osrm(a, b, profile)
        if not routes:
            raise ValueError
    except Exception:
        routes, simulated = _synthetic(a, b), True
    # AQI field covering both ends of the trip (live values when online)
    mid_la, mid_lo = (a["lat"] + b["lat"]) / 2, (a["lon"] + b["lon"]) / 2
    half = max(abs(a["lat"] - b["lat"]), abs(a["lon"] - b["lon"])) / 2 + 0.03
    g = airdata.grid(mid_la, mid_lo, n=6, span=round(min(0.6, max(0.06, half)), 3))
    speed = impact.SPEED_KMH.get(mode, 20)
    res = []
    for k, r in enumerate(routes):
        step = max(1, len(r["coords"]) // 30)
        samples = r["coords"][::step]
        aqis = [airdata.grid_value(la, lo, g) for la, lo in samples]
        avg = sum(aqis) / len(aqis)
        minutes = r["minutes"] if profile != "car" or mode in ("petrol_car", "carpool") else r["km"] / speed * 60
        exposure = avg * impact.EXPOSURE_FACTOR.get(mode, 1.3) * minutes / 60
        res.append(
            {
                "id": k,
                "coords": [[round(x, 5), round(y, 5)] for x, y in r["coords"]],
                "km": round(r["km"], 2),
                "minutes": round(minutes),
                "avg_aqi": round(avg),
                "max_aqi": round(max(aqis)),
                "exposure": round(exposure),
                "co2_kg": round(r["km"] * impact.EF_KM.get(mode, 0.1), 2),
            }
        )
    res.sort(key=lambda x: x["exposure"])
    worst = max(r["exposure"] for r in res)
    for r in res:
        r["exposure_saving_pct"] = round(100 * (1 - r["exposure"] / worst)) if worst else 0
    modes = []
    km = res[0]["km"]
    for m in ["walk", "cycle", "metro", "bus", "two_wheeler", "petrol_car", "carpool"]:
        t = impact.trip(km, m, baseline="petrol_car", aqi=res[0]["avg_aqi"])
        modes.append(t)
    return {
        "routes": res,
        "modes": modes,
        "simulated_routing": simulated,
        "method": "Routes from OpenStreetMap (OSRM). Exposure = mean AQI along route × in-transit factor × hours. "
        + (
            "AQI along each route from live CAMS values."
            if g["live"]
            else "AQI along each route is indicative (offline)."
        ),
    }
