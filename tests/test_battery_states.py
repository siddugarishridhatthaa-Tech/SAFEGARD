"""
Unit Tests for Battery Thresholds & Shutdown Classification
"""
import pytest
from datetime import datetime, timezone, timedelta
from backend.app.safety_engine import classify_connection_status, compute_safety_score
from backend.app.models import ConnectionStatus, ConfidenceLevel

def test_normal_battery_online():
    now = datetime.now(timezone.utc)
    recent_iso = (now - timedelta(seconds=45)).isoformat()
    status, label, desc = classify_connection_status(
        last_heartbeat_iso=recent_iso,
        last_battery_pct=75,
        motion_activity="STATIONARY",
        simulated_network="4G",
        current_time=now
    )
    assert status == ConnectionStatus.ONLINE
    assert "Online" in label

def test_critical_battery_shutdown_detection():
    now = datetime.now(timezone.utc)
    # Stale heartbeat (7 minutes ago) with 3% battery
    stale_iso = (now - timedelta(minutes=7)).isoformat()
    status, label, desc = classify_connection_status(
        last_heartbeat_iso=stale_iso,
        last_battery_pct=3,
        motion_activity="STATIONARY",
        simulated_network="4G",
        current_time=now
    )
    assert status == ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN
    assert "battery shutdown" in label.lower()
    assert "3%" in desc

def test_immediate_offline_with_low_battery():
    now = datetime.now(timezone.utc)
    status, label, desc = classify_connection_status(
        last_heartbeat_iso=now.isoformat(),
        last_battery_pct=4,
        motion_activity="STATIONARY",
        simulated_network="OFFLINE",
        current_time=now
    )
    assert status == ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN
