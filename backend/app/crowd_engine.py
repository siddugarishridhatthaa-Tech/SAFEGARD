"""
SafeGrid - Privacy-Preserving Crowd & Bluetooth Observation Engine
Anonymizes peripheral observations via rotating SHA-256 hashes to prevent tracking individuals,
while providing trustworthy presence verification when a phone goes silent.
"""
import hashlib
import time
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from .geofence_engine import haversine_distance

def generate_anonymized_beacon_hash(raw_identifier: str, salt_epoch_hour: Optional[int] = None) -> str:
    """
    Generate an ephemeral, rotating SHA-256 hash.
    The hash rotates every hour so no persistent device fingerprinting is possible.
    """
    if salt_epoch_hour is None:
        salt_epoch_hour = int(time.time() // 3600)
    payload = f"safegrid_salt_{salt_epoch_hour}:{raw_identifier}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]

def evaluate_nearby_crowd_signals(
    target_lat: float,
    target_lon: float,
    crowd_records: List[Dict[str, Any]],
    max_radius_m: float = 300.0,
    max_age_seconds: float = 1800.0 # 30 mins
) -> Dict[str, Any]:
    """
    Search anonymized crowd observations within proximity radius.
    """
    now = datetime.now(timezone.utc)
    matched = []

    for item in crowd_records:
        try:
            obs_dt = datetime.fromisoformat(item["observed_at"].replace("Z", "+00:00"))
            if obs_dt.tzinfo is None:
                obs_dt = obs_dt.replace(tzinfo=timezone.utc)
            age = (now - obs_dt).total_seconds()
            if age > max_age_seconds:
                continue

            dist = haversine_distance(target_lat, target_lon, item["area_latitude"], item["area_longitude"])
            if dist <= max_radius_m:
                matched.append({
                    "distance_m": round(dist, 1),
                    "devices_count": item.get("estimated_devices_count", 1),
                    "confidence": item.get("confidence", "MEDIUM"),
                    "observed_at": item["observed_at"],
                    "age_seconds": round(age, 0)
                })
        except Exception:
            continue

    total_devices = sum(m["devices_count"] for m in matched)

    if total_devices == 0:
        return {
            "has_crowd_signal": False,
            "nearby_signals_count": 0,
            "confidence": "UNKNOWN",
            "message": "No recent safety-network signals detected in this area.",
            "signals": []
        }
    else:
        return {
            "has_crowd_signal": True,
            "nearby_signals_count": total_devices,
            "confidence": "MEDIUM" if total_devices < 5 else "HIGH",
            "message": f"Recent safety-network signals ({total_devices} participating beacons) observed within ~{int(max_radius_m)}m.",
            "signals": matched
        }
