"""
Unit Tests for Safe Journey Tracking & ETA Deviation Monitoring
"""
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.database import init_db
from backend.app.seed_data import seed_database
from backend.app.security import create_access_token

client = TestClient(app)


def _auth_headers(user_id="user_siddhu", role="USER", name="Siddhu"):
    return {"Authorization": f"Bearer {create_access_token(user_id, role, name)}"}

@pytest.fixture(autouse=True)
def setup_test_env():
    init_db()
    seed_database()

def test_start_and_complete_safe_journey():
    # 1. Start Journey
    start_payload = {
        "user_id": "user_siddhu",
        "destination_name": "Anna University Campus",
        "destination_lat": 13.0100,
        "destination_lng": 80.2350,
        "estimated_duration_minutes": 25,
        "route_label": "Home to College Lab"
    }
    headers = _auth_headers()
    res_start = client.post("/api/journeys/start", json=start_payload, headers=headers)
    assert res_start.status_code == 200
    start_data = res_start.json()
    assert start_data["status"] == "success"
    journey_id = start_data["journey_id"]

    # 2. Check Active Status
    res_active = client.get("/api/journeys/active/user_siddhu", headers=headers)
    assert res_active.status_code == 200
    active_data = res_active.json()
    assert active_data["has_active_journey"] is True
    assert active_data["journey"]["id"] == journey_id

    # 3. Complete Journey
    res_comp = client.post(f"/api/journeys/complete/{journey_id}", headers=headers)
    assert res_comp.status_code == 200
    assert res_comp.json()["status"] == "success"

    # 4. Verify No Active Journey Remains
    res_active2 = client.get("/api/journeys/active/user_siddhu", headers=headers)
    assert res_active2.status_code == 200
    assert res_active2.json()["has_active_journey"] is False

def test_export_emergency_brief():
    res = client.get("/api/safety/export-brief/user_siddhu", headers=_auth_headers("parent_rajesh", "PARENT", "Rajesh"))
    assert res.status_code == 200
    text = res.text
    assert "GUARDNEXA-SAFETY OFFICIAL EMERGENCY SAFETY INCIDENT BRIEF" in text
    assert "THE 4 GOLDEN QUESTIONS" in text
    assert "Siddhu" in text
