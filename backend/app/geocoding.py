"""
SafeGrid - Hybrid Geocoding & Address Resolution Service
Primary: Google Maps Platform API
Graceful Fallback: OpenStreetMap Nominatim & Local Sector Boundary Registry
"""
import os
import httpx
from typing import Optional, Dict, Any

GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "AIzaSyDmqxc34mAF_-0mJNNS36ES-iNKO-Bk7So")

_geocode_cache: Dict[str, str] = {}

def reverse_geocode(lat: float, lng: float) -> str:
    """
    Resolve (lat, lng) to an exact human-readable street address.
    Tries Google Maps API with user key; gracefully falls back to OpenStreetMap or exact coordinates.
    Never returns hardcoded fake default addresses.
    """
    cache_key = f"{round(lat, 4)},{round(lng, 4)}"
    if cache_key in _geocode_cache:
        return _geocode_cache[cache_key]

    # 1. Try Google Maps Platform API with user's provided API key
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
                    parts = [p.strip() for p in display_name.split(",")]
                    short_addr = ", ".join(parts[:4])
                    _geocode_cache[cache_key] = short_addr
                    return short_addr
    except Exception:
        pass

    # 3. Fallback: Exact GPS Coordinates
    addr = f"GPS Coordinates: {lat:.5f}°N, {lng:.5f}°E"
    _geocode_cache[cache_key] = addr
    return addr
