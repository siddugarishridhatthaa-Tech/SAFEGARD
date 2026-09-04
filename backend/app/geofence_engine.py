"""
SafeGrid - Geofencing Engine
Precise spherical distance (Haversine formula), safe zone and danger zone boundary detection.
"""
import math
from typing import Dict, Any, List, Optional, Tuple

EARTH_RADIUS_METERS = 6371000.0

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two points on Earth in meters.
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2.0) ** 2))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c

def check_point_in_circle(lat: float, lon: float, center_lat: float, center_lon: float, radius_m: float) -> Tuple[bool, float]:
    """
    Returns (is_inside, distance_meters)
    """
    dist = haversine_distance(lat, lon, center_lat, center_lon)
    return dist <= radius_m, dist

def evaluate_zones(lat: float, lon: float, safe_zones: List[Dict[str, Any]], danger_zones: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Evaluate user's current coordinates against all active safe and danger zones.
    """
    matched_safe = []
    matched_danger = []

    for sz in safe_zones:
        if not sz.get("enabled", True):
            continue
        inside, dist = check_point_in_circle(
            lat, lon, sz["latitude"], sz["longitude"], sz.get("radius_meters", 150.0)
        )
        if inside:
            matched_safe.append({
                "zone_id": sz["id"],
                "name": sz["name"],
                "type": sz.get("type", "HOME"),
                "distance_from_center_m": round(dist, 1)
            })

    for dz in danger_zones:
        if not dz.get("enabled", True):
            continue
        inside, dist = check_point_in_circle(
            lat, lon, dz["latitude"], dz["longitude"], dz.get("radius_meters", 200.0)
        )
        if inside:
            matched_danger.append({
                "zone_id": dz["id"],
                "name": dz["name"],
                "risk_level": dz.get("risk_level", "ELEVATED_RISK"),
                "reason": dz.get("reason", "Configured safety zone"),
                "source": dz.get("source", "Verified public safety data"),
                "distance_from_center_m": round(dist, 1)
            })

    # Determine overall zone status
    if matched_danger:
        status_label = "DANGER_ZONE"
        summary = f"Inside {matched_danger[0]['name']} ({matched_danger[0]['risk_level']})"
    elif matched_safe:
        status_label = "SAFE_ZONE"
        summary = f"Inside Safe Zone: {matched_safe[0]['name']}"
    else:
        status_label = "NORMAL_AREA"
        summary = "Normal unclassified area"

    return {
        "status_label": status_label,
        "summary": summary,
        "matched_safe_zones": matched_safe,
        "matched_danger_zones": matched_danger
    }
