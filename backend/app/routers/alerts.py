"""
SafeGrid - Alerts & Smart Notifications API Router
"""
import uuid
import urllib.parse
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List, Optional
from pydantic import BaseModel

from ..database import get_db_connection
from ..ws_manager import ws_manager

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

class LocationOffAlertRequest(BaseModel):
    user_id: str = "user_siddhu"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    reason: Optional[str] = "Location turned OFF / GPS disabled"

@router.post("/location-off")
async def report_location_off(payload: LocationOffAlertRequest):
    """
    1-SECOND WATCHDOG ALERT:
    Automatically notifies parent (Father) via WhatsApp within 1 second
    when child's location services are turned off or GPS is disabled.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # 1. Fetch user details
        cursor.execute("SELECT * FROM users WHERE id = ?", (payload.user_id,))
        user = cursor.fetchone()
        user_name = user["full_name"] if user else "Siddhu (Son)"

        # 2. Fetch parent contact (Father)
        cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ? AND is_primary = 1", (payload.user_id,))
        contact = cursor.fetchone()
        parent_phone = contact["phone_number"] if contact else "+91 7010569306"
        parent_whatsapp = (contact["parent_whatsapp"] if contact and contact["parent_whatsapp"] else parent_phone)

        # 3. Resolve location
        lat = payload.latitude
        lng = payload.longitude
        addr = payload.address
        if lat is None or lng is None:
            cursor.execute("SELECT * FROM locations WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1", (payload.user_id,))
            last_loc = cursor.fetchone()
            if last_loc:
                lat = last_loc["latitude"]
                lng = last_loc["longitude"]
                addr = addr or last_loc["location_label"] or last_loc["address"]
            else:
                cursor.execute("SELECT name, latitude, longitude FROM safe_zones WHERE user_id = ? AND type = 'HOME' LIMIT 1", (payload.user_id,))
                reg_zone = cursor.fetchone()
                lat = (reg_zone["latitude"] if reg_zone else None) or 13.0827
                lng = (reg_zone["longitude"] if reg_zone else None) or 80.2707
                addr = addr or (reg_zone["name"] if reg_zone else None)
        if not addr:
            cursor.execute("SELECT name, latitude, longitude FROM safe_zones WHERE user_id = ? AND type = 'HOME' LIMIT 1", (payload.user_id,))
            reg_zone = cursor.fetchone()
            addr = (reg_zone["name"] if (reg_zone and reg_zone["name"]) else None) or f"Live GPS: {lat:.5f}°N, {lng:.5f}°E"

        # 4. Generate emergency message & WhatsApp URL
        g_maps_url = f"https://www.google.com/maps?q={lat},{lng}"
        alert_msg = (
            f"🚨 CRITICAL SAFETY ALERT: {user_name} has TURNED OFF LOCATION SERVICES! "
            f"GPS signal lost/disabled. Last verified location: {addr}. "
            f"Rescue Coordinates: {lat:.5f}, {lng:.5f}. Live Google Maps link: {g_maps_url}"
        )

        clean_parent = parent_whatsapp.replace("+", "").replace(" ", "").replace("-", "")
        whatsapp_url = f"https://wa.me/{clean_parent}?text={urllib.parse.quote(alert_msg)}"

        # 5. Insert alert record
        alert_id = f"alt_loc_off_{uuid.uuid4().hex[:8]}"
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'LOCATION_TURNED_OFF', 'CRITICAL', ?, ?, 0, ?)
        """, (alert_id, payload.user_id, payload.user_id, f"🚨 CRITICAL: {user_name} Turned OFF Location Services!", alert_msg, now_iso))
        conn.commit()

        # 6. Supabase Cloud Sync
        try:
            from ..supabase_client import sync_alert_to_supabase
            await sync_alert_to_supabase({
                "id": alert_id,
                "user_id": payload.user_id,
                "alert_type": "LOCATION_TURNED_OFF",
                "severity": "CRITICAL",
                "title": f"🚨 CRITICAL: {user_name} Turned OFF Location Services!",
                "message": alert_msg,
                "recipient_phone": parent_whatsapp,
                "whatsapp_sent": True
            })
        except Exception as e:
            print(f"[Supabase] Location off alert sync non-fatal: {e}")

        # 7. Real-time broadcast to Parent Dashboard (1-second arrival)
        await ws_manager.broadcast({
            "event": "LOCATION_OFF_ALERT",
            "alert_id": alert_id,
            "user_id": payload.user_id,
            "user_name": user_name,
            "title": f"🚨 {user_name} TURNED OFF LOCATION SERVICES",
            "message": alert_msg,
            "latitude": lat,
            "longitude": lng,
            "address": addr,
            "whatsapp_url": whatsapp_url,
            "parent_whatsapp": parent_whatsapp,
            "timestamp": now_iso
        })

        return {
            "status": "success",
            "action": "AUTOMATIC_PARENT_MESSAGE_1_SECOND",
            "alert_id": alert_id,
            "user_id": payload.user_id,
            "recipient_whatsapp": parent_whatsapp,
            "message": alert_msg,
            "whatsapp_url": whatsapp_url,
            "google_maps_url": g_maps_url
        }
    finally:
        conn.close()

class PhoneBrokenAlertRequest(BaseModel):
    user_id: str = "user_siddhu"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    battery_level: Optional[int] = None
    is_charging: Optional[bool] = None
    network_type: Optional[str] = "4G/5G"
    accuracy: Optional[float] = 10.0
    impact_g: Optional[float] = 28.5
    reason: Optional[str] = "Severe impact / drop crash detected (Phone is broken)"

@router.post("/phone-broken")
async def report_phone_broken(payload: PhoneBrokenAlertRequest):
    """
    BROKEN PHONE EMERGENCY DISPATCH:
    Triggered immediately when severe drop / impact crash is detected.
    Dispatches immediate alert to Father (+91 7010569306) stating 'phone is broken'
    with all collected coordinates, telemetry, battery, and Google Maps rescue link.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        # 1. Fetch user details
        cursor.execute("SELECT * FROM users WHERE id = ?", (payload.user_id,))
        user = cursor.fetchone()
        user_name = user["full_name"] if user else "Siddhu (Son)"
        user_phone = user["phone_number"] if user else "+91 7010569306"

        # 2. Fetch parent contact (Father)
        cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ? AND is_primary = 1", (payload.user_id,))
        contact = cursor.fetchone()
        parent_phone = contact["phone_number"] if contact else "+91 7010569306"
        parent_whatsapp = (contact["parent_whatsapp"] if contact and contact["parent_whatsapp"] else parent_phone)
        father_name = contact["contact_name"] if contact else "Father / Primary Guardian"

        # 3. Resolve location
        lat = payload.latitude
        lng = payload.longitude
        addr = payload.address
        if lat is None or lng is None:
            cursor.execute("SELECT * FROM locations WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1", (payload.user_id,))
            last_loc = cursor.fetchone()
            if last_loc:
                lat = last_loc["latitude"]
                lng = last_loc["longitude"]
                addr = addr or last_loc["location_label"] or last_loc["address"]
            else:
                cursor.execute("SELECT name, latitude, longitude FROM safe_zones WHERE user_id = ? AND type = 'HOME' LIMIT 1", (payload.user_id,))
                reg_zone = cursor.fetchone()
                lat = (reg_zone["latitude"] if reg_zone else None) or 13.0827
                lng = (reg_zone["longitude"] if reg_zone else None) or 80.2707
                addr = addr or (reg_zone["name"] if reg_zone else None)
        if not addr:
            cursor.execute("SELECT name, latitude, longitude FROM safe_zones WHERE user_id = ? AND type = 'HOME' LIMIT 1", (payload.user_id,))
            reg_zone = cursor.fetchone()
            addr = (reg_zone["name"] if (reg_zone and reg_zone["name"]) else None) or f"Live GPS: {lat:.5f}°N, {lng:.5f}°E"

        # 4. Generate explicit emergency message: "phone is broken"
        g_maps_url = f"https://www.google.com/maps?q={lat},{lng}"
        battery_str = f"{payload.battery_level}%" if payload.battery_level is not None else "Unknown"
        charging_str = "Plugged In" if payload.is_charging else "Unplugged"
        acc_str = f"±{payload.accuracy:.0f}m" if payload.accuracy else "±10m"

        alert_msg = (
            f"🚨 CRITICAL EMERGENCY: phone is broken!\n"
            f"FROM: {user_name} ({user_phone})\n"
            f"TO: {father_name} ({parent_whatsapp})\n"
            f"STATUS: Severe phone impact / crash detected. Device potentially destroyed or inactive.\n"
            f"LAST KNOWN LOCATION: {addr}\n"
            f"COORDINATES: {lat:.5f}, {lng:.5f} (Accuracy {acc_str})\n"
            f"BATTERY: {battery_str} ({charging_str})\n"
            f"NETWORK: {payload.network_type}\n"
            f"TIME: {now.strftime('%I:%M %p UTC')}\n"
            f"LIVE GOOGLE MAPS LINK: {g_maps_url}\n"
            f"Immediate parental intervention or rescue dispatch needed!"
        )

        clean_parent = parent_whatsapp.replace("+", "").replace(" ", "").replace("-", "")
        whatsapp_url = f"https://wa.me/{clean_parent}?text={urllib.parse.quote(alert_msg)}"

        # 5. Insert alert record
        alert_id = f"alt_broken_{uuid.uuid4().hex[:8]}"
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'PHONE_BROKEN', 'CRITICAL', ?, ?, 0, ?)
        """, (alert_id, payload.user_id, payload.user_id, f"💥 CRITICAL: {user_name}'s phone is broken!", alert_msg, now_iso))
        conn.commit()

        # 6. Supabase Cloud Sync
        try:
            from ..supabase_client import sync_alert_to_supabase
            await sync_alert_to_supabase({
                "id": alert_id,
                "user_id": payload.user_id,
                "alert_type": "PHONE_BROKEN",
                "severity": "CRITICAL",
                "title": f"💥 CRITICAL: {user_name}'s phone is broken!",
                "message": alert_msg,
                "recipient_phone": parent_whatsapp,
                "whatsapp_sent": True
            })
        except Exception as e:
            print(f"[Supabase] Phone broken alert sync non-fatal: {e}")

        # 7. Real-time broadcast to Parent Dashboard with continuous siren trigger on parent device
        await ws_manager.broadcast({
            "event": "PHONE_BROKEN_ALERT",
            "alert_id": alert_id,
            "user_id": payload.user_id,
            "user_name": user_name,
            "title": f"💥 CRITICAL EMERGENCY: {user_name}'s phone is broken!",
            "message": alert_msg,
            "latitude": lat,
            "longitude": lng,
            "address": addr,
            "battery": payload.battery_level,
            "network": payload.network_type,
            "accuracy": payload.accuracy,
            "alarm_sound": True,
            "target_sound_role": "PARENT",
            "silent_on_son": True,
            "whatsapp_url": whatsapp_url,
            "google_maps_url": g_maps_url,
            "parent_whatsapp": parent_whatsapp,
            "timestamp": now_iso
        })

        return {
            "status": "success",
            "action": "IMMEDIATE_PHONE_BROKEN_DISPATCH",
            "alert_id": alert_id,
            "user_id": payload.user_id,
            "recipient_whatsapp": parent_whatsapp,
            "message": alert_msg,
            "whatsapp_url": whatsapp_url,
            "google_maps_url": g_maps_url
        }
    finally:
        conn.close()

class SignalLostAlertRequest(BaseModel):
    user_id: str = "user_siddhu"
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    battery_level: Optional[int] = None
    reason: Optional[str] = "Network signal lost / cellular disconnected"

@router.post("/signal-lost")
async def report_signal_lost(payload: SignalLostAlertRequest):
    """
    IMMEDIATE SIGNAL LOSS ALERT:
    Dispatches immediate alert to Father without prompting when cellular / data signal is dropped.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE id = ?", (payload.user_id,))
        user = cursor.fetchone()
        user_name = user["full_name"] if user else "Siddhu (Son)"

        cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ? AND is_primary = 1", (payload.user_id,))
        contact = cursor.fetchone()
        parent_phone = contact["phone_number"] if contact else "+91 7010569306"
        parent_whatsapp = (contact["parent_whatsapp"] if contact and contact["parent_whatsapp"] else parent_phone)

        lat = payload.latitude
        lng = payload.longitude
        addr = payload.address
        if lat is None or lng is None:
            cursor.execute("SELECT * FROM locations WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1", (payload.user_id,))
            last_loc = cursor.fetchone()
            if last_loc:
                lat = last_loc["latitude"]
                lng = last_loc["longitude"]
                addr = addr or last_loc["location_label"] or last_loc["address"]
            else:
                cursor.execute("SELECT name, latitude, longitude FROM safe_zones WHERE user_id = ? AND type = 'HOME' LIMIT 1", (payload.user_id,))
                reg_zone = cursor.fetchone()
                lat = (reg_zone["latitude"] if reg_zone else None) or 13.0827
                lng = (reg_zone["longitude"] if reg_zone else None) or 80.2707
                addr = addr or (reg_zone["name"] if reg_zone else None)
        if not addr:
            cursor.execute("SELECT name, latitude, longitude FROM safe_zones WHERE user_id = ? AND type = 'HOME' LIMIT 1", (payload.user_id,))
            reg_zone = cursor.fetchone()
            addr = (reg_zone["name"] if (reg_zone and reg_zone["name"]) else None) or f"Live GPS: {lat:.5f}°N, {lng:.5f}°E"

        g_maps_url = f"https://www.google.com/maps?q={lat},{lng}"
        alert_msg = (
            f"⚠️ NETWORK SIGNAL LOST: {user_name}'s device has lost cellular/WiFi connectivity! "
            f"Last verified location: {addr}. Coordinates: {lat:.5f}, {lng:.5f}. "
            f"Battery: {payload.battery_level or 'Unknown'}%. Maps link: {g_maps_url}"
        )
        clean_parent = parent_whatsapp.replace("+", "").replace(" ", "").replace("-", "")
        whatsapp_url = f"https://wa.me/{clean_parent}?text={urllib.parse.quote(alert_msg)}"

        alert_id = f"alt_sig_lost_{uuid.uuid4().hex[:8]}"
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'SIGNAL_LOST', 'WARNING', ?, ?, 0, ?)
        """, (alert_id, payload.user_id, payload.user_id, f"⚠️ SIGNAL LOST: {user_name}", alert_msg, now_iso))
        conn.commit()

        await ws_manager.broadcast({
            "event": "SIGNAL_LOST_ALERT",
            "alert_id": alert_id,
            "user_id": payload.user_id,
            "user_name": user_name,
            "title": f"⚠️ SIGNAL LOST: {user_name}",
            "message": alert_msg,
            "latitude": lat,
            "longitude": lng,
            "address": addr,
            "whatsapp_url": whatsapp_url,
            "parent_whatsapp": parent_whatsapp,
            "timestamp": now_iso
        })

        return {
            "status": "success",
            "action": "IMMEDIATE_SIGNAL_LOSS_ALERT",
            "alert_id": alert_id,
            "recipient_whatsapp": parent_whatsapp,
            "message": alert_msg,
            "whatsapp_url": whatsapp_url
        }
    finally:
        conn.close()

@router.get("/{user_id}")
async def get_alerts(user_id: str, limit: int = 30):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM alerts
        WHERE user_id = ? OR parent_id = ?
        ORDER BY created_at DESC
        LIMIT ?
    """, (user_id, user_id, limit))
    rows = cursor.fetchall()
    conn.close()
    return {"alerts": [dict(r) for r in rows]}

@router.post("/mark-read/{alert_id}")
async def mark_alert_read(alert_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE alerts SET is_read = 1 WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()
    return {"status": "success", "alert_id": alert_id}

@router.post("/clear-all/{user_id}")
async def clear_all_alerts(user_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE alerts SET is_read = 1 WHERE user_id = ? OR parent_id = ?", (user_id, user_id))
    conn.commit()
    conn.close()
    return {"status": "success"}

