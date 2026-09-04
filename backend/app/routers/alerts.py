"""
SafeGrid - Alerts & Smart Notifications API Router
"""
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, List

from ..database import get_db_connection

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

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
