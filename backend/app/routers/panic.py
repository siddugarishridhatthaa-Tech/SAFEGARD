"""
SafeGrid - Panic Mode & Escalation API Router
"""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, Optional

from ..models import PanicActivationRequest, PanicCancelRequest, PanicStage
from ..database import get_db_connection
from ..ws_manager import ws_manager
from ..notifier import resolve_parent_recipient, dispatch_whatsapp_and_sms
from ..safety_engine import haversine_distance
from ..geocoding import reverse_geocode
from ..security import require_authenticated_user, ensure_user_or_guardian_access

router = APIRouter(prefix="/api/panic", tags=["panic"])


@router.post("/activate")
async def activate_panic(
    payload: PanicActivationRequest,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, payload.user_id)
    """
    Trigger Panic Mode (2-second hold in Child Portal).
    1. Records panic event cleanly in panic_events.
    2. Collects full telemetry (battery, charging, network, live GPS, accuracy, nearest police).
    3. Sends alert strictly to Parent's registered number via BOTH WhatsApp and SMS (never child's number).
    4. Triggers loud emergency siren broadcast for Parent Portal only (silent on Child Portal).
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    panic_id = str(uuid.uuid4())
    alert_id = str(uuid.uuid4())

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # Ensure user and device exist so foreign keys never block an emergency SOS
        cursor.execute("""
            INSERT OR IGNORE INTO users (id, email, password_hash, full_name, phone_number, role, created_at)
            VALUES (?, ?, 'sos_auto', 'Child Device', '+91 90000 11111', 'USER', ?)
        """, (payload.user_id, f"{payload.user_id}@safegrid.local", now_iso))

        cursor.execute("""
            INSERT OR IGNORE INTO devices (id, user_id, device_name, platform, is_active, last_heartbeat_at, created_at)
            VALUES (?, ?, 'Child Mobile', 'Smartphone', 1, ?, ?)
        """, (payload.device_id, payload.user_id, now_iso, now_iso))

        # Cancel any previous active panic cleanly using valid CHECK status
        cursor.execute("""
            UPDATE panic_events
            SET status = 'CANCELLED', resolved_at = ?, resolved_reason = 'Superseded by new SOS',
                cancelled_at = ?, cancel_reason = 'Superseded by new SOS'
            WHERE user_id = ? AND status = 'ACTIVE'
        """, (now_iso, now_iso, payload.user_id))

        # Insert new panic event compatible with both fresh and migrated schemas
        cursor.execute("""
            INSERT INTO panic_events (
                id, user_id, device_id, stage, status, activated_at,
                last_escalated_at, latitude, longitude, battery_at_panic, battery_percentage
            ) VALUES (?, ?, ?, '1_INITIATED', 'ACTIVE', ?, ?, ?, ?, ?, ?)
        """, (
            panic_id, payload.user_id, payload.device_id, now_iso,
            now_iso, payload.latitude, payload.longitude, payload.battery_percentage, payload.battery_percentage
        ))

        # Resolve strictly the Parent's registered phone/WhatsApp (excludes child's number)
        recipient = resolve_parent_recipient(cursor, payload.user_id)
        child_name = recipient["child_name"]
        parent_id = recipient["parent_id"]
        parent_name = recipient["parent_name"]
        parent_phone = recipient["parent_phone"]
        parent_whatsapp = recipient["parent_whatsapp"]

        # Resolve latest location label and nearest police station
        resolved_addr = payload.location_label or reverse_geocode(payload.latitude, payload.longitude)
        cursor.execute("SELECT name, phone_number, latitude, longitude FROM police_stations")
        nearest_station = None
        min_dist = float("inf")
        for st in cursor.fetchall():
            d = haversine_distance(payload.latitude, payload.longitude, st["latitude"], st["longitude"])
            if d < min_dist:
                min_dist = d
                nearest_station = {
                    "name": st["name"],
                    "phone_number": st["phone_number"],
                    "distance_km": round(d / 1000.0, 2),
                }

        google_maps_url = f"https://www.google.com/maps?q={payload.latitude},{payload.longitude}"
        charging_txt = "Charging" if payload.is_charging else "Unplugged"
        acc_txt = f"±{round(payload.gps_accuracy or 10)}m"
        station_txt = (
            f"{nearest_station['name']} ({nearest_station['distance_km']} km, {nearest_station['phone_number']})"
            if nearest_station else "Emergency 100"
        )

        alert_message = (
            f"🚨 GUARDNEXA EMERGENCY SOS ALERT!\n"
            f"Child: {child_name}\n"
            f"To Guardian: {parent_name}\n"
            f"Battery: {payload.battery_percentage}% ({charging_txt})\n"
            f"Network: {payload.network_type or '4G'}\n"
            f"Location: {resolved_addr}\n"
            f"Coordinates: {payload.latitude:.5f}, {payload.longitude:.5f} ({acc_txt})\n"
            f"Live Google Maps: {google_maps_url}\n"
            f"Nearest Police: {station_txt}\n"
            f"Time: {now.strftime('%I:%M %p UTC')}\n"
            f"Reason: {payload.reason or '2-second Panic Hold'}"
        )

        # Insert Critical Alert strictly for Parent
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'PANIC_ACTIVATED', 'CRITICAL', '🔴 PANIC SOS ACTIVATED', ?, 0, ?)
        """, (
            alert_id, payload.user_id, parent_id,
            f"SOS from {child_name} sent to Parent ({parent_phone or parent_whatsapp}). Battery: {payload.battery_percentage}% ({charging_txt}), Network: {payload.network_type}, Location: {resolved_addr}.",
            now_iso
        ))

        conn.commit()
    finally:
        conn.close()

    # Dispatch BOTH WhatsApp AND normal SMS strictly to Parent's registered number
    delivery = await dispatch_whatsapp_and_sms(
        to_phone=parent_phone,
        message=alert_message,
        whatsapp_phone=parent_whatsapp,
        include_client_links=True,
    )

    # Dual-write sync to Supabase Cloud
    try:
        from backend.app.supabase_client import sync_panic_to_supabase, sync_alert_to_supabase
        await sync_panic_to_supabase({
            "id": panic_id,
            "user_id": payload.user_id,
            "father_whatsapp": parent_whatsapp,
            "latitude": payload.latitude,
            "longitude": payload.longitude,
            "battery_at_panic": payload.battery_percentage,
            "status": "ACTIVE",
            "google_maps_url": google_maps_url,
            "whatsapp_dispatch_url": delivery.get("whatsapp_url", "")
        })
        await sync_alert_to_supabase({
            "id": alert_id,
            "user_id": payload.user_id,
            "alert_type": "PANIC_ACTIVATED",
            "severity": "CRITICAL",
            "title": "🔴 PANIC SOS ACTIVATED",
            "message": alert_message,
            "recipient_phone": parent_whatsapp or parent_phone,
            "whatsapp_sent": delivery["whatsapp_sent"]
        })
    except Exception as e:
        print(f"[Panic] Supabase non-fatal sync: {e}")

    # WebSocket Broadcast to Parent Portal (loud alarm ONLY on Parent Portal)
    broadcast_data = {
        "event": "PANIC_STATE_CHANGED",
        "panic_active": True,
        "panic_id": panic_id,
        "user_id": payload.user_id,
        "user_name": child_name,
        "activated_at": now_iso,
        "stage": "1_INITIATED",
        "location": {
            "latitude": payload.latitude,
            "longitude": payload.longitude,
            "accuracy": payload.gps_accuracy,
            "address": resolved_addr,
        },
        "battery_percentage": payload.battery_percentage,
        "is_charging": payload.is_charging,
        "network_type": payload.network_type,
        "nearest_station": nearest_station,
        "alarm_sound": True,
        "target_sound_role": "PARENT",
        "silent_on_son": True,
        "whatsapp_url": delivery.get("whatsapp_url", ""),
        "sms_url": delivery.get("sms_url", ""),
        "whatsapp_sent": delivery["whatsapp_sent"],
        "sms_sent": delivery["sms_sent"],
        "google_maps_url": google_maps_url,
        "parent_whatsapp": parent_whatsapp,
        "primary_contact_phone": parent_phone,
        "message": f"🔴 EMERGENCY: {child_name} triggered Panic Mode!"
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
        "whatsapp_url": delivery.get("whatsapp_url", ""),
        "sms_url": delivery.get("sms_url", ""),
        "whatsapp_sent": delivery["whatsapp_sent"],
        "sms_sent": delivery["sms_sent"],
        "google_maps_url": google_maps_url,
        "nearest_station": nearest_station,
        "parent_whatsapp": parent_whatsapp,
        "primary_contact_phone": parent_phone,
        "alert_message": alert_message,
        "message": f"Panic SOS sent to Parent ({parent_phone or parent_whatsapp}) via WhatsApp & SMS. Siren sounding on Parent Portal."
    }


@router.post("/cancel")
async def cancel_panic(
    payload: PanicCancelRequest,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Cancel active Panic Mode with confirmation log."""
    ensure_user_or_guardian_access(current_user, payload.user_id)
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        recipient = resolve_parent_recipient(cursor, payload.user_id)

        cursor.execute("""
            UPDATE panic_events
            SET status = 'CANCELLED', resolved_at = ?, resolved_reason = ?,
                cancelled_at = ?, cancel_reason = ?
            WHERE user_id = ? AND status = 'ACTIVE'
        """, (now_iso, payload.reason, now_iso, payload.reason, payload.user_id))

        alert_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'PANIC_CANCELLED', 'INFO', '🟢 Panic Mode Cancelled', ?, 0, ?)
        """, (
            alert_id, payload.user_id, recipient["parent_id"],
            f"{recipient['child_name']} cancelled Panic Mode ({payload.reason}).",
            now_iso
        ))
        conn.commit()
    finally:
        conn.close()

    await ws_manager.broadcast({
        "event": "PANIC_STATE_CHANGED",
        "panic_active": False,
        "user_id": payload.user_id,
        "cancelled_at": now_iso,
        "reason": payload.reason,
        "message": "🟢 Panic Mode was cancelled by user."
    })

    return {
        "status": "success",
        "cancelled_at": now_iso,
        "message": "Panic Mode cancelled safely."
    }


@router.get("/status/{user_id}")
async def get_panic_status(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Get active panic details if any."""
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM panic_events WHERE user_id = ? AND status = 'ACTIVE'
            ORDER BY activated_at DESC LIMIT 1
        """, (user_id,))
        row = cursor.fetchone()
    finally:
        conn.close()

    return {
        "panic_active": row is not None,
        "details": dict(row) if row else None
    }


@router.get("/active-any")
async def get_any_active_panic(
    parent_id: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """
    Check if any child linked to the authenticated parent (or the authenticated user)
    currently has an ACTIVE panic.
    """
    effective_parent_id = parent_id or current_user.get("sub")
    if parent_id and current_user.get("role", "").upper() != "ADMIN" and parent_id != current_user.get("sub"):
        raise HTTPException(status_code=403, detail="Forbidden")
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        row = None
        if effective_parent_id:
            cursor.execute("""
                SELECT p.*, u.full_name AS child_name
                FROM panic_events p
                JOIN parent_child_relationships r ON r.child_id = p.user_id
                LEFT JOIN users u ON u.id = p.user_id
                WHERE r.parent_id = ? AND r.status = 'APPROVED' AND p.status = 'ACTIVE'
                ORDER BY p.activated_at DESC LIMIT 1
            """, (effective_parent_id,))
            row = cursor.fetchone()

        if not row:
            cursor.execute("""
                SELECT p.*, u.full_name AS child_name
                FROM panic_events p
                LEFT JOIN users u ON u.id = p.user_id
                WHERE p.user_id = ? AND p.status = 'ACTIVE'
                ORDER BY p.activated_at DESC LIMIT 1
            """, (current_user.get("sub"),))
            row = cursor.fetchone()

        if not row and str(current_user.get("role", "")).upper() == "ADMIN":
            cursor.execute("""
                SELECT p.*, u.full_name AS child_name
                FROM panic_events p
                LEFT JOIN users u ON u.id = p.user_id
                WHERE p.status = 'ACTIVE'
                ORDER BY p.activated_at DESC LIMIT 1
            """)
            row = cursor.fetchone()

        if not row:
            return {"panic_active": False, "details": None}

        d = dict(row)
        recipient = resolve_parent_recipient(cursor, d["user_id"])
        return {
            "panic_active": True,
            "user_id": d["user_id"],
            "child_name": d.get("child_name") or recipient["child_name"],
            "parent_phone": recipient["parent_phone"],
            "parent_whatsapp": recipient["parent_whatsapp"],
            "details": d,
        }
    finally:
        conn.close()
