"""
SafeGrid - Safe Zones & Danger Zones API Router
"""
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List

from ..models import SafeZoneCreate, DangerZoneCreate
from ..database import get_db_connection
from ..ws_manager import ws_manager

router = APIRouter(prefix="/api/zones", tags=["zones"])

@router.get("/safe/{user_id}")
async def get_safe_zones(user_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM safe_zones WHERE user_id = ?", (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return {"safe_zones": [dict(r) for r in rows]}

@router.post("/safe")
async def create_safe_zone(payload: SafeZoneCreate, user_id: str = "user_siddhu"):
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

@router.post("/danger")
async def create_danger_zone(payload: DangerZoneCreate, admin_id: str = "admin_sarah"):
    now_iso = datetime.now(timezone.utc).isoformat()
    zone_id = str(uuid.uuid4())
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO danger_zones (id, name, risk_level, reason, source, latitude, longitude, radius_meters, enabled, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (zone_id, payload.name, payload.risk_level.value, payload.reason, payload.source, payload.latitude, payload.longitude, payload.radius_meters, 1 if payload.enabled else 0, admin_id, now_iso))
    conn.commit()
    conn.close()

    await ws_manager.broadcast({"event": "ZONES_UPDATED"})
    return {"status": "success", "zone_id": zone_id, "name": payload.name}
