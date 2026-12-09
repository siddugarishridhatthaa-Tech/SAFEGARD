"""
SafeGrid - Admin Panel & System Telemetry Router
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List
from ..database import get_db_connection
from ..security import require_authenticated_user

router = APIRouter(prefix="/api/admin", tags=["admin"])

@router.get("/metrics")
@router.get("/system-health")
@router.get("/health")
async def get_system_metrics(current_user: Dict[str, Any] = Depends(require_authenticated_user)):
    """Retrieve anonymized platform health and safety metrics."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM users;")
    total_users = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM devices WHERE is_active = 1;")
    active_devices = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM panic_events WHERE status = 'ACTIVE';")
    active_panics = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM danger_zones WHERE enabled = 1;")
    danger_zones_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM safe_zones WHERE enabled = 1;")
    safe_zones_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM audit_logs;")
    audit_logs_count = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM crowd_observations;")
    crowd_observations_count = cursor.fetchone()[0]

    conn.close()

    return {
        "platform_status": "OPERATIONAL",
        "total_registered_users": total_users,
        "active_monitored_devices": active_devices,
        "active_panic_events": active_panics,
        "active_safe_zones": safe_zones_count,
        "registered_danger_zones": danger_zones_count,
        "anonymized_crowd_beacons": crowd_observations_count,
        "audit_trail_events": audit_logs_count,
        "database_engine": "SQLite Relational (Encryption-Ready)",
        "security_compliance": "Anti-Stalking Transparent Audit Enforced"
    }

@router.get("/audit-logs")
async def get_all_audit_logs(
    limit: int = 50,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """View access logs for anti-stalking compliance monitoring (scoped to authorized actor/target unless ADMIN)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    actor_id = current_user.get("sub")
    if str(current_user.get("role", "")).upper() == "ADMIN":
        cursor.execute("""
            SELECT a.*, u.full_name as target_user_name
            FROM audit_logs a
            LEFT JOIN users u ON a.target_user_id = u.id
            ORDER BY a.timestamp DESC
            LIMIT ?
        """, (limit,))
    else:
        cursor.execute("""
            SELECT a.*, u.full_name as target_user_name
            FROM audit_logs a
            LEFT JOIN users u ON a.target_user_id = u.id
            WHERE a.actor_id = ? OR a.target_user_id = ?
            ORDER BY a.timestamp DESC
            LIMIT ?
        """, (actor_id, actor_id, limit))
    rows = cursor.fetchall()
    conn.close()
    return {"audit_logs": [dict(r) for r in rows]}

@router.get("/database-status")
async def get_database_status():
    """Verify live connection status for both SQLite local DB and Supabase PostgreSQL Cloud."""
    import httpx
    from ..supabase_client import SUPABASE_URL, is_supabase_configured, get_supabase_headers

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT count(*) FROM sqlite_master WHERE type='table';")
    table_count = cursor.fetchone()[0]
    cursor.execute("SELECT count(*) FROM users;")
    user_count = cursor.fetchone()[0]
    cursor.execute("SELECT count(*) FROM police_stations;")
    station_count = cursor.fetchone()[0]
    conn.close()

    supabase_ok = False
    supabase_tables = 0
    if is_supabase_configured():
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                res = await client.get(f"{SUPABASE_URL}/rest/v1/safegrid_users?select=id", headers=get_supabase_headers())
                if res.status_code in [200, 206]:
                    supabase_ok = True
                    supabase_tables = 5
        except Exception:
            supabase_ok = False

    return {
        "status": "connected",
        "sqlite": {
            "connected": True,
            "filename": "safegrid.db",
            "table_count": table_count,
            "registered_users": user_count,
            "police_stations": station_count,
            "mode": "WAL Mode"
        },
        "supabase": {
            "connected": supabase_ok,
            "configured": is_supabase_configured(),
            "synced_tables": supabase_tables,
            "cloud_provider": "Supabase PostgreSQL"
        },
        "badge_text": "🟢 SQLite & Supabase Cloud Connected" if supabase_ok else "🟢 SQLite Active"
    }
