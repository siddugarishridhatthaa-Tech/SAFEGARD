"""
SafeGrid - Check-in & Guardian Request API Router
"""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from typing import Dict, Any

from ..models import CheckinCreate, ParentCheckinRequest
from ..database import get_db_connection
from ..audit_engine import log_audit_event
from ..ws_manager import ws_manager
from ..notifier import resolve_parent_recipient, dispatch_whatsapp_and_sms
from ..security import require_authenticated_user, ensure_user_or_guardian_access

router = APIRouter(prefix="/api/checkin", tags=["checkin"])


@router.post("")
async def create_checkin(
    payload: CheckinCreate,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """User voluntarily sends 'I am Safe' status update."""
    ensure_user_or_guardian_access(current_user, payload.user_id)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    checkin_id = str(uuid.uuid4())
    alert_id = str(uuid.uuid4())

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        recipient = resolve_parent_recipient(cursor, payload.user_id)

        cursor.execute("""
            INSERT INTO checkins (id, user_id, status, message, latitude, longitude, battery_percentage, recorded_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (checkin_id, payload.user_id, payload.status.value, payload.message, payload.latitude, payload.longitude, payload.battery_percentage, now_iso, now_iso))

        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'CHECKIN_RECEIVED', 'INFO', ?, ?, 0, ?)
        """, (
            alert_id,
            payload.user_id,
            recipient["parent_id"],
            f"🟢 {recipient['child_name']} checked in safely",
            f"Check-in message: \"{payload.message}\"",
            now_iso,
        ))
        conn.commit()
    finally:
        conn.close()

    await ws_manager.broadcast({
        "event": "CHECKIN_RECEIVED",
        "checkin_id": checkin_id,
        "user_id": payload.user_id,
        "status": payload.status.value,
        "message": payload.message,
        "timestamp": now_iso,
        "battery_percentage": payload.battery_percentage
    })

    return {
        "status": "success",
        "checkin_id": checkin_id,
        "recorded_at": now_iso,
        "message": f"Check-in recorded: {payload.message}"
    }


@router.post("/request")
async def request_checkin(
    payload: ParentCheckinRequest,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Parent requests user to check in ('Are you safe?')."""
    ensure_user_or_guardian_access(current_user, payload.child_id)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    alert_id = str(uuid.uuid4())

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT full_name FROM users WHERE id = ?", (payload.parent_id,))
        p_row = cursor.fetchone()
        actor_name = p_row["full_name"] if p_row else current_user.get("name") or "Guardian"

        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'CHECKIN_REQUESTED', 'WARNING', 'Parent requested safety check-in', ?, 0, ?)
        """, (alert_id, payload.child_id, payload.parent_id, payload.custom_message, now_iso))
        conn.commit()
    finally:
        conn.close()

    log_audit_event(
        actor_id=payload.parent_id,
        actor_name=actor_name,
        target_user_id=payload.child_id,
        action="REQUEST_CHECKIN",
        details=f"Prompt: {payload.custom_message}"
    )

    await ws_manager.broadcast({
        "event": "PARENT_REQUESTED_CHECKIN",
        "parent_id": payload.parent_id,
        "child_id": payload.child_id,
        "urgent": payload.urgent,
        "message": payload.custom_message,
        "timestamp": now_iso
    })

    return {
        "status": "success",
        "message": "Check-in request transmitted to user's device."
    }

@router.get("/latest/{user_id}")
async def get_latest_checkin(user_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM checkins WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return {"checkin": dict(row) if row else None}
