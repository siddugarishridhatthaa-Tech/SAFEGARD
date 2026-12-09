"""
Integration Tests for SafeGrid REST API Endpoints
"""
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.database import init_db
from backend.app.seed_data import seed_database
from backend.app.security import create_access_token

client = TestClient(app)


def _auth_headers(user_id="user_siddhu", role="USER", name="Siddhu"):
    token = create_access_token(user_id, role, name)
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture(autouse=True)
def setup_test_env():
    init_db()
    seed_database()

def test_get_users():
    response = client.get("/api/auth/users", headers=_auth_headers("parent_rajesh", "PARENT", "Rajesh"))
    assert response.status_code == 200
    data = response.json()
    assert "users" in data
    assert len(data["users"]) >= 3

def test_ingest_heartbeat_flow():
    payload = {
        "device_id": "device_pixel7",
        "user_id": "user_siddhu",
        "latitude": 13.0850,
        "longitude": 80.2100,
        "gps_accuracy": 10.0,
        "battery_percentage": 92,
        "is_charging": True,
        "network_type": "WIFI",
        "gps_status": "ACTIVE",
        "bluetooth_status": "ENABLED",
        "app_status": "FOREGROUND",
        "motion_activity": "STATIONARY"
    }
    response = client.post("/api/devices/heartbeat", json=payload, headers=_auth_headers())
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["safety_score"] >= 80

def test_panic_activation_and_cancellation():
    headers = _auth_headers()
    # 1. Activate
    activate_payload = {
        "user_id": "user_siddhu",
        "device_id": "device_pixel7",
        "latitude": 13.0820,
        "longitude": 80.2150,
        "battery_percentage": 30,
        "reason": "Test Panic Trigger"
    }
    res_act = client.post("/api/panic/activate", json=activate_payload, headers=headers)
    assert res_act.status_code == 200
    act_data = res_act.json()
    assert act_data["status"] == "success"

    # Verify status
    res_stat = client.get("/api/panic/status/user_siddhu", headers=headers)
    assert res_stat.status_code == 200
    assert res_stat.json()["panic_active"] is True

    # 2. Cancel
    cancel_payload = {
        "user_id": "user_siddhu",
        "reason": "False Alarm Test"
    }
    res_canc = client.post("/api/panic/cancel", json=cancel_payload, headers=headers)
    assert res_canc.status_code == 200
    assert res_canc.json()["status"] == "success"

    # Verify status again
    res_stat2 = client.get("/api/panic/status/user_siddhu", headers=headers)
    assert res_stat2.json()["panic_active"] is False

def test_checkin_flow():
    checkin_payload = {
        "user_id": "user_siddhu",
        "status": "SAFE",
        "message": "All safe at college campus.",
        "latitude": 13.0100,
        "longitude": 80.2350,
        "battery_percentage": 80
    }
    response = client.post("/api/checkin", json=checkin_payload, headers=_auth_headers())
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"

def test_trigger_demo_scenarios():
    # Test triggering Scenario 1 (Safe at Home)
    res1 = client.post("/api/demo/trigger/1")
    assert res1.status_code == 200
    assert res1.json()["safety_score"] >= 90

    # Test triggering Scenario 5 (Battery Shutdown / Unreachable)
    res5 = client.post("/api/demo/trigger/5")
    assert res5.status_code == 200
    data5 = res5.json()
    assert data5["connection_status"] in ["POSSIBLE_BATTERY_SHUTDOWN", "PHONE_UNREACHABLE"]

def test_emergency_summary():
    response = client.get("/api/safety/summary/user_siddhu", headers=_auth_headers("parent_rajesh", "PARENT", "Rajesh"))
    assert response.status_code == 200
    data = response.json()
    assert "what_we_know" in data
    assert "when_we_knew_it" in data
    assert "how_reliable" in data
    assert "recommended_action" in data

def test_database_status():
    response = client.get("/api/admin/database-status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "connected"
    assert data["sqlite"]["connected"] is True
    assert data["sqlite"]["table_count"] >= 18
    assert "badge_text" in data

def test_child_and_parent_routes():
    res_child = client.get("/child")
    assert res_child.status_code == 200
    assert "GuardNexa-safety" in res_child.text

    res_parent = client.get("/parent")
    assert res_parent.status_code == 200
    assert "GuardNexa-safety" in res_parent.text
