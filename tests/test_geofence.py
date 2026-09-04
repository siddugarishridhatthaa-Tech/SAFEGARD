"""
Unit Tests for Geofencing Engine & Boundary Math
"""
import pytest
from backend.app.geofence_engine import haversine_distance, check_point_in_circle, evaluate_zones

def test_haversine_same_point():
    # Distance to self is 0
    dist = haversine_distance(13.0850, 80.2100, 13.0850, 80.2100)
    assert dist == 0.0

def test_haversine_known_distance():
    # Anna Nagar East (13.0850, 80.2100) to Anna Nagar Roundtana (13.0835, 80.2138) ~ 440m
    dist = haversine_distance(13.0850, 80.2100, 13.0835, 80.2138)
    assert 400 < dist < 500

def test_safe_zone_detection():
    safe_zones = [{
        "id": "sz_home",
        "name": "Home (Anna Nagar)",
        "type": "HOME",
        "latitude": 13.0850,
        "longitude": 80.2100,
        "radius_meters": 200.0,
        "enabled": True
    }]
    danger_zones = []

    # Inside Home zone (50m away)
    res_inside = evaluate_zones(13.0852, 80.2102, safe_zones, danger_zones)
    assert res_inside["status_label"] == "SAFE_ZONE"
    assert len(res_inside["matched_safe_zones"]) == 1
    assert res_inside["matched_safe_zones"][0]["name"] == "Home (Anna Nagar)"

    # Outside Home zone (1km away)
    res_outside = evaluate_zones(13.0950, 80.2200, safe_zones, danger_zones)
    assert res_outside["status_label"] == "NORMAL_AREA"
    assert len(res_outside["matched_safe_zones"]) == 0

def test_danger_zone_priority():
    safe_zones = [{
        "id": "sz_office",
        "name": "Tech Lab",
        "latitude": 13.0720,
        "longitude": 80.2010,
        "radius_meters": 300.0,
        "enabled": True
    }]
    danger_zones = [{
        "id": "dz_industrial",
        "name": "Industrial Hazard Hub",
        "risk_level": "HIGH_RISK",
        "reason": "Dangerous transit construction",
        "source": "City Police",
        "latitude": 13.0720,
        "longitude": 80.2010,
        "radius_meters": 300.0,
        "enabled": True
    }]

    # When overlapping, danger zone alerts take priority for user safety
    res = evaluate_zones(13.0720, 80.2010, safe_zones, danger_zones)
    assert res["status_label"] == "DANGER_ZONE"
    assert len(res["matched_danger_zones"]) == 1
    assert res["matched_danger_zones"][0]["risk_level"] == "HIGH_RISK"
