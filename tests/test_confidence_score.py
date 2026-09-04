"""
Unit Tests for Location Confidence & Transparent Safety Scoring
"""
import pytest
from datetime import datetime, timezone, timedelta
from backend.app.safety_engine import calculate_location_confidence, compute_safety_score
from backend.app.models import ConfidenceLevel, ConnectionStatus

def test_high_confidence_fresh_gps():
    now = datetime.now(timezone.utc)
    fresh_iso = (now - timedelta(seconds=30)).isoformat()
    conf = calculate_location_confidence(
        source="GPS",
        accuracy_m=12.0,
        recorded_iso=fresh_iso,
        current_time=now
    )
    assert conf == ConfidenceLevel.HIGH

def test_medium_confidence_cell_network():
    now = datetime.now(timezone.utc)
    fresh_iso = (now - timedelta(seconds=60)).isoformat()
    conf = calculate_location_confidence(
        source="NETWORK",
        accuracy_m=45.0,
        recorded_iso=fresh_iso,
        current_time=now
    )
    assert conf == ConfidenceLevel.MEDIUM

def test_low_confidence_stale_location():
    now = datetime.now(timezone.utc)
    stale_iso = (now - timedelta(minutes=45)).isoformat()
    conf = calculate_location_confidence(
        source="GPS",
        accuracy_m=15.0,
        recorded_iso=stale_iso,
        current_time=now
    )
    assert conf == ConfidenceLevel.LOW

def test_unknown_confidence_very_old():
    now = datetime.now(timezone.utc)
    very_old_iso = (now - timedelta(hours=14)).isoformat()
    conf = calculate_location_confidence(
        source="GPS",
        accuracy_m=5.0,
        recorded_iso=very_old_iso,
        current_time=now
    )
    assert conf == ConfidenceLevel.UNKNOWN

def test_safety_score_calculation_breakdown():
    score, breakdown = compute_safety_score(
        connection_status=ConnectionStatus.ONLINE,
        battery_pct=85,
        confidence=ConfidenceLevel.HIGH,
        zone_status="SAFE_ZONE",
        panic_active=False,
        last_checkin_age_sec=600
    )
    # Online (25) + High Bat (25) + High Loc (25) + Safe Zone (15) + Checkin (10) = 100
    assert score == 100
    assert breakdown["connection_points"] == 25
    assert breakdown["battery_points"] == 25
    assert breakdown["location_points"] == 25

def test_safety_score_panic_override():
    score, breakdown = compute_safety_score(
        connection_status=ConnectionStatus.ONLINE,
        battery_pct=100,
        confidence=ConfidenceLevel.HIGH,
        zone_status="SAFE_ZONE",
        panic_active=True
    )
    assert score == 10
    assert breakdown["status"] == "CRITICAL"
