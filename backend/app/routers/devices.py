"""
SafeGrid - Devices & Heartbeat API Router
"""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List, Optional
from pydantic import BaseModel

from ..models import DeviceHeartbeatPayload, HeartbeatResponse, SafetyStatus, ConnectionStatus
from ..database import get_db_connection
from ..safety_engine import (
    classify_connection_status,
    calculate_location_confidence,
    compute_safety_score,
    synthesize_emergency_summary
)
from ..geofence_engine import evaluate_zones
from ..geocoding import reverse_geocode
from ..ws_manager import ws_manager
from ..notifier import resolve_parent_recipient, dispatch_whatsapp_and_sms
from ..security import require_authenticated_user, ensure_user_or_guardian_access

router = APIRouter(prefix="/api/devices", tags=["devices"])

@router.post("/heartbeat", response_model=Dict[str, Any])
async def ingest_heartbeat(
    payload: DeviceHeartbeatPayload,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, payload.user_id)
    """
    Ingest regular/elevated/panic heartbeat from mobile device.
    Evaluates zones, battery thresholds, connection status, resolves Google Maps address, and calculates safety score.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    hb_id = str(uuid.uuid4())
    loc_id = str(uuid.uuid4())

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # 0. Ensure user and device exist in database to prevent foreign key errors
        cursor.execute("SELECT id FROM users WHERE id = ?", (payload.user_id,))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT OR IGNORE INTO users (id, email, password_hash, full_name, phone_number, role, created_at)
                VALUES (?, ?, 'hash', 'Active Ward', '+91 90000 11111', 'USER', ?)
            """, (payload.user_id, f"{payload.user_id}@safegrid.local", now_iso))

        cursor.execute("""
            INSERT INTO devices (id, user_id, device_name, platform, is_active, last_heartbeat_at, created_at)
            VALUES (?, ?, 'Primary Device', 'Smartphone', 1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                last_heartbeat_at = excluded.last_heartbeat_at,
                is_active = excluded.is_active
        """, (payload.device_id, payload.user_id, now_iso, now_iso))

        # 1. Update device last seen
        cursor.execute("""
            UPDATE devices
            SET last_heartbeat_at = ?, is_active = ?
            WHERE id = ?
        """, (now_iso, 0 if payload.network_type.value == "OFFLINE" else 1, payload.device_id))

        # 2. Query safe & danger zones
        cursor.execute("SELECT * FROM safe_zones WHERE user_id = ? AND enabled = 1", (payload.user_id,))
        safe_zones = [dict(r) for r in cursor.fetchall()]

        cursor.execute("SELECT * FROM danger_zones WHERE enabled = 1")
        danger_zones = [dict(r) for r in cursor.fetchall()]

        # 3. Evaluate zones
        zone_eval = evaluate_zones(payload.latitude, payload.longitude, safe_zones, danger_zones)
        matched_danger = zone_eval["matched_danger_zones"]
        matched_safe = zone_eval["matched_safe_zones"]

        # Determine safety status
        if payload.panic_status:
            safety_status = SafetyStatus.PANIC
        elif matched_danger:
            safety_status = SafetyStatus.DANGER_ZONE
        elif payload.battery_percentage <= 10:
            safety_status = SafetyStatus.LOW_BATTERY
        elif matched_safe:
            safety_status = SafetyStatus.SAFE_ZONE
        elif payload.motion_activity in ["WALKING", "RUNNING", "VEHICLE"]:
            safety_status = SafetyStatus.MOVING
        else:
            safety_status = SafetyStatus.SAFE

        # 4. Connection status classification
        conn_status, conn_label, conn_desc = classify_connection_status(
            last_heartbeat_iso=now_iso,
            last_battery_pct=payload.battery_percentage,
            motion_activity=payload.motion_activity,
            simulated_network=payload.network_type.value,
            current_time=now
        )

        # 5. Location confidence
        confidence = calculate_location_confidence(
            source="GPS" if payload.gps_status == "ACTIVE" else "NETWORK",
            accuracy_m=payload.gps_accuracy,
            recorded_iso=now_iso,
            current_time=now
        )

        # 6. Safety Score
        safety_score, score_breakdown = compute_safety_score(
            connection_status=conn_status,
            battery_pct=payload.battery_percentage,
            confidence=confidence,
            zone_status=zone_eval["status_label"],
            panic_active=payload.panic_status
        )

        # 7. Resolve Google Maps Street Address
        resolved_address = reverse_geocode(payload.latitude, payload.longitude)
        loc_label = f"{zone_eval['summary']} ({resolved_address})"

        # 8. Insert Heartbeat record
        cursor.execute("""
            INSERT INTO device_heartbeats (
                id, device_id, user_id, battery_percentage, is_charging, network_type,
                gps_status, bluetooth_status, app_status, motion_activity,
                latitude, longitude, gps_accuracy, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            hb_id, payload.device_id, payload.user_id, payload.battery_percentage,
            1 if payload.is_charging else 0, payload.network_type.value,
            payload.gps_status, payload.bluetooth_status, payload.app_status,
            payload.motion_activity, payload.latitude, payload.longitude,
            payload.gps_accuracy, now_iso
        ))

        # 9. Insert/Update Location
        cursor.execute("UPDATE locations SET is_live = 0 WHERE user_id = ?", (payload.user_id,))
        
        cursor.execute("""
            INSERT INTO locations (
                id, user_id, device_id, latitude, longitude, accuracy,
                source, confidence, is_live, location_label, recorded_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
        """, (
            loc_id, payload.user_id, payload.device_id, payload.latitude, payload.longitude,
            payload.gps_accuracy, "GPS" if payload.gps_status == "ACTIVE" else "NETWORK",
            confidence.value, loc_label, now_iso, now_iso
        ))

        # 10. Trigger Zone Entry Alert if entered danger zone
        recipient = resolve_parent_recipient(cursor, payload.user_id)
        pending_notifications = []
        if matched_danger:
            alert_id = str(uuid.uuid4())
            danger_name = matched_danger[0]["name"]
            danger_msg = f"{recipient['child_name']} entered {danger_name} ({matched_danger[0]['risk_level']}). Reason: {matched_danger[0]['reason']} | Maps: https://www.google.com/maps?q={payload.latitude},{payload.longitude}"
            cursor.execute("""
                INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
                VALUES (?, ?, ?, 'DANGER_ZONE_ENTERED', 'CRITICAL', 'Entered Elevated Risk Zone', ?, 0, ?)
            """, (alert_id, payload.user_id, recipient["parent_id"], danger_msg, now_iso))
            pending_notifications.append(danger_msg)

        # 11. Low Battery Alert
        if payload.battery_percentage <= 5:
            alert_id = str(uuid.uuid4())
            bat_msg = f"{recipient['child_name']}'s phone battery is critical at {payload.battery_percentage}%. Location: {resolved_address} | Maps: https://www.google.com/maps?q={payload.latitude},{payload.longitude}"
            cursor.execute("""
                INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
                VALUES (?, ?, ?, 'BATTERY_CRITICAL', 'WARNING', 'Battery Critical (<=5%)', ?, 0, ?)
            """, (alert_id, payload.user_id, recipient["parent_id"], bat_msg, now_iso))
            pending_notifications.append(bat_msg)

        conn.commit()

        for note_msg in pending_notifications:
            try:
                await dispatch_whatsapp_and_sms(
                    recipient["parent_phone"],
                    note_msg,
                    whatsapp_phone=recipient["parent_whatsapp"],
                    include_client_links=False,
                )
            except Exception:
                pass

        # Dual-write sync location to Supabase
        try:
            from backend.app.supabase_client import sync_location_to_supabase
            await sync_location_to_supabase({
                "id": loc_id,
                "user_id": payload.user_id,
                "latitude": payload.latitude,
                "longitude": payload.longitude,
                "accuracy": payload.gps_accuracy,
                "location_label": loc_label,
                "address": resolved_address,
                "is_live": payload.network_type.value != "OFFLINE"
            })
        except Exception:
            pass
    finally:
        conn.close()

    # Real-time WebSocket Broadcast
    broadcast_data = {
        "event": "HEARTBEAT_UPDATE",
        "user_id": payload.user_id,
        "device_id": payload.device_id,
        "timestamp": now_iso,
        "location": {
            "latitude": payload.latitude,
            "longitude": payload.longitude,
            "accuracy": payload.gps_accuracy,
            "label": loc_label,
            "address": resolved_address,
            "confidence": confidence.value,
            "is_live": payload.network_type.value != "OFFLINE"
        },
        "telemetry": {
            "battery_percentage": payload.battery_percentage,
            "is_charging": payload.is_charging,
            "network_type": payload.network_type.value,
            "gps_status": payload.gps_status,
            "bluetooth_status": payload.bluetooth_status,
            "motion": payload.motion_activity
        },
        "safety_status": safety_status.value,
        "safety_score": safety_score,
        "score_breakdown": score_breakdown,
        "connection_status": conn_status.value,
        "zone_eval": zone_eval
    }
    await ws_manager.broadcast(broadcast_data)

    return {
        "status": "success",
        "received_at": now_iso,
        "safety_score": safety_score,
        "safety_status": safety_status.value,
        "connection_status": conn_status.value,
        "zone_eval": zone_eval,
        "resolved_address": resolved_address
    }

@router.get("/{user_id}")
async def get_user_devices(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Get all devices registered to a user."""
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM devices WHERE user_id = ?", (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"devices": [dict(r) for r in rows]}

@router.get("/status/{user_id}")
async def get_device_status(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Get latest aggregated status for a user's primary device (even if offline)."""
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM devices WHERE user_id = ?
        ORDER BY created_at DESC LIMIT 1
    """, (user_id,))
    device = cursor.fetchone()

    cursor.execute("""
        SELECT * FROM device_heartbeats WHERE user_id = ?
        ORDER BY recorded_at DESC LIMIT 1
    """, (user_id,))
    last_hb = cursor.fetchone()

    cursor.execute("""
        SELECT * FROM locations WHERE user_id = ?
        ORDER BY recorded_at DESC LIMIT 1
    """, (user_id,))
    last_loc = cursor.fetchone()

    cursor.execute("""
        SELECT * FROM panic_events WHERE user_id = ? AND status = 'ACTIVE'
        ORDER BY activated_at DESC LIMIT 1
    """, (user_id,))
    panic = cursor.fetchone()

    recipient = resolve_parent_recipient(cursor, user_id)
    parent_id = recipient["parent_id"]
    cursor.execute("""
        SELECT * FROM locations WHERE user_id = ?
        ORDER BY recorded_at DESC LIMIT 1
    """, (parent_id,))
    parent_loc_row = cursor.fetchone()

    conn.close()

    if not device:
        # Fallback dummy device object if user registered without hardware yet
        device = {
            "id": "device_pixel7",
            "user_id": user_id,
            "device_name": "Siddhu's Pixel 7",
            "platform": "Android 14",
            "is_active": 1
        }

    hb_dict = dict(last_hb) if last_hb else {
        "battery_percentage": 50,
        "motion_activity": "STATIONARY",
        "network_type": "4G",
        "recorded_at": datetime.now(timezone.utc).isoformat()
    }
    loc_dict = dict(last_loc) if last_loc else {
        "latitude": 13.0820,
        "longitude": 80.2150,
        "accuracy": 15.0,
        "source": "GPS",
        "location_label": "GPS Coordinates: 13.0820°N, 80.2150°E",
        "recorded_at": hb_dict["recorded_at"]
    }

    now = datetime.now(timezone.utc)
    conn_status, conn_label, conn_desc = classify_connection_status(
        last_heartbeat_iso=hb_dict.get("recorded_at", loc_dict["recorded_at"]),
        last_battery_pct=hb_dict.get("battery_percentage", 50),
        motion_activity=hb_dict.get("motion_activity", "STATIONARY"),
        simulated_network=hb_dict.get("network_type", "4G"),
        current_time=now
    )

    confidence = calculate_location_confidence(
        source=loc_dict.get("source", "GPS"),
        accuracy_m=loc_dict.get("accuracy", 10.0),
        recorded_iso=loc_dict["recorded_at"],
        current_time=now
    )

    safety_score, breakdown = compute_safety_score(
        connection_status=conn_status,
        battery_pct=hb_dict.get("battery_percentage", 50),
        confidence=confidence,
        zone_status="NORMAL_AREA",
        panic_active=panic is not None
    )

    return {
        "user_id": user_id,
        "device": dict(device) if hasattr(device, 'keys') else device,
        "last_heartbeat": hb_dict,
        "last_location": loc_dict,
        "parent_location": dict(parent_loc_row) if parent_loc_row else None,
        "parent_name": recipient["parent_name"],
        "parent_phone": recipient["parent_phone"],
        "parent_whatsapp": recipient["parent_whatsapp"],
        "panic_active": panic is not None,
        "panic_details": dict(panic) if panic else None,
        "connection_status": conn_status.value,
        "connection_label": conn_label,
        "connection_desc": conn_desc,
        "confidence": confidence.value,
        "safety_score": safety_score,
        "score_breakdown": breakdown
    }


class ParentLocationPayload(BaseModel):
    parent_id: str = "parent_rajesh"
    latitude: float
    longitude: float
    accuracy: float = 15.0
    label: Optional[str] = "Parent Live Location"


@router.post("/parent-location")
async def update_parent_location(
    payload: ParentLocationPayload,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Store the Parent Portal's live GPS location so both Parent and Child appear on the map."""
    ensure_user_or_guardian_access(current_user, payload.parent_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    dev_id = f"dev_{payload.parent_id}"
    loc_id = str(uuid.uuid4())
    addr = reverse_geocode(payload.latitude, payload.longitude)

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE id = ?", (payload.parent_id,))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT OR IGNORE INTO users (id, email, password_hash, full_name, phone_number, role, created_at)
                VALUES (?, ?, 'hash', 'Parent / Guardian', '+91 7010569306', 'PARENT', ?)
            """, (payload.parent_id, f"{payload.parent_id}@safegrid.local", now_iso))

        cursor.execute("""
            INSERT INTO devices (id, user_id, device_name, platform, is_active, last_heartbeat_at, created_at)
            VALUES (?, ?, 'Parent Device', 'Browser', 1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET last_heartbeat_at = excluded.last_heartbeat_at, is_active = 1
        """, (dev_id, payload.parent_id, now_iso, now_iso))

        cursor.execute("UPDATE locations SET is_live = 0 WHERE user_id = ?", (payload.parent_id,))
        cursor.execute("""
            INSERT INTO locations (
                id, user_id, device_id, latitude, longitude, accuracy,
                source, confidence, is_live, location_label, recorded_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'GPS', 'HIGH', 1, ?, ?, ?)
        """, (
            loc_id, payload.parent_id, dev_id, payload.latitude, payload.longitude,
            payload.accuracy, payload.label or addr, now_iso, now_iso
        ))
        conn.commit()
    finally:
        conn.close()

    await ws_manager.broadcast({
        "event": "PARENT_LOCATION_UPDATE",
        "parent_id": payload.parent_id,
        "latitude": payload.latitude,
        "longitude": payload.longitude,
        "accuracy": payload.accuracy,
        "label": addr,
        "recorded_at": now_iso,
    })

    return {
        "status": "success",
        "parent_id": payload.parent_id,
        "latitude": payload.latitude,
        "longitude": payload.longitude,
        "address": addr,
    }
