"""
SafeGrid - Admin Panel & System Telemetry Router
"""
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List
from ..database import get_db_connection

router = APIRouter(prefix="/api/admin", tags=["admin"])

@router.get("/metrics")
async def get_system_metrics():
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
async def get_all_audit_logs(limit: int = 50):
    """View access logs for anti-stalking compliance monitoring."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT a.*, u.full_name as target_user_name
        FROM audit_logs a
        LEFT JOIN users u ON a.target_user_id = u.id
        ORDER BY a.timestamp DESC
        LIMIT ?
    """, (limit,))
    rows = cursor.fetchall()
    conn.close()
    return {"audit_logs": [dict(r) for r in rows]}
