"""
GuardNexa-safety - Google Gemini AI Safety Advisor Router
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from ..database import get_db_connection
from ..safety_engine import (
    classify_connection_status,
    calculate_location_confidence,
    haversine_distance,
)
from ..gemini_assistant import (
    generate_gemini_safety_insight,
    ask_gemini_safety_assistant,
    is_gemini_configured,
)
from ..security import require_authenticated_user, ensure_user_or_guardian_access

router = APIRouter(prefix="/api/ai", tags=["ai"])


class GeminiQuestionRequest(BaseModel):
    user_id: str = "user_siddhu"
    question: str


def _build_child_context(user_id: str) -> Dict[str, Any]:
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, full_name, role FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute(
            "SELECT * FROM locations WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1",
            (user_id,),
        )
        last_loc = cursor.fetchone()

        cursor.execute(
            "SELECT * FROM device_heartbeats WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1",
            (user_id,),
        )
        last_hb = cursor.fetchone()

        cursor.execute(
            "SELECT * FROM panic_events WHERE user_id = ? AND status = 'ACTIVE' ORDER BY activated_at DESC LIMIT 1",
            (user_id,),
        )
        active_panic = cursor.fetchone()

        cursor.execute("SELECT * FROM police_stations")
        stations = [dict(r) for r in cursor.fetchall()]

        lat = last_loc["latitude"] if last_loc else 13.0820
        lng = last_loc["longitude"] if last_loc else 80.2150
        nearest = None
        min_d = float("inf")
        for st in stations:
            d = haversine_distance(lat, lng, st["latitude"], st["longitude"])
            if d < min_d:
                min_d = d
                nearest = {
                    "name": st["name"],
                    "phone_number": st["phone_number"],
                    "distance_km": round(d / 1000.0, 2),
                }

        now = datetime.now(timezone.utc)
        hb_dict = dict(last_hb) if last_hb else {}
        loc_dict = dict(last_loc) if last_loc else {}
        recorded_iso = hb_dict.get("recorded_at") or loc_dict.get("recorded_at") or now.isoformat()
        battery_pct = hb_dict.get("battery_percentage", 50)
        net_type = hb_dict.get("network_type", "4G")

        conn_status, _, _ = classify_connection_status(
            last_heartbeat_iso=recorded_iso,
            last_battery_pct=battery_pct,
            motion_activity=hb_dict.get("motion_activity", "STATIONARY"),
            simulated_network=net_type,
            current_time=now,
        )
        confidence = calculate_location_confidence(
            source=loc_dict.get("source", "GPS"),
            accuracy_m=loc_dict.get("accuracy", 15.0),
            recorded_iso=loc_dict.get("recorded_at", recorded_iso),
            current_time=now,
        )

        return {
            "child_name": user["full_name"],
            "panic_active": active_panic is not None,
            "connection_status": conn_status.value,
            "battery_percentage": battery_pct,
            "is_charging": bool(hb_dict.get("is_charging", 0)),
            "network_type": net_type,
            "latitude": lat,
            "longitude": lng,
            "accuracy_meters": loc_dict.get("accuracy", 15.0),
            "location_label": loc_dict.get("location_label", "Registered Area"),
            "location_confidence": confidence.value,
            "last_recorded_at": recorded_iso,
            "nearest_police_station": nearest,
        }
    finally:
        conn.close()


@router.get("/status")
async def get_gemini_status():
    return {"gemini_configured": is_gemini_configured()}


@router.get("/safety-insight/{user_id}")
async def get_safety_insight(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, user_id)
    ctx = _build_child_context(user_id)
    insight = await generate_gemini_safety_insight(ctx)
    return {"status": "success", "context": ctx, "insight": insight}


@router.post("/ask")
async def ask_safety_ai(
    payload: GeminiQuestionRequest,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, payload.user_id)
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="Please enter a question for Gemini.")
    ctx = _build_child_context(payload.user_id)
    reply = await ask_gemini_safety_assistant(payload.question.strip(), ctx)
    return {"status": "success", **reply}
