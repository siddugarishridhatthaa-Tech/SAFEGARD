"""
SafeGrid - Supabase Cloud Synchronization Client
Handles real-time dual-write of Users, Locations, Panic SOS, Geofences, and Alerts
to Supabase PostgreSQL (Project ntphloyoacuvqdjixblh).
"""
import os
import httpx
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "").strip()


def is_supabase_configured() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def get_supabase_headers() -> Dict[str, str]:
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates"
    }

async def sync_user_to_supabase(user_data: Dict[str, Any]) -> bool:
    """Sync registered user profile to Supabase safegrid_users."""
    if not is_supabase_configured():
        return False
    try:
        url = f"{SUPABASE_URL}/rest/v1/safegrid_users"
        payload = {
            "id": user_data.get("id"),
            "full_name": user_data.get("full_name"),
            "role": user_data.get("role", "USER"),
            "phone_number": user_data.get("phone_number"),
            "email": user_data.get("email"),
            "primary_contact_name": user_data.get("primary_contact_name"),
            "primary_contact_phone": user_data.get("primary_contact_phone", "+91 7010569306"),
            "parent_whatsapp": user_data.get("parent_whatsapp", "+91 7010569306"),
            "wifi_enabled": user_data.get("wifi_enabled", True)
        }
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.post(url, headers=get_supabase_headers(), json=payload)
            return res.status_code in [200, 201, 204]
    except Exception as e:
        logger.warning(f"[Supabase] User sync non-fatal error: {e}")
        return False

async def sync_location_to_supabase(loc_data: Dict[str, Any]) -> bool:
    """Sync live device location to Supabase safegrid_locations."""
    if not is_supabase_configured():
        return False
    try:
        url = f"{SUPABASE_URL}/rest/v1/safegrid_locations"
        payload = {
            "id": loc_data.get("id"),
            "user_id": loc_data.get("user_id"),
            "latitude": loc_data.get("latitude"),
            "longitude": loc_data.get("longitude"),
            "accuracy": loc_data.get("accuracy", 10.0),
            "location_label": loc_data.get("location_label"),
            "address": loc_data.get("address"),
            "is_live": loc_data.get("is_live", True)
        }
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.post(url, headers=get_supabase_headers(), json=payload)
            return res.status_code in [200, 201, 204]
    except Exception as e:
        logger.warning(f"[Supabase] Location sync non-fatal error: {e}")
        return False

async def sync_panic_to_supabase(panic_data: Dict[str, Any]) -> bool:
    """Sync panic activation to Supabase safegrid_panic_events."""
    if not is_supabase_configured():
        return False
    try:
        url = f"{SUPABASE_URL}/rest/v1/safegrid_panic_events"
        payload = {
            "id": panic_data.get("id"),
            "user_id": panic_data.get("user_id"),
            "son_phone": panic_data.get("son_phone"),
            "father_whatsapp": panic_data.get("father_whatsapp", "+91 7010569306"),
            "latitude": panic_data.get("latitude"),
            "longitude": panic_data.get("longitude"),
            "battery_at_panic": panic_data.get("battery_at_panic"),
            "status": panic_data.get("status", "ACTIVE"),
            "google_maps_url": panic_data.get("google_maps_url"),
            "whatsapp_dispatch_url": panic_data.get("whatsapp_dispatch_url")
        }
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.post(url, headers=get_supabase_headers(), json=payload)
            return res.status_code in [200, 201, 204]
    except Exception as e:
        logger.warning(f"[Supabase] Panic sync non-fatal error: {e}")
        return False

async def sync_zone_to_supabase(zone_data: Dict[str, Any]) -> bool:
    """Sync parent allowed/disallowed place to Supabase safegrid_zones."""
    if not is_supabase_configured():
        return False
    try:
        url = f"{SUPABASE_URL}/rest/v1/safegrid_zones"
        payload = {
            "id": zone_data.get("id"),
            "user_id": zone_data.get("user_id"),
            "name": zone_data.get("name"),
            "zone_type": zone_data.get("zone_type", "ALLOWED"),
            "latitude": zone_data.get("latitude"),
            "longitude": zone_data.get("longitude"),
            "radius_meters": zone_data.get("radius_meters", 200.0),
            "created_by_role": zone_data.get("created_by_role", "PARENT"),
            "enabled": zone_data.get("enabled", True)
        }
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.post(url, headers=get_supabase_headers(), json=payload)
            return res.status_code in [200, 201, 204]
    except Exception as e:
        logger.warning(f"[Supabase] Zone sync non-fatal error: {e}")
        return False

async def sync_alert_to_supabase(alert_data: Dict[str, Any]) -> bool:
    """Sync boundary breach or panic alert to Supabase safegrid_alerts."""
    if not is_supabase_configured():
        return False
    try:
        url = f"{SUPABASE_URL}/rest/v1/safegrid_alerts"
        payload = {
            "id": alert_data.get("id"),
            "user_id": alert_data.get("user_id"),
            "alert_type": alert_data.get("alert_type"),
            "severity": alert_data.get("severity", "CRITICAL"),
            "title": alert_data.get("title"),
            "message": alert_data.get("message"),
            "recipient_phone": alert_data.get("recipient_phone", "+91 7010569306"),
            "whatsapp_sent": alert_data.get("whatsapp_sent", True)
        }
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.post(url, headers=get_supabase_headers(), json=payload)
            return res.status_code in [200, 201, 204]
    except Exception as e:
        logger.warning(f"[Supabase] Alert sync non-fatal error: {e}")
        return False
