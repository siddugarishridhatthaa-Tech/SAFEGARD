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

    # Fetch Emergency Contact (Father / Primary Contact)
    cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ? AND is_primary = 1", (payload.user_id,))
    contact = cursor.fetchone()
    parent_whatsapp = contact["parent_whatsapp"] if contact and contact["parent_whatsapp"] else (contact["phone_number"] if contact else "+91 7010569306")
    father_phone = contact["phone_number"] if contact else "+91 7010569306"
    father_name = contact["contact_name"] if contact else "Father / Primary Guardian"

    # Fetch User Details (Son / Ward)
    cursor.execute("SELECT full_name, phone_number FROM users WHERE id = ?", (payload.user_id,))
    u_row = cursor.fetchone()
    user_name = u_row["full_name"] if u_row else "Son (Ward)"
    son_phone = u_row["phone_number"] if u_row else "Son's Device"

    google_maps_url = f"https://www.google.com/maps?q={payload.latitude},{payload.longitude}"
    clean_num = parent_whatsapp.replace("+", "").replace(" ", "").replace("-", "")

    import urllib.parse
    wa_msg = urllib.parse.quote(
        f"🚨 EMERGENCY SOS ALERT!\n"
        f"FROM: {user_name} (Registered Son: {son_phone})\n"
        f"TO: {father_name} (Primary Contact: {father_phone})\n"
        f"STATUS: CRITICAL PANIC MODE TRIGGERED!\n"
        f"BATTERY: {payload.battery_percentage}%\n"
        f"LIVE GOOGLE MAPS RESCUE LINK: {google_maps_url}\n"
        f"TIME: {now.strftime('%I:%M %p UTC')}\n"
        f"Immediate rescue or police dispatch requested!"
    )
    whatsapp_url = f"https://wa.me/{clean_num}?text={wa_msg}"

    # Insert Critical Alert for Primary Contact
    cursor.execute("""
        INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
        VALUES (?, ?, ?, 'PANIC_ACTIVATED', 'CRITICAL', '🔴 PANIC MODE ACTIVATED', ?, 0, ?)
    """, (
        alert_id, payload.user_id, "parent_rajesh",
        f"SOS from {user_name} ({son_phone}) dispatched to Primary Contact {father_name} ({parent_whatsapp}). Battery: {payload.battery_percentage}%.",
        now_iso
    ))

    conn.commit()
    conn.close()

    # Dual-write sync to Supabase Cloud
    try:
        from backend.app.supabase_client import sync_panic_to_supabase, sync_alert_to_supabase
        await sync_panic_to_supabase({
            "id": panic_id,
            "user_id": payload.user_id,
            "son_phone": son_phone,
            "father_whatsapp": parent_whatsapp,
            "latitude": payload.latitude,
            "longitude": payload.longitude,
            "battery_at_panic": payload.battery_percentage,
            "status": "ACTIVE",
            "google_maps_url": google_maps_url,
            "whatsapp_dispatch_url": whatsapp_url
        })
        await sync_alert_to_supabase({
            "id": alert_id,
            "user_id": payload.user_id,
            "alert_type": "PANIC_ACTIVATED",
            "severity": "CRITICAL",
            "title": "🔴 PANIC MODE ACTIVATED",
            "message": f"SOS from {user_name} sent to {parent_whatsapp}",
            "recipient_phone": parent_whatsapp,
            "whatsapp_sent": True
        })
    except Exception as e:
        print(f"[Panic] Supabase non-fatal sync: {e}")

    # WebSocket Broadcast to Parent Dashboard
    broadcast_data = {
        "event": "PANIC_STATE_CHANGED",
        "panic_active": True,
        "panic_id": panic_id,
        "user_id": payload.user_id,
        "user_name": user_name,
        "son_phone": son_phone,
        "activated_at": now_iso,
        "stage": "1_INITIATED",
        "location": {
            "latitude": payload.latitude,
            "longitude": payload.longitude
        },
        "battery_percentage": payload.battery_percentage,
        "alarm_sound": True,
        "target_sound_role": "PARENT",     # SOUND ONLY ON FATHER/PARENT DEVICE
        "silent_on_son": True,             # STEALTH SILENT MODE ON SON DEVICE
        "whatsapp_url": whatsapp_url,
        "google_maps_url": google_maps_url,
        "parent_whatsapp": parent_whatsapp,
        "primary_contact_phone": father_phone,
        "message": f"🔴 EMERGENCY: {user_name} triggered Panic Mode!"
    }
    await ws_manager.broadcast(broadcast_data)

    return {
        "status": "success",
        "panic_id": panic_id,
        "activated_at": now_iso,
        "stage": "1_INITIATED",
        "alarm_sound": True,
        "target_sound_role": "PARENT",
        "silent_on_son": True,
        "whatsapp_url": whatsapp_url,
        "google_maps_url": google_maps_url,
        "son_phone": son_phone,
        "parent_whatsapp": parent_whatsapp,
        "primary_contact_phone": father_phone,
        "message": f"Panic Mode active. Emergency siren triggered on Father's device ({parent_whatsapp}) and stealth silent on Son's device."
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
