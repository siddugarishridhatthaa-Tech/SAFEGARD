"""
Unit Tests for Dual-Role (Parent & Son) Onboarding, Zero-Default Registration, and OTP Verification
"""
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.database import init_db, get_db_connection
from backend.app.seed_data import seed_database

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_test_env(monkeypatch):
    monkeypatch.delenv("TWILIO_VERIFY_SID", raising=False)
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    init_db()
    seed_database()

def test_full_custom_parent_registration_flow():
    # 1. Register with all custom personal, medical, emergency and safe zone details
    reg_payload = {
        "role": "PARENT",
        "full_name": "Dr. Subramanian (Dad)",
        "phone_number": "+91 94444 11223",
        "email": "subramanian@safegrid.internal",
        "age": 48,
        "gender": "Male",
        "blood_group": "B+",
        "allergies": "Dust, Penicillin",
        "medical_notes": "Hypertension meds",
        "primary_contact_name": "Kavitha (Mom)",
        "primary_contact_phone": "+91 94444 55667",
        "primary_contact_relationship": "Spouse",
        "secondary_contact_name": "Vijay (Brother)",
        "secondary_contact_phone": "+91 94444 88990",
        "secondary_contact_relationship": "Sibling",
        "home_name": "Subramanian Villa",
        "home_address": "Besant Nagar, Chennai",
        "home_latitude": 13.0002,
        "home_longitude": 80.2668,
        "home_radius_meters": 250.0,
        "low_battery_threshold": 15,
        "emergency_pin": "5678",
        "location_sharing_consent": True,
        "ble_sharing_consent": True
    }

    res_send = client.post("/api/auth/register-and-send-otp", json=reg_payload)
    assert res_send.status_code == 200
    send_data = res_send.json()
    assert send_data["status"] == "success"
    assert "otp_preview" not in send_data
    assert "otp_code" not in send_data

    conn = get_db_connection()
    row = conn.execute("SELECT otp_code FROM pending_registrations WHERE phone_number = ?", ("+919444411223",)).fetchone()
    conn.close()
    assert row is not None
    otp = row["otp_code"]
    assert len(otp) == 6

    # 2. Verify OTP & Activate
    res_act = client.post("/api/auth/verify-and-activate", json={
        "phone_number": "+91 94444 11223",
        "otp_code": otp
    })
    assert res_act.status_code == 200
    act_data = res_act.json()
    assert act_data["status"] == "success"
    assert act_data["user"]["full_name"] == "Dr. Subramanian (Dad)"
    assert act_data["user"]["blood_group"] == "B+"
    assert act_data["user"]["allergies"] == "Dust, Penicillin"

def test_full_custom_son_registration_and_family_linking():
    # 1. Register Son
    son_payload = {
        "role": "USER",
        "full_name": "Aditya (Son)",
        "phone_number": "+91 91111 22233",
        "email": "aditya@safegrid.internal",
        "age": 19,
        "gender": "Male",
        "blood_group": "O+",
        "allergies": "None",
        "medical_notes": "None",
        "primary_contact_name": "Ramesh (Dad)",
        "primary_contact_phone": "+91 91111 44455",
        "primary_contact_relationship": "Father",
        "home_name": "Aditya Home",
        "home_address": "Anna Nagar West, Chennai",
        "home_latitude": 13.0880,
        "home_longitude": 80.2050,
        "home_radius_meters": 200.0,
        "low_battery_threshold": 10,
        "emergency_pin": "9999",
        "location_sharing_consent": True,
        "ble_sharing_consent": True
    }

    res_send = client.post("/api/auth/register-and-send-otp", json=son_payload)
    assert res_send.status_code == 200
    send_data = res_send.json()
    assert "otp_preview" not in send_data

    conn = get_db_connection()
    row = conn.execute("SELECT otp_code FROM pending_registrations WHERE phone_number = ?", ("+919111122233",)).fetchone()
    conn.close()
    otp = row["otp_code"]

    res_act = client.post("/api/auth/verify-and-activate", json={
        "phone_number": "+91 91111 22233",
        "otp_code": otp
    })
    assert res_act.status_code == 200
    act_data = res_act.json()
    assert "access_token" in act_data
    son_id = act_data["user"]["id"]

    # 2. Link Family Member (authenticated as parent_rajesh)
    from backend.app.security import create_access_token
    parent_headers = {"Authorization": f"Bearer {create_access_token('parent_rajesh', 'PARENT', 'Rajesh')}"}
    res_link = client.post("/api/auth/link-family", json={
        "parent_id": "parent_rajesh",
        "child_phone": "+91 91111 22233"
    }, headers=parent_headers)
    assert res_link.status_code == 200
    assert res_link.json()["status"] == "success"
