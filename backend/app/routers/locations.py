"""
SafeGrid - Locations & Timeline API Router
"""
from fastapi import APIRouter, HTTPException, Query, Depends
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
import httpx

from ..database import get_db_connection
from ..safety_engine import calculate_location_confidence, format_relative_time, calculate_time_age_seconds
from ..audit_engine import log_audit_event, verify_guardian_access
from ..security import require_authenticated_user, ensure_user_or_guardian_access

router = APIRouter(prefix="/api/locations", tags=["locations"])

@router.get("/latest/{user_id}")
async def get_latest_location(
    user_id: str,
    requester_id: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """
    Get latest location for a user with honest uncertainty metadata.
    Logs guardian audit event to uphold anti-stalking rules.
    """
    effective_requester = current_user.get("sub") or requester_id
    ensure_user_or_guardian_access(current_user, user_id)
    if effective_requester and not verify_guardian_access(effective_requester, user_id):
        if str(current_user.get("role", "")).upper() != "ADMIN":
            raise HTTPException(status_code=403, detail="Unauthorized: Guardian consent revoked or not approved")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM locations WHERE user_id = ?
        ORDER BY recorded_at DESC LIMIT 1
    """, (user_id,))
    row = cursor.fetchone()

    cursor.execute("""
        SELECT full_name FROM users WHERE id = ?
    """, (effective_requester,))
    actor = cursor.fetchone()
    actor_name = actor["full_name"] if actor else current_user.get("name") or "Guardian"

    conn.close()

    if not row:
        raise HTTPException(status_code=404, detail="No location recorded for user")

    loc_dict = dict(row)
    now = datetime.now(timezone.utc)
    confidence = calculate_location_confidence(
        source=loc_dict.get("source", "GPS"),
        accuracy_m=loc_dict.get("accuracy", 10.0),
        recorded_iso=loc_dict["recorded_at"],
        current_time=now
    )

    age_sec = calculate_time_age_seconds(loc_dict["recorded_at"], now)
    rel_time = format_relative_time(age_sec)

    # Log access for anti-stalking audit
    if effective_requester != user_id:
        log_audit_event(
            actor_id=effective_requester,
            actor_name=actor_name,
            target_user_id=user_id,
            action="VIEW_LOCATION_LATEST",
            details=f"Viewed latest location ({loc_dict.get('location_label', 'Map fix')})"
        )

    return {
        "location": loc_dict,
        "is_live": age_sec < 180 and loc_dict.get("is_live", 1) == 1,
        "age_seconds": round(age_sec, 1),
        "age_relative": rel_time,
        "confidence": confidence.value,
        "display_source": f"Last {loc_dict.get('source', 'GPS')} location — {rel_time}" if age_sec >= 180 else "Live Location"
    }

@router.get("/history/{user_id}")
async def get_location_history(
    user_id: str,
    limit: int = Query(50, le=200),
    requester_id: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """
    Retrieve chronological safety timeline of breadcrumbs.
    """
    effective_requester = current_user.get("sub") or requester_id
    ensure_user_or_guardian_access(current_user, user_id)
    if effective_requester and not verify_guardian_access(effective_requester, user_id):
        if str(current_user.get("role", "")).upper() != "ADMIN":
            raise HTTPException(status_code=403, detail="Unauthorized")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT l.*, h.battery_percentage, h.network_type, h.motion_activity
        FROM locations l
        LEFT JOIN device_heartbeats h ON l.device_id = h.device_id AND ABS(strftime('%s', l.recorded_at) - strftime('%s', h.recorded_at)) < 30
        WHERE l.user_id = ?
        ORDER BY l.recorded_at ASC
        LIMIT ?
    """, (user_id, limit))
    rows = cursor.fetchall()
    conn.close()

    history = []
    now = datetime.now(timezone.utc)
    for r in rows:
        d = dict(r)
        age_sec = calculate_time_age_seconds(d["recorded_at"], now)
        d["age_relative"] = format_relative_time(age_sec)
        history.append(d)

    return {
        "user_id": user_id,
        "count": len(history),
        "timeline": history
    }

@router.get("/detect-ip")
async def detect_ip_location():
    """
    Detect approximate client location via IP geolocation fallback.
    Useful when browser GPS permissions are denied or on desktop/laptop indoors.
    """
    try:
        async with httpx.AsyncClient(timeout=3.5) as client:
            resp = await client.get("http://ip-api.com/json/")
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "success":
                    return {
                        "status": "success",
                        "latitude": data.get("lat", 13.0850),
                        "longitude": data.get("lon", 80.2100),
                        "city": data.get("city", "Chennai"),
                        "region": data.get("regionName", "Tamil Nadu"),
                        "country": data.get("country", "India"),
                        "accuracy": 2500.0,
                        "source": "IP_NETWORK"
                    }
    except Exception as e:
        pass

    # Fallback to Chennai default
    return {
        "status": "fallback",
        "latitude": 13.0850,
        "longitude": 80.2100,
        "city": "Chennai",
        "region": "Tamil Nadu",
        "country": "India",
        "accuracy": 5000.0,
        "source": "DEFAULT"
    }
