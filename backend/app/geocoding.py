"""
SafeGrid - Hybrid Geocoding & Address Resolution Service
Primary: Google Maps Platform API
Graceful Fallback: OpenStreetMap Nominatim & Local Sector Boundary Registry
"""
import os
import httpx
from typing import Optional, Dict, Any

GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "AIzaSyBqjNNdv1XrmO8aiR7SI0OSsGTCVTZbjJw")

_geocode_cache: Dict[str, str] = {}

def reverse_geocode(lat: float, lng: float) -> str:
    """
    Resolve (lat, lng) to an exact human-readable street address.
    Tries Google Maps API first; gracefully falls back to OpenStreetMap / local sector registry.
    """
    cache_key = f"{round(lat, 4)},{round(lng, 4)}"
    if cache_key in _geocode_cache:
        return _geocode_cache[cache_key]

    # 1. Try Google Maps Platform API
    if GOOGLE_MAPS_API_KEY:
        try:
            url = "https://maps.googleapis.com/maps/api/geocode/json"
            params = {
                "latlng": f"{lat},{lng}",
                "key": GOOGLE_MAPS_API_KEY
            }
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(url, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    results = data.get("results", [])
                    if results and data.get("status") == "OK":
                        formatted = results[0].get("formatted_address", "")
                        if formatted:
                            _geocode_cache[cache_key] = formatted
                            return formatted
        except Exception:
            pass

    # 2. Graceful Fallback: OpenStreetMap Nominatim
    try:
        osm_url = "https://nominatim.openstreetmap.org/reverse"
        headers = {"User-Agent": "SafeGrid-Emergency-Platform/1.0"}
        params = {"lat": lat, "lon": lng, "format": "json"}
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(osm_url, params=params, headers=headers)
            if resp.status_code == 200:
                osm_data = resp.json()
                display_name = osm_data.get("display_name")
                if display_name:
                    # Shorten for mobile friendliness
                    parts = [p.strip() for p in display_name.split(",")]
                    short_addr = ", ".join(parts[:4])
                    _geocode_cache[cache_key] = short_addr
                    return short_addr
    except Exception:
        pass

    # 3. Fallback: Known Chennai Sector Map
    if 13.080 <= lat <= 13.090 and 80.200 <= lng <= 80.225:
        addr = f"Anna Nagar East, Chennai ({lat:.4f}, {lng:.4f})"
    elif 13.000 <= lat <= 13.020 and 80.220 <= lng <= 80.250:
        addr = f"Anna University Campus, Guindy, Chennai ({lat:.4f}, {lng:.4f})"
    elif 13.035 <= lat <= 13.055 and 80.225 <= lng <= 80.245:
        addr = f"T. Nagar Sector, Chennai ({lat:.4f}, {lng:.4f})"
    else:
        addr = f"Chennai Urban Sector ({lat:.4f}, {lng:.4f})"

    _geocode_cache[cache_key] = addr
    return addr
