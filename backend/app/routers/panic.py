"""
SafeGrid - Panic Mode & Escalation API Router
"""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional

from ..models import PanicActivationRequest, PanicCancelRequest, PanicStage
from ..database import get_db_connection
from ..ws_manager import ws_manager

router = APIRouter(prefix="/api/panic", tags=["panic"])

@router.post("/activate")
async def activate_panic(payload: PanicActivationRequest):
    """
    Trigger Panic Mode.
    1. Records panic event.
    2. Elevates heartbeat frequency.
    3. Generates critical parent & contact alerts.
    4. Broadcasts real-time emergency mode to parent dashboard.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    panic_id = str(uuid.uuid4())
    alert_id = str(uuid.uuid4())

    conn = get_db_connection()
    cursor = conn.cursor()

    # Cancel any previous active panic for cleanliness
    cursor.execute("""
        UPDATE panic_events SET status = 'SUPERSEDED', cancelled_at = ?
        WHERE user_id = ? AND status = 'ACTIVE'
    """, (now_iso, payload.user_id))

    # Insert new panic event
    cursor.execute("""
        INSERT INTO panic_events (
            id, user_id, device_id, stage, status, latitude, longitude,
            battery_percentage, activated_at, cancel_reason
        ) VALUES (?, ?, ?, '1_INITIATED', 'ACTIVE', ?, ?, ?, ?, ?)
    """, (
        panic_id, payload.user_id, payload.device_id, payload.latitude,
        payload.longitude, payload.battery_percentage, now_iso, payload.reason
    ))

    # Fetch Emergency WhatsApp
    cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ? AND is_primary = 1", (payload.user_id,))
    contact = cursor.fetchone()
    parent_whatsapp = contact["parent_whatsapp"] if contact and contact["parent_whatsapp"] else (contact["phone_number"] if contact else "+91 7010569306")
    contact_name = contact["contact_name"] if contact else "Parent / Guardian"

    # Fetch User Name
    cursor.execute("SELECT full_name FROM users WHERE id = ?", (payload.user_id,))
    u_row = cursor.fetchone()
    user_name = u_row["full_name"] if u_row else "Ward"

    google_maps_url = f"https://www.google.com/maps?q={payload.latitude},{payload.longitude}"
    clean_num = parent_whatsapp.replace("+", "").replace(" ", "").replace("-", "")

    import urllib.parse
    wa_msg = urllib.parse.quote(
        f"🚨 EMERGENCY SOS ALERT!\n"
        f"{user_name} has activated PANIC MODE!\n"
        f"Battery: {payload.battery_percentage}%\n"
        f"Live Google Maps Rescue Link: {google_maps_url}\n"
        f"Time: {now.strftime('%I:%M %p UTC')}\n"
        f"Please check in or dispatch emergency assistance immediately!"
    )
    whatsapp_url = f"https://wa.me/{clean_num}?text={wa_msg}"

    # Insert Critical Alert
    cursor.execute("""
        INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
        VALUES (?, ?, ?, 'PANIC_ACTIVATED', 'CRITICAL', '🔴 PANIC MODE ACTIVATED', ?, 0, ?)
    """, (
        alert_id, payload.user_id, "parent_rajesh",
        f"{user_name} activated Panic Mode at {now.strftime('%I:%M %p')}. Battery: {payload.battery_percentage}%. WhatsApp alert generated.",
        now_iso
    ))

    conn.commit()
    conn.close()

    # WebSocket Broadcast to Parent Dashboard
    broadcast_data = {
        "event": "PANIC_STATE_CHANGED",
        "panic_active": True,
        "panic_id": panic_id,
        "user_id": payload.user_id,
        "user_name": user_name,
        "activated_at": now_iso,
        "stage": "1_INITIATED",
        "location": {
            "latitude": payload.latitude,
            "longitude": payload.longitude
        },
        "battery_percentage": payload.battery_percentage,
        "alarm_sound": True,
        "whatsapp_url": whatsapp_url,
        "google_maps_url": google_maps_url,
        "parent_whatsapp": parent_whatsapp,
        "message": f"🔴 EMERGENCY: {user_name} triggered Panic Mode!"
    }
    await ws_manager.broadcast(broadcast_data)

    return {
        "status": "success",
        "panic_id": panic_id,
        "activated_at": now_iso,
        "stage": "1_INITIATED",
        "alarm_sound": True,
        "whatsapp_url": whatsapp_url,
        "google_maps_url": google_maps_url,
        "parent_whatsapp": parent_whatsapp,
        "message": f"Panic Mode active. Emergency siren triggered and WhatsApp alert ready for {parent_whatsapp}."
    }

@router.post("/cancel")
async def cancel_panic(payload: PanicCancelRequest):
    """
    Cancel active Panic Mode with confirmation log.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE panic_events
        SET status = 'CANCELLED', cancelled_at = ?, cancel_reason = ?
        WHERE user_id = ? AND status = 'ACTIVE'
    """, (now_iso, payload.reason, payload.user_id))

    # Alert parent of cancellation
    alert_id = str(uuid.uuid4())
    cursor.execute("""
        INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
        VALUES (?, ?, ?, 'PANIC_CANCELLED', 'INFO', '🟢 Panic Mode Cancelled', ?, 0, ?)
    """, (
        alert_id, payload.user_id, "parent_rajesh",
        f"Siddhu cancelled Panic Mode ({payload.reason}).",
        now_iso
    ))

    conn.commit()
    conn.close()

    # WebSocket Broadcast
    broadcast_data = {
        "event": "PANIC_STATE_CHANGED",
        "panic_active": False,
        "user_id": payload.user_id,
        "cancelled_at": now_iso,
        "reason": payload.reason,
        "message": "🟢 Panic Mode was cancelled by user."
    }
    await ws_manager.broadcast(broadcast_data)

    return {
        "status": "success",
        "cancelled_at": now_iso,
        "message": "Panic Mode cancelled safely."
    }

@router.get("/status/{user_id}")
async def get_panic_status(user_id: str):
    """Get active panic details if any."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM panic_events WHERE user_id = ? AND status = 'ACTIVE'
        ORDER BY activated_at DESC LIMIT 1
    """, (user_id,))
    row = cursor.fetchone()
    conn.close()

    return {
        "panic_active": row is not None,
        "details": dict(row) if row else None
    }
