"""
SafeGrid - Test Suite for WhatsApp Dispatch, Continuous Siren flags,
15-Minute Signal Loss Watchdog, Nearest Police Station, and Crowd Signals.
"""
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.database import init_db, get_db_connection
from backend.app.security import create_access_token


def _auth_headers(user_id="user_siddhu", role="USER", name="Siddhu"):
    return {"Authorization": f"Bearer {create_access_token(user_id, role, name)}"}

@pytest.fixture(scope="module", autouse=True)
def setup_database():
    init_db()

@pytest.fixture(autouse=True)
def isolate_external_gateways(monkeypatch):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("TWILIO_VERIFY_SID", raising=False)

@pytest.fixture
def client():
    return TestClient(app)

def test_get_police_stations(client):
    res = client.get("/api/police/stations")
    assert res.status_code == 200
    data = res.json()
    assert "police_stations" in data
    assert len(data["police_stations"]) >= 5
    station_names = [s["name"] for s in data["police_stations"]]
    assert any("Anna Nagar" in name for name in station_names)

def test_get_nearest_police_station(client):
    # Location near Anna Nagar East
    res = client.get("/api/police/nearest?lat=13.0850&lng=80.2100")
    assert res.status_code == 200
    data = res.json()
    assert "nearest_station" in data
    nearest = data["nearest_station"]
    assert "Anna Nagar" in nearest["name"]
    assert nearest["distance_km"] < 2.0
    assert "phone_number" in nearest

def test_crowd_signals(client):
    res = client.get("/api/police/crowd-signals?lat=13.0850&lng=80.2100&radius_m=500")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["detected_signals_count"] >= 3
    assert data["estimated_people_nearby"] >= 5
    assert len(data["signals"]) >= 3

def test_panic_activation_includes_whatsapp_and_alarm(client):
    payload = {
        "user_id": "user_siddhu",
        "device_id": "dev_siddhu_pixel",
        "latitude": 13.0850,
        "longitude": 80.2100,
        "battery_percentage": 78,
        "reason": "Test Panic with WhatsApp dispatch"
    }
    res = client.post("/api/panic/activate", json=payload, headers=_auth_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["alarm_sound"] is True
    assert "whatsapp_url" in data
    assert "sms_url" in data
    assert "wa.me" in data["whatsapp_url"]
    assert "sms:" in data["sms_url"]
    assert "7010569306" in data["whatsapp_url"]
    assert "9000011111" not in data["whatsapp_url"]
    assert "google.com%2Fmaps" in data["whatsapp_url"] or "maps" in data["whatsapp_url"]

def test_15min_signal_loss_escalation(client):
    # Test with simulated 15min loss
    res = client.post("/api/police/check-signal-loss/user_siddhu", json={"simulate_15min": True}, headers=_auth_headers("parent_rajesh", "PARENT", "Rajesh"))
    assert res.status_code == 200
    data = res.json()
    assert data["is_15min_lost"] is True
    assert data["status"] == "escalated"
    assert "nearest_station" in data
    assert "Police Station" in data["nearest_station"]["name"]
    assert "incident_brief" in data
    assert "POLICE ESCALATION" in data["incident_brief"]
    assert "whatsapp_rescue_url" in data

def test_expanded_tamil_nadu_police_coverage(client):
    res = client.get("/api/police/stations")
    assert res.status_code == 200
    data = res.json()
    stations = data["police_stations"]
    assert len(stations) >= 28
    addresses = " ".join([s["address"] for s in stations])
    # Check coverage of key TN districts
    assert "Chennai" in addresses
    assert "Coimbatore" in addresses
    assert "Madurai" in addresses
    assert "Trichy" in addresses or "Tiruchirappalli" in addresses
    assert "Salem" in addresses
    assert "Tirunelveli" in addresses

def test_geographic_features_bridges_and_rivers(client):
    res = client.get("/api/police/geographic-features")
    assert res.status_code == 200
    data = res.json()
    assert "features" in data
    features = data["features"]
    assert len(features) >= 15
    types = {f["feature_type"] for f in features}
    assert "BRIDGE" in types
    assert "RIVER" in types
    names = [f["name"] for f in features]
    assert any("Kathipara" in n or "Napier" in n or "Pamban" in n for n in names)
    assert any("Cauvery" in n or "Adyar" in n or "Vaigai" in n for n in names)

def test_parent_allowed_and_disallowed_boundary_creation(client):
    # Test creating Allowed Place
    allowed_payload = {
        "user_id": "user_siddhu",
        "zone_type": "ALLOWED",
        "name": "Father Company Tech Park",
        "latitude": 12.9800,
        "longitude": 80.2200,
        "radius_meters": 500.0,
        "source": "Parent Marked Safe Boundary"
    }
    res_allowed = client.post("/api/zones/parent-boundary", json=allowed_payload, headers=_auth_headers("parent_rajesh", "PARENT", "Rajesh"))
    assert res_allowed.status_code == 200
    assert res_allowed.json()["status"] == "success"

    # Test creating Disallowed Place
    disallowed_payload = {
        "user_id": "user_siddhu",
        "zone_type": "DISALLOWED",
        "name": "Restricted Dark Canal Bank",
        "latitude": 12.9700,
        "longitude": 80.2100,
        "radius_meters": 300.0,
        "reason": "Unlit water channel with zero night visibility",
        "risk_level": "HIGH_RISK",
        "source": "Parent Prohibited Boundary"
    }
    res_disallowed = client.post("/api/zones/parent-boundary", json=disallowed_payload, headers=_auth_headers("parent_rajesh", "PARENT", "Rajesh"))
    assert res_disallowed.status_code == 200
    assert res_disallowed.json()["status"] == "success"

def test_crowd_signals_high_density_50_plus(client):
    res = client.get("/api/police/crowd-signals?lat=13.0850&lng=80.2100&radius_m=800")
    assert res.status_code == 200
    data = res.json()
    assert data["detected_signals_count"] >= 50
    assert data["estimated_people_nearby"] >= 100
    assert len(data["signals"]) >= 50

def test_send_otp_quick_dispatch(client):
    res = client.post("/api/auth/send-otp-quick", json={"phone_number": "+91 7010569306"})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert "otp_code" not in data
    assert "otp_preview" not in data
    conn = get_db_connection()
    row = conn.execute("SELECT otp_code FROM pending_registrations WHERE phone_number = ?", ("+917010569306",)).fetchone()
    conn.close()
    assert row is not None and len(row["otp_code"]) == 6

def test_location_off_1sec_watchdog_parent_alert(client):
    payload = {
        "user_id": "user_siddhu",
        "latitude": 13.0850,
        "longitude": 80.2100,
        "address": "Anna Nagar East, Chennai",
        "reason": "Child manually toggled location services OFF"
    }
    res = client.post("/api/alerts/location-off", json=payload, headers=_auth_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["action"] == "AUTOMATIC_PARENT_MESSAGE_1_SECOND"
    assert "7010569306" in data["recipient_whatsapp"]
    assert "whatsapp_url" in data
    assert "wa.me" in data["whatsapp_url"]
    assert "maps" in data["whatsapp_url"]
    assert "TURNED OFF LOCATION SERVICES" in data["message"]

def test_phone_broken_immediate_dispatch(client):
    payload = {
        "user_id": "user_siddhu",
        "latitude": 13.0850,
        "longitude": 80.2100,
        "address": "Anna Nagar East, Chennai",
        "battery_level": 74,
        "is_charging": False,
        "network_type": "4G",
        "accuracy": 8.0,
        "impact_g": 32.4,
        "reason": "Severe drop impact detected (Phone is broken)"
    }
    res = client.post("/api/alerts/phone-broken", json=payload, headers=_auth_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["action"] == "IMMEDIATE_PHONE_BROKEN_DISPATCH"
    assert "phone is broken" in data["message"]
    assert "7010569306" in data["recipient_whatsapp"]
    assert "wa.me" in data["whatsapp_url"]
    assert "google_maps_url" in data
    assert "13.085" in data["google_maps_url"]

def test_signal_loss_immediate_alert(client):
    payload = {
        "user_id": "user_siddhu",
        "latitude": 13.0850,
        "longitude": 80.2100,
        "address": "Anna Nagar East, Chennai",
        "battery_level": 60,
        "reason": "Data disconnected / offline"
    }
    res = client.post("/api/alerts/signal-lost", json=payload, headers=_auth_headers())
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["action"] == "IMMEDIATE_SIGNAL_LOSS_ALERT"
    assert "7010569306" in data["recipient_whatsapp"]
    assert "wa.me" in data["whatsapp_url"]



