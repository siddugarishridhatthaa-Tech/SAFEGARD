"""
SafeGrid - Demo Control Center & 9-Scenario Switchboard
Provides instant, realistic scenario switching to demonstrate every state and edge case.
"""
from fastapi import APIRouter, HTTPException
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta
import uuid

from ..database import get_db_connection
from ..ws_manager import ws_manager
from ..safety_engine import (
    classify_connection_status,
    calculate_location_confidence,
    compute_safety_score,
    synthesize_emergency_summary
)
from ..geofence_engine import evaluate_zones

router = APIRouter(prefix="/api/demo", tags=["demo"])

SCENARIO_CONFIGS = {
    1: {
        "title": "Scenario 1: Safe at Home",
        "description": "User is securely inside configured 'Home' Safe Zone with strong battery and WiFi.",
        "lat": 13.0850, "lng": 80.2100, "accuracy": 8.0,
        "battery": 85, "charging": False, "network": "WIFI",
        "gps_status": "ACTIVE", "ble_status": "ENABLED", "motion": "STATIONARY",
        "panic": False, "offline": False, "crowd": False,
        "label": "Home (Anna Nagar East)"
    },
    2: {
        "title": "Scenario 2: Leaves Home (Transit)",
        "description": "User has departed Home and is moving along 2nd Avenue towards Roundtana.",
        "lat": 13.0835, "lng": 80.2138, "accuracy": 12.0,
        "battery": 72, "charging": False, "network": "4G",
        "gps_status": "ACTIVE", "ble_status": "ENABLED", "motion": "VEHICLE",
        "panic": False, "offline": False, "crowd": False,
        "label": "2nd Avenue Transit"
    },
    3: {
        "title": "Scenario 3: Enters Danger Zone",
        "description": "User entered configured 'Industrial Transit Hub' elevated risk area. Parent alert triggered.",
        "lat": 13.0720, "lng": 80.2010, "accuracy": 15.0,
        "battery": 55, "charging": False, "network": "4G",
        "gps_status": "ACTIVE", "ble_status": "ENABLED", "motion": "WALKING",
        "panic": False, "offline": False, "crowd": False,
        "label": "Industrial Transit Hub (Elevated Risk)"
    },
    4: {
        "title": "Scenario 4: Battery Reaches 5%",
        "description": "Device battery drops to critical 5% threshold. Warning alert sent to guardians.",
        "lat": 13.0825, "lng": 80.2145, "accuracy": 16.0,
        "battery": 5, "charging": False, "network": "4G",
        "gps_status": "DEGRADED", "ble_status": "ENABLED", "motion": "WALKING",
        "panic": False, "offline": False, "crowd": False,
        "label": "Anna Nagar Main Road (Low Battery)"
    },
    5: {
        "title": "Scenario 5: Phone Unreachable / Battery Shutdown",
        "description": "Phone stops transmitting entirely. System displays 'Possible Battery Shutdown' with Last Known Data.",
        "lat": 13.0820, "lng": 80.2150, "accuracy": 18.0,
        "battery": 3, "charging": False, "network": "OFFLINE",
        "gps_status": "UNAVAILABLE", "ble_status": "DISABLED", "motion": "STATIONARY",
        "panic": False, "offline": True, "crowd": False,
        "label": "Last Known Location (Anna Nagar)"
    },
    6: {
        "title": "Scenario 6: Panic Mode Activated",
        "description": "User holds Panic button for 3 seconds. Stage 1 emergency escalates with pulse HUD.",
        "lat": 13.0820, "lng": 80.2150, "accuracy": 10.0,
        "battery": 28, "charging": False, "network": "4G",
        "gps_status": "ACTIVE", "ble_status": "ENABLED", "motion": "STATIONARY",
        "panic": True, "offline": False, "crowd": False,
        "label": "🔴 PANIC ACTIVE — Anna Nagar"
    },
    7: {
        "title": "Scenario 7: Crowd Confirmation Appears",
        "description": "Anonymized SafeGrid community network reports 3 nearby beacons near last known position.",
        "lat": 13.0820, "lng": 80.2150, "accuracy": 20.0,
        "battery": 3, "charging": False, "network": "OFFLINE",
        "gps_status": "UNAVAILABLE", "ble_status": "DISABLED", "motion": "STATIONARY",
        "panic": False, "offline": True, "crowd": True,
        "label": "Crowd Confirmed Vicinity"
    },
    8: {
        "title": "Scenario 8: Phone Reconnects & Syncs",
        "description": "Phone is plugged into charger, network returns to 5G, and offline event queue flushes.",
        "lat": 13.0850, "lng": 80.2100, "accuracy": 8.0,
        "battery": 45, "charging": True, "network": "5G",
        "gps_status": "ACTIVE", "ble_status": "ENABLED", "motion": "STATIONARY",
        "panic": False, "offline": False, "crowd": False,
        "label": "Home (Reconnected & Charging)"
    },
    9: {
        "title": "Scenario 9: User Sends 'I\\'m Safe' Check-in",
        "description": "User checks in with custom reassurance note. Parent dashboard updates with green badge.",
        "lat": 13.0100, "lng": 80.2350, "accuracy": 10.0,
        "battery": 68, "charging": False, "network": "WIFI",
        "gps_status": "ACTIVE", "ble_status": "ENABLED", "motion": "STATIONARY",
        "panic": False, "offline": False, "crowd": False,
        "label": "College Campus Library"
    }
}

@router.get("/scenarios")
async def list_scenarios():
    return {"scenarios": SCENARIO_CONFIGS}

@router.post("/trigger/{scenario_id}")
async def trigger_scenario(scenario_id: int):
    """Trigger one of the 9 pre-built real-world demo scenarios."""
    if scenario_id not in SCENARIO_CONFIGS:
        raise HTTPException(status_code=400, detail="Invalid scenario ID (Must be 1 to 9)")

    cfg = SCENARIO_CONFIGS[scenario_id]
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    user_id = "user_siddhu"
    device_id = "device_pixel7"

    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Update Safe / Danger Zones query
    cursor.execute("SELECT * FROM safe_zones WHERE user_id = ?", (user_id,))
    safe_zones = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT * FROM danger_zones WHERE enabled = 1")
    danger_zones = [dict(r) for r in cursor.fetchall()]

    zone_eval = evaluate_zones(cfg["lat"], cfg["lng"], safe_zones, danger_zones)

    # 2. Location & Heartbeat ingestion
    loc_id = str(uuid.uuid4())
    cursor.execute("UPDATE locations SET is_live = 0 WHERE user_id = ?", (user_id,))
    
    is_live = not cfg["offline"]
    source = "GPS" if (not cfg["offline"] and cfg["gps_status"] == "ACTIVE") else ("CROWD_CONFIRMED" if cfg["crowd"] else "ESTIMATED")

    cursor.execute("""
        INSERT INTO locations (id, user_id, device_id, latitude, longitude, accuracy, source, confidence, is_live, location_label, recorded_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        loc_id, user_id, device_id, cfg["lat"], cfg["lng"], cfg["accuracy"],
        source, "HIGH" if not cfg["offline"] else "MEDIUM", 1 if is_live else 0,
        cfg["label"], now_iso, now_iso
    ))

    # Heartbeat
    hb_id = str(uuid.uuid4())
    cursor.execute("""
        INSERT INTO device_heartbeats (
            id, device_id, user_id, battery_percentage, is_charging, network_type,
            gps_status, bluetooth_status, app_status, motion_activity,
            latitude, longitude, gps_accuracy, recorded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        hb_id, device_id, user_id, cfg["battery"], 1 if cfg["charging"] else 0,
        cfg["network"], cfg["gps_status"], cfg["ble_status"], "FOREGROUND",
        cfg["motion"], cfg["lat"], cfg["lng"], cfg["accuracy"], now_iso
    ))

    # Device record
    cursor.execute("""
        UPDATE devices SET last_heartbeat_at = ?, is_active = ? WHERE id = ?
    """, (now_iso, 0 if cfg["offline"] else 1, device_id))

    # Handle Panic
    if cfg["panic"]:
        panic_id = str(uuid.uuid4())
        cursor.execute("UPDATE panic_events SET status = 'CANCELLED' WHERE user_id = ? AND status = 'ACTIVE'", (user_id,))
        cursor.execute("""
            INSERT INTO panic_events (id, user_id, device_id, stage, status, latitude, longitude, battery_percentage, activated_at, cancel_reason)
            VALUES (?, ?, ?, '1_INITIATED', 'ACTIVE', ?, ?, ?, ?, 'Manual Demo Trigger')
        """, (panic_id, user_id, device_id, cfg["lat"], cfg["lng"], cfg["battery"], now_iso))
        
        # Alert
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, 'parent_rajesh', 'PANIC_ACTIVATED', 'CRITICAL', '🔴 PANIC MODE ACTIVE', 'Siddhu triggered Panic Mode', 0, ?)
        """, (str(uuid.uuid4()), user_id, now_iso))
    else:
        cursor.execute("UPDATE panic_events SET status = 'CANCELLED', cancelled_at = ? WHERE user_id = ? AND status = 'ACTIVE'", (now_iso, user_id))

    # Handle Check-in scenario 9
    if scenario_id == 9:
        chk_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO checkins (id, user_id, status, message, latitude, longitude, battery_percentage, recorded_at)
            VALUES (?, ?, 'SAFE', 'Studying at library with classmates. All good!', ?, ?, ?, ?)
        """, (chk_id, user_id, cfg["lat"], cfg["lng"], cfg["battery"], now_iso))
        cursor.execute("""
            INSERT INTO alerts (id, user_id, parent_id, alert_type, severity, title, message, is_read, created_at)
            VALUES (?, ?, 'parent_rajesh', 'CHECKIN_RECEIVED', 'INFO', '🟢 Siddhu Checked In', 'Studying at library with classmates. All good!', 0, ?)
        """, (str(uuid.uuid4()), user_id, now_iso))

    # Handle Crowd observation scenario 7
    if cfg["crowd"]:
        crowd_id = str(uuid.uuid4())
        cursor.execute("""
            INSERT INTO crowd_observations (id, area_latitude, area_longitude, anonymized_beacon_hash, estimated_devices_count, confidence, message, observed_at)
            VALUES (?, ?, ?, 'anon_mesh_88f9', 3, 'MEDIUM', 'Nearby SafeGrid mesh observation detected active bluetooth signal', ?)
        """, (crowd_id, cfg["lat"], cfg["lng"], now_iso))

    conn.commit()
    conn.close()

    # Classify connection status
    conn_status, conn_label, conn_desc = classify_connection_status(
        last_heartbeat_iso=now_iso if not cfg["offline"] else (now - timedelta(minutes=16)).isoformat(),
        last_battery_pct=cfg["battery"],
        motion_activity=cfg["motion"],
        simulated_network=cfg["network"],
        current_time=now
    )

    confidence = calculate_location_confidence(
        source=source,
        accuracy_m=cfg["accuracy"],
        recorded_iso=now_iso,
        current_time=now
    )

    safety_score, breakdown = compute_safety_score(
        connection_status=conn_status,
        battery_pct=cfg["battery"],
        confidence=confidence,
        zone_status=zone_eval["status_label"],
        panic_active=cfg["panic"]
    )

    summary = synthesize_emergency_summary(
        user_name="Siddhu",
        user_id=user_id,
        location_name=cfg["label"],
        latitude=cfg["lat"],
        longitude=cfg["lng"],
        accuracy_m=cfg["accuracy"],
        recorded_iso=now_iso,
        battery_pct=cfg["battery"],
        network_type=cfg["network"],
        bluetooth_state=cfg["ble_status"],
        zone_name=zone_eval["summary"],
        zone_category=zone_eval["status_label"],
        panic_active=cfg["panic"],
        connection_status=conn_status,
        confidence=confidence,
        crowd_signals_count=3 if cfg["crowd"] else 0
    )

    # Broadcast WebSocket update
    broadcast_data = {
        "event": "DEMO_SCENARIO_TRIGGERED",
        "scenario_id": scenario_id,
        "scenario_title": cfg["title"],
        "scenario_description": cfg["description"],
        "user_id": user_id,
        "timestamp": now_iso,
        "location": {
            "latitude": cfg["lat"],
            "longitude": cfg["lng"],
            "accuracy": cfg["accuracy"],
            "label": cfg["label"],
            "confidence": confidence.value,
            "is_live": is_live,
            "source": source
        },
        "telemetry": {
            "battery_percentage": cfg["battery"],
            "is_charging": cfg["charging"],
            "network_type": cfg["network"],
            "gps_status": cfg["gps_status"],
            "bluetooth_status": cfg["ble_status"],
            "motion": cfg["motion"]
        },
        "panic_active": cfg["panic"],
        "connection_status": conn_status.value,
        "connection_label": conn_label,
        "safety_score": safety_score,
        "score_breakdown": breakdown,
        "emergency_summary": summary,
        "crowd_signal": cfg["crowd"]
    }
    await ws_manager.broadcast(broadcast_data)

    return {
        "status": "success",
        "scenario": cfg,
        "connection_status": conn_status.value,
        "safety_score": safety_score,
        "emergency_summary": summary
    }
