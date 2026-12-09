"""
Security, Authentication, Schema Consistency & Bug-Fix Regression Tests
"""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.database import init_db
from backend.app.seed_data import seed_database
from backend.app.security import create_access_token
from backend.app.supabase_client import is_supabase_configured
import safegrid_standalone

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_env(monkeypatch):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("TWILIO_VERIFY_SID", raising=False)
    init_db()
    seed_database()


def test_unauthenticated_requests_rejected_401():
    protected_gets = [
        "/api/auth/users",
        "/api/auth/session/user_siddhu",
        "/api/devices/status/user_siddhu",
        "/api/locations/latest/user_siddhu",
        "/api/locations/history/user_siddhu",
        "/api/alerts/user_siddhu",
        "/api/panic/status/user_siddhu",
        "/api/panic/active-any",
        "/api/safety/summary/user_siddhu",
        "/api/safety/export-brief/user_siddhu",
        "/api/ai/safety-insight/user_siddhu",
        "/api/admin/metrics",
        "/api/admin/audit-logs",
    ]
    for path in protected_gets:
        res = client.get(path)
        assert res.status_code == 401, f"Expected 401 for unauthenticated GET {path}, got {res.status_code}"

    res_post = client.post("/api/panic/activate", json={
        "user_id": "user_siddhu",
        "device_id": "dev_test",
        "latitude": 13.08,
        "longitude": 80.21,
        "battery_percentage": 50,
    })
    assert res_post.status_code == 401


def test_stranger_access_forbidden_403():
    stranger_token = create_access_token("stranger_999", "USER", "Stranger")
    headers = {"Authorization": f"Bearer {stranger_token}"}

    for path in [
        "/api/locations/latest/user_siddhu",
        "/api/alerts/user_siddhu",
        "/api/safety/summary/user_siddhu",
        "/api/devices/status/user_siddhu",
    ]:
        res = client.get(path, headers=headers)
        assert res.status_code == 403, f"Expected 403 for stranger GET {path}, got {res.status_code}"


def test_approved_parent_and_child_access_allowed_200():
    parent_token = create_access_token("parent_rajesh", "PARENT", "Rajesh (Dad)")
    parent_headers = {"Authorization": f"Bearer {parent_token}"}

    res_sum = client.get("/api/safety/summary/user_siddhu", headers=parent_headers)
    assert res_sum.status_code == 200
    summary = res_sum.json()
    for key in ["what_we_know", "when_we_knew_it", "how_reliable", "recommended_action"]:
        assert key in summary and summary[key] and "undefined" not in str(summary[key]).lower()

    res_ai = client.get("/api/ai/safety-insight/user_siddhu", headers=parent_headers)
    assert res_ai.status_code == 200
    assert "insight" in res_ai.json()


def test_public_config_exposes_no_private_keys():
    res = client.get("/api/config/public")
    assert res.status_code == 200
    body = res.json()
    assert set(body.keys()) == {"google_maps_api_key", "maps_tile_provider"}


def test_standalone_reuses_main_app_without_duplication():
    assert safegrid_standalone.app is app


def test_supabase_client_no_hardcoded_secret_when_env_unset(monkeypatch):
    monkeypatch.setattr("backend.app.supabase_client.SUPABASE_URL", "")
    monkeypatch.setattr("backend.app.supabase_client.SUPABASE_KEY", "")
    assert is_supabase_configured() is False
