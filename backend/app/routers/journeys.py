"""
SafeGrid - Safe Journey & ETA Deviation Monitoring Router
Allows users or parents to start a timed journey with automated safe arrival detection and deviation alerts.
"""
import uuid
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, Optional
from pydantic import BaseModel

from ..database import get_db_connection
from ..geofence_engine import haversine_distance
from ..ws_manager import ws_manager
from ..notifier import resolve_parent_recipient
from ..security import require_authenticated_user, ensure_user_or_guardian_access

router = APIRouter(prefix="/api/journeys", tags=["journeys"])

class JourneyStartRequest(BaseModel):
    user_id: str
    destination_name: str
    destination_lat: float
    destination_lng: float
    estimated_duration_minutes: int = 30
    route_label: Optional[str] = "Home to College"

class JourneyCheckRequest(BaseModel):
    user_id: str
    current_lat: float
    current_lng: float

@router.post("/start")
async def start_journey(
    payload: JourneyStartRequest,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Initiate a monitored safe journey with expected ETA."""
    ensure_user_or_guardian_access(current_user, payload.user_id)
    now = datetime.now(timezone.utc)
    eta = now + timedelta(minutes=payload.estimated_duration_minutes)
    journey_id = str(uuid.uuid4())

    conn = get_db_connection()
    cursor = conn.cursor()

    # Ensure table exists
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS journeys (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            destination_name TEXT NOT NULL,
            destination_lat REAL NOT NULL,
            destination_lng REAL NOT NULL,
            route_label TEXT,
            started_at TEXT NOT NULL,
            expected_eta TEXT NOT NULL,
            completed_at TEXT,
            status TEXT NOT NULL DEFAULT 'IN_PROGRESS' -- IN_PROGRESS, COMPLETED, OVERDUE, CANCELLED
        );
    """)

    # Cancel previous in-progress journeys
    cursor.execute("UPDATE journeys SET status = 'CANCELLED' WHERE user_id = ? AND status = 'IN_PROGRESS'", (payload.user_id,))

    cursor.execute("""
        INSERT INTO journeys (id, user_id, destination_name, destination_lat, destination_lng, route_label, started_at, expected_eta, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'IN_PROGRESS')
    """, (
        journey_id, payload.user_id, payload.destination_name, payload.destination_lat,
        payload.destination_lng, payload.route_label, now.isoformat(), eta.isoformat()
    ))

    # Alert parent
    recipient = resolve_parent_recipient(cursor, payload.user_id)
    alert_id = str(uuid.uuid4())
    cursor.execute("""
        INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
        VALUES (?, ?, ?, 'JOURNEY_STARTED', 'INFO', '🚗 Safe Journey Started', ?, 0, ?)
    """, (
        alert_id, payload.user_id, recipient["parent_id"],
        f"{recipient['child_name']} started journey '{payload.route_label}' towards {payload.destination_name}. Expected ETA: {eta.strftime('%I:%M %p')}.",
        now.isoformat()
    ))

    conn.commit()
    conn.close()

    await ws_manager.broadcast({
        "event": "JOURNEY_STATUS_CHANGED",
        "journey_id": journey_id,
        "status": "IN_PROGRESS",
        "destination": payload.destination_name,
        "eta": eta.isoformat()
    })

    return {
        "status": "success",
        "journey_id": journey_id,
        "destination": payload.destination_name,
        "expected_eta": eta.isoformat(),
        "message": f"Safe journey started. ETA: {payload.estimated_duration_minutes} mins."
    }

@router.get("/active/{user_id}")
async def get_active_journey(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS journeys (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            destination_name TEXT NOT NULL,
            destination_lat REAL NOT NULL,
            destination_lng REAL NOT NULL,
            route_label TEXT,
            started_at TEXT NOT NULL,
            expected_eta TEXT NOT NULL,
            completed_at TEXT,
            status TEXT NOT NULL DEFAULT 'IN_PROGRESS'
        );
    """)
    cursor.execute("SELECT * FROM journeys WHERE user_id = ? AND status = 'IN_PROGRESS' ORDER BY started_at DESC LIMIT 1", (user_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return {"has_active_journey": False, "journey": None}

    d = dict(row)
    now = datetime.now(timezone.utc)
    eta_dt = datetime.fromisoformat(d["expected_eta"].replace("Z", "+00:00"))
    if eta_dt.tzinfo is None:
        eta_dt = eta_dt.replace(tzinfo=timezone.utc)
    
    is_overdue = now > eta_dt
    return {
        "has_active_journey": True,
        "journey": d,
        "is_overdue": is_overdue,
        "minutes_remaining": max(0, int((eta_dt - now).total_seconds() // 60))
    }

@router.post("/complete/{journey_id}")
async def complete_journey(
    journey_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    now = datetime.now(timezone.utc)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, destination_name FROM journeys WHERE id = ?", (journey_id,))
    row = cursor.fetchone()
    if row:
        ensure_user_or_guardian_access(current_user, row["user_id"])
    cursor.execute("UPDATE journeys SET status = 'COMPLETED', completed_at = ? WHERE id = ?", (now.isoformat(), journey_id))
    
    # Notify parent
    if row:
        recipient = resolve_parent_recipient(cursor, row["user_id"])
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, ?, 'JOURNEY_COMPLETED', 'INFO', '🟢 Safe Arrival Confirmed', ?, 0, ?)
        """, (str(uuid.uuid4()), row["user_id"], recipient["parent_id"], f"{recipient['child_name']} arrived safely at {row['destination_name']}.", now.isoformat()))

    conn.commit()
    conn.close()

    await ws_manager.broadcast({
        "event": "JOURNEY_STATUS_CHANGED",
        "journey_id": journey_id,
        "status": "COMPLETED"
    })

    return {"status": "success", "message": "Journey completed safely."}

@router.get("/history/{user_id}")
async def get_journey_history(
    user_id: str,
    limit: int = 10,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS journeys (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            destination_name TEXT NOT NULL,
            destination_lat REAL NOT NULL,
            destination_lng REAL NOT NULL,
            route_label TEXT,
            started_at TEXT NOT NULL,
            expected_eta TEXT NOT NULL,
            completed_at TEXT,
            status TEXT NOT NULL DEFAULT 'IN_PROGRESS'
        );
    """)
    cursor.execute("""
        SELECT * FROM journeys WHERE user_id = ?
        ORDER BY started_at DESC LIMIT ?
    """, (user_id, limit))
    rows = cursor.fetchall()
    conn.close()
    return {"journeys": [dict(r) for r in rows]}
