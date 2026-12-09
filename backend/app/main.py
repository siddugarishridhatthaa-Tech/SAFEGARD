"""
GuardNexa-safety - Main FastAPI Application
Smart Personal Safety & Emergency Tracking Platform
"""
import os
from contextlib import asynccontextmanager


def _load_local_env():
    """Load key=value pairs from project root .env without overriding existing env vars."""
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env_path = os.path.join(root_dir, ".env")
    if not os.path.exists(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                raw = line.strip()
                if not raw or raw.startswith("#") or "=" not in raw:
                    continue
                k, v = raw.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


_load_local_env()

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Response, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from datetime import datetime, timezone
from typing import Dict, Any

from .database import init_db, get_db_connection
from .seed_data import seed_database
from .ws_manager import ws_manager
from .security import require_authenticated_user, ensure_user_or_guardian_access
from .routers import auth, devices, locations, panic, zones, checkin, alerts, demo, admin, journeys, police, ai
from .safety_engine import (
    classify_connection_status,
    calculate_location_confidence,
    compute_safety_score,
    synthesize_emergency_summary
)

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend", "static")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize SQLite DB and seed data
    init_db()
    seed_database()
    yield
    # Shutdown logic if any

app = FastAPI(
    title="GuardNexa-safety Emergency Tracking Platform",
    description="When your phone goes silent, your safety story continues.",
    version="1.1.0",
    lifespan=lifespan
)

_raw_origins = os.getenv("CORS_ALLOW_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000")
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_origin_regex=r"^https://([a-zA-Z0-9-]+\.)?(trycloudflare\.com|vercel\.app|onrender\.com)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/config/public")
async def get_public_config():
    """Expose safe client map configuration from environment without hardcoding keys in frontend source."""
    return {
        "google_maps_api_key": os.getenv("GOOGLE_MAPS_API_KEY", "").strip(),
        "maps_tile_provider": os.getenv("MAPS_TILE_PROVIDER", "osm").strip() or "osm",
    }

# Register API Routers
app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(locations.router)
app.include_router(panic.router)
app.include_router(zones.router)
app.include_router(checkin.router)
app.include_router(alerts.router)
app.include_router(demo.router)
app.include_router(admin.router)
app.include_router(journeys.router)
app.include_router(police.router)
app.include_router(ai.router)

# WebSocket Endpoint
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)

# Top-level Emergency Summary Endpoint
@app.get("/api/safety/summary/{user_id}")
async def get_emergency_summary(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """
    Generate comprehensive 4-Question Emergency Summary for parent/guardian.
    """
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    cursor.execute("SELECT * FROM locations WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1", (user_id,))
    last_loc = cursor.fetchone()

    cursor.execute("SELECT * FROM device_heartbeats WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1", (user_id,))
    last_hb = cursor.fetchone()

    cursor.execute("SELECT * FROM panic_events WHERE user_id = ? AND status = 'ACTIVE' ORDER BY activated_at DESC LIMIT 1", (user_id,))
    active_panic = cursor.fetchone()

    cursor.execute("SELECT COUNT(*) FROM crowd_observations;")
    crowd_count = cursor.fetchone()[0]

    conn.close()

    loc_dict = dict(last_loc) if last_loc else {
        "latitude": 13.0820, "longitude": 80.2150, "accuracy": 15.0,
        "recorded_at": datetime.now(timezone.utc).isoformat(), "source": "GPS",
        "location_label": "GPS Coordinates: 13.0820°N, 80.2150°E"
    }
    hb_dict = dict(last_hb) if last_hb else {
        "battery_percentage": 50, "network_type": "4G", "bluetooth_status": "ENABLED",
        "motion_activity": "STATIONARY", "recorded_at": loc_dict["recorded_at"]
    }

    now = datetime.now(timezone.utc)
    conn_status, conn_label, conn_desc = classify_connection_status(
        last_heartbeat_iso=hb_dict.get("recorded_at", loc_dict["recorded_at"]),
        last_battery_pct=hb_dict.get("battery_percentage", 50),
        motion_activity=hb_dict.get("motion_activity", "STATIONARY"),
        simulated_network=hb_dict.get("network_type", "4G"),
        current_time=now
    )

    confidence = calculate_location_confidence(
        source=loc_dict.get("source", "GPS"),
        accuracy_m=loc_dict.get("accuracy", 10.0),
        recorded_iso=loc_dict["recorded_at"],
        current_time=now
    )

    summary = synthesize_emergency_summary(
        user_name=user["full_name"],
        user_id=user_id,
        location_name=loc_dict.get("location_label", "Unknown location"),
        latitude=loc_dict["latitude"],
        longitude=loc_dict["longitude"],
        accuracy_m=loc_dict.get("accuracy", 15.0),
        recorded_iso=loc_dict["recorded_at"],
        battery_pct=hb_dict.get("battery_percentage", 50),
        network_type=hb_dict.get("network_type", "4G"),
        bluetooth_state=hb_dict.get("bluetooth_status", "ENABLED"),
        zone_name=loc_dict.get("location_label", "Registered Safe Zone"),
        zone_category="NORMAL",
        panic_active=active_panic is not None,
        connection_status=conn_status,
        confidence=confidence,
        crowd_signals_count=crowd_count
    )

    return summary

# Official Emergency Brief Export (for first responders & emergency services)
@app.get("/api/safety/export-brief/{user_id}", response_class=PlainTextResponse)
async def export_emergency_brief(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """
    Generate clean, printable official Emergency Safety Incident Brief.
    """
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        raise HTTPException(status_code=404, detail="User not found")

    cursor.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,))
    profile = cursor.fetchone()

    cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ?", (user_id,))
    contacts = cursor.fetchall()

    cursor.execute("SELECT * FROM locations WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 5", (user_id,))
    locs = cursor.fetchall()

    cursor.execute("SELECT * FROM device_heartbeats WHERE user_id = ? ORDER BY recorded_at DESC LIMIT 1", (user_id,))
    last_hb = cursor.fetchone()

    cursor.execute("SELECT * FROM panic_events WHERE user_id = ? AND status = 'ACTIVE' ORDER BY activated_at DESC LIMIT 1", (user_id,))
    panic = cursor.fetchone()

    conn.close()

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    last_loc = dict(locs[0]) if locs else {}
    hb_dict = dict(last_hb) if last_hb else {}
    prof_dict = dict(profile) if profile else {}

    brief = f"""================================================================================
GUARDNEXA-SAFETY OFFICIAL EMERGENCY SAFETY INCIDENT BRIEF
Generated: {now_utc}
Principle: Honest Uncertainty & Verified Data Lineage
================================================================================

1. SUBJECT IDENTIFICATION
--------------------------------------------------------------------------------
Full Name:        {user['full_name']}
User ID:          {user['id']}
Contact Phone:    {user['phone_number'] or 'N/A'}
Blood Type:       {prof_dict.get('blood_type', 'O+')}
Medical Notes:    {prof_dict.get('emergency_notes', 'None recorded')}
Allergies:        {prof_dict.get('allergies', 'None')}

2. CURRENT EMERGENCY STATUS
--------------------------------------------------------------------------------
Panic SOS State:  {'🔴 ACTIVE EMERGENCY (Triggered by user)' if panic else '🟢 NOT ACTIVATED'}
Connection State: {'OFFLINE / UNREACHABLE' if hb_dict.get('network_type') == 'OFFLINE' else 'COMMUNICATING'}
Battery Level:    {hb_dict.get('battery_percentage', 'N/A')}% (at last transmission)
Network Type:     {hb_dict.get('network_type', 'N/A')}

3. LAST TRUSTWORTHY LOCATION DATA
--------------------------------------------------------------------------------
Latitude:         {last_loc.get('latitude', 'N/A')}
Longitude:        {last_loc.get('longitude', 'N/A')}
Precision Radius: ±{last_loc.get('accuracy', 'N/A')} meters
Signal Source:    {last_loc.get('source', 'GPS')}
Confidence Level: {last_loc.get('confidence', 'MEDIUM')}
Location Label:   {last_loc.get('location_label', 'N/A')}
Recorded At:      {last_loc.get('recorded_at', 'N/A')}

Google Maps Link: https://www.google.com/maps?q={last_loc.get('latitude', '')},{last_loc.get('longitude', '')}

4. THE 4 GOLDEN QUESTIONS (SYSTEM SYNTHESIS)
--------------------------------------------------------------------------------
Q1. What do we actually know?
    -> Location was verified near {last_loc.get('location_label', 'Registered Address')}. Last battery was {hb_dict.get('battery_percentage', 'N/A')}%.

Q2. When did we know it?
    -> Signal captured at {last_loc.get('recorded_at', 'N/A')}.

Q3. How reliable is that information?
    -> Confidence rated {last_loc.get('confidence', 'MEDIUM')}. Do NOT assume device is guaranteed to still be at this exact point if time elapsed is significant.

Q4. What should emergency personnel / guardians do next?
    -> Check sector around last known GPS coordinates. Attempt direct cellular line or inquire with listed primary emergency contacts.

5. DESIGNATED EMERGENCY CONTACTS
--------------------------------------------------------------------------------
"""
    for c in contacts:
        brief += f"- {c['contact_name']} ({c['relationship']}): {c['phone_number']}\n"

    brief += """================================================================================
DISCLAIMER: GuardNexa-safety preserves and communicates the latest trustworthy information
it received prior to any power loss or network severance.
================================================================================
"""
    return brief

# Mount Static Assets & Frontend
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
@app.get("/child")
@app.get("/parent")
async def serve_index():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "GuardNexa-safety API is running."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8000, reload=True)
