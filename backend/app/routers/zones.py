"""
SafeGrid - Safe Zones & Danger Zones API Router
"""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List

from ..models import SafeZoneCreate, DangerZoneCreate, CustomParentZoneCreate
from ..database import get_db_connection
from ..ws_manager import ws_manager
from ..security import require_authenticated_user, ensure_user_or_guardian_access

router = APIRouter(prefix="/api/zones", tags=["zones"])

@router.get("/safe/{user_id}")
@router.get("/{user_id}")
async def get_safe_zones(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM safe_zones WHERE user_id = ?", (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"safe_zones": [dict(r) for r in rows]}

@router.post("/safe")
async def create_safe_zone(
    payload: SafeZoneCreate,
    user_id: str = "user_siddhu",
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, user_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    zone_id = str(uuid.uuid4())
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO safe_zones (id, user_id, name, type, latitude, longitude, radius_meters, enabled, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (zone_id, user_id, payload.name, payload.type.value, payload.latitude, payload.longitude, payload.radius_meters, 1 if payload.enabled else 0, now_iso))
    conn.commit()
    conn.close()

    await ws_manager.broadcast({"event": "ZONES_UPDATED"})
    return {"status": "success", "zone_id": zone_id, "name": payload.name}

@router.get("/danger")
async def get_danger_zones():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM danger_zones WHERE enabled = 1")
    rows = cursor.fetchall()
    conn.close()
    return {"danger_zones": [dict(r) for r in rows]}

@router.post("/parent-boundary")
async def create_parent_boundary(
    payload: CustomParentZoneCreate,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """
    Allow parents to mark an 'ALLOWED' Place (Safe Zone) or 'DISALLOWED' Place (Forbidden Hazard)
    directly on Google Maps for their child.
    """
    ensure_user_or_guardian_access(current_user, payload.user_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    zone_id = f"pzone_{uuid.uuid4().hex[:8]}"
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        is_allowed = payload.zone_type.upper() == "ALLOWED"

        if is_allowed:
            cursor.execute("""
                INSERT INTO safe_zones (id, user_id, name, type, latitude, longitude, radius_meters, enabled, is_parent_custom, zone_type, created_at)
                VALUES (?, ?, ?, 'CUSTOM', ?, ?, ?, 1, 1, 'ALLOWED', ?)
            """, (zone_id, payload.user_id, f"🟢 {payload.name} (Allowed)", payload.latitude, payload.longitude, payload.radius_meters, now_iso))
        else:
            cursor.execute("""
                INSERT INTO danger_zones (id, name, risk_level, reason, source, latitude, longitude, radius_meters, enabled, is_parent_custom, zone_type, created_by, created_at)
                VALUES (?, ?, 'CRITICAL', 'Parent Disallowed Zone - Restricted Area', 'Parent Boundary Control', ?, ?, ?, 1, 1, 'DISALLOWED', 'parent', ?)
            """, (zone_id, f"🔴 {payload.name} (Disallowed)", payload.latitude, payload.longitude, payload.radius_meters, now_iso))

        conn.commit()

        # Dual-write sync to Supabase Cloud
        try:
            from backend.app.supabase_client import sync_zone_to_supabase
            await sync_zone_to_supabase({
                "id": zone_id,
                "user_id": payload.user_id,
                "name": payload.name,
                "zone_type": "ALLOWED" if is_allowed else "DISALLOWED",
                "latitude": payload.latitude,
                "longitude": payload.longitude,
                "radius_meters": payload.radius_meters,
                "created_by_role": "PARENT",
                "enabled": True
            })
        except Exception as e:
            print(f"[Zones] Supabase non-fatal sync: {e}")

        await ws_manager.broadcast({
            "event": "ZONES_UPDATED",
            "zone_id": zone_id,
            "zone_type": "ALLOWED" if is_allowed else "DISALLOWED",
            "name": payload.name,
            "latitude": payload.latitude,
            "longitude": payload.longitude,
            "radius_meters": payload.radius_meters
        })

        return {
            "status": "success",
            "zone_id": zone_id,
            "name": payload.name,
            "zone_type": "ALLOWED" if is_allowed else "DISALLOWED",
            "message": f"Boundary '{payload.name}' registered as {'Allowed Safe Place' if is_allowed else 'Disallowed Forbidden Area'}."
        }
    finally:
        conn.close()
