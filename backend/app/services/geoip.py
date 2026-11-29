"""Approximate location from the internet connection (IP address). City-level, no permission needed.
Used on first start and whenever the browser cannot share a precise position."""

import httpx

UA = {"User-Agent": "BreatheSmartAI/1.0 (student hackathon project)"}


def locate_by_ip(ip: str | None = None) -> dict | None:
    """Returns {lat, lon, city, source:'ip', accuracy_m} or None. Tries two free services."""
    target = f"/{ip}" if ip else ""
    try:
        r = httpx.get(f"https://ipapi.co{target}/json/", headers=UA, timeout=6).json()
        if r.get("latitude") is not None and not r.get("error"):
            city = ", ".join(x for x in (r.get("city"), r.get("region")) if x)
            return {
                "lat": float(r["latitude"]),
                "lon": float(r["longitude"]),
                "city": city or r.get("country_name", ""),
                "source": "ip",
                "accuracy_m": 10000,
            }
    except Exception:
        pass
    try:
        r = httpx.get(f"https://ipwho.is{target}", headers=UA, timeout=6).json()
        if r.get("success") and r.get("latitude") is not None:
            city = ", ".join(x for x in (r.get("city"), r.get("region")) if x)
            return {
                "lat": float(r["latitude"]),
                "lon": float(r["longitude"]),
                "city": city or r.get("country", ""),
                "source": "ip",
                "accuracy_m": 10000,
            }
    except Exception:
        pass
    return None
