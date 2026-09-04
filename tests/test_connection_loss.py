"""
Unit Tests for 4-Level Connection Loss Engine
Level 1: Temporary Connection Loss (Unstable)
Level 2: Device Unreachable
Level 3: Possible Battery Shutdown
Level 4: Possible Device Interruption
"""
import pytest
from datetime import datetime, timezone, timedelta
from backend.app.safety_engine import classify_connection_status
from backend.app.models import ConnectionStatus

def test_level_1_connection_unstable():
    now = datetime.now(timezone.utc)
    # 7 minutes stale (between 5m and 15m), normal battery
    stale_iso = (now - timedelta(minutes=7)).isoformat()
    status, label, desc = classify_connection_status(
        last_heartbeat_iso=stale_iso,
        last_battery_pct=65,
        motion_activity="STATIONARY",
        simulated_network="4G",
        current_time=now
    )
    assert status == ConnectionStatus.CONNECTION_UNSTABLE
    assert "unstable" in label.lower()

def test_level_2_device_unreachable():
    now = datetime.now(timezone.utc)
    # 20 minutes stale (>15m), normal battery
    stale_iso = (now - timedelta(minutes=20)).isoformat()
    status, label, desc = classify_connection_status(
        last_heartbeat_iso=stale_iso,
        last_battery_pct=45,
        motion_activity="STATIONARY",
        simulated_network="4G",
        current_time=now
    )
    assert status == ConnectionStatus.PHONE_UNREACHABLE
    assert "unreachable" in label.lower()

def test_level_3_possible_battery_shutdown():
    now = datetime.now(timezone.utc)
    # 6 minutes stale with <= 5% battery
    stale_iso = (now - timedelta(minutes=6)).isoformat()
    status, label, desc = classify_connection_status(
        last_heartbeat_iso=stale_iso,
        last_battery_pct=2,
        motion_activity="STATIONARY",
        simulated_network="4G",
        current_time=now
    )
    assert status == ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN

def test_level_4_possible_device_interruption():
    now = datetime.now(timezone.utc)
    # Abnormal impact reported
    stale_iso = (now - timedelta(minutes=2)).isoformat()
    status, label, desc = classify_connection_status(
        last_heartbeat_iso=stale_iso,
        last_battery_pct=80,
        motion_activity="ABNORMAL_IMPACT",
        simulated_network="4G",
        current_time=now
    )
    assert status == ConnectionStatus.POSSIBLE_DEVICE_INTERRUPTION
    assert "interruption" in label.lower()
