"""
SafeGrid - Anti-Stalking & Privacy Audit Engine
Ensures transparent oversight, logged access, and explicit guardian authorization.
"""
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from .database import get_db_connection

def log_audit_event(
    actor_id: str,
    actor_name: str,
    target_user_id: str,
    action: str,
    details: Optional[str] = None,
    ip_address: Optional[str] = "127.0.0.1"
) -> str:
    """
    Record an immutable audit log entry for any safety data access.
    """
    log_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).isoformat()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO audit_logs (id, actor_id, actor_name, target_user_id, action, details, ip_address, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (log_id, actor_id, actor_name, target_user_id, action, details, ip_address, now_iso))
    conn.commit()
    conn.close()
    return log_id

def verify_guardian_access(parent_id: str, child_id: str) -> bool:
    """
    Check if parent has approved, non-revoked consent to view the child's status.
    """
    if parent_id == child_id:
        return True # Self-access is always allowed
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT status FROM parent_child_relationships
        WHERE parent_id = ? AND child_id = ? AND status = 'APPROVED'
    """, (parent_id, child_id))
    row = cursor.fetchone()
    conn.close()
    return row is not None

def get_user_audit_trail(user_id: str, limit: int = 50) -> List[Dict[str, Any]]:
    """
    Retrieve access history so the monitored user has complete visibility into who viewed their location.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM audit_logs
        WHERE target_user_id = ?
        ORDER BY timestamp DESC
        LIMIT ?
    """, (user_id, limit))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]
