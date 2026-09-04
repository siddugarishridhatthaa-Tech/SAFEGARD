"""
Unit Tests for Anti-Stalking Protections & Transparent Audit Trail
"""
import pytest
from backend.app.database import init_db, get_db_connection
from backend.app.audit_engine import log_audit_event, verify_guardian_access, get_user_audit_trail
from backend.app.seed_data import seed_database

@pytest.fixture(autouse=True)
def setup_db():
    init_db()
    seed_database()

def test_authorized_guardian_access():
    # Rajesh is approved guardian for Siddhu
    is_authorized = verify_guardian_access("parent_rajesh", "user_siddhu")
    assert is_authorized is True

def test_unauthorized_stranger_access():
    # Random ID has no approved consent record
    is_authorized = verify_guardian_access("stranger_999", "user_siddhu")
    assert is_authorized is False

def test_audit_event_logging():
    log_id = log_audit_event(
        actor_id="parent_rajesh",
        actor_name="Rajesh (Dad)",
        target_user_id="user_siddhu",
        action="VIEW_SAFETY_TIMELINE",
        details="Inspected full breadcrumbs history"
    )
    assert log_id is not None

    trail = get_user_audit_trail("user_siddhu")
    assert len(trail) > 0
    latest = trail[0]
    assert latest["actor_id"] == "parent_rajesh"
    assert latest["action"] == "VIEW_SAFETY_TIMELINE"
