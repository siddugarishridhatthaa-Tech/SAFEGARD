"""
SafeGrid - Core Safety & Connection Loss Engine
Implements multi-level connection loss classification, confidence scoring,
transparent safety score calculation, and 4-question emergency summary synthesis.
"""
import math
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple
from .models import ConnectionStatus, SafetyStatus, ConfidenceLevel, LocationSource

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate Haversine distance between two coordinates in meters."""
    R = 6371000.0  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c

def parse_iso_time(iso_str: str) -> datetime:
    """Parse ISO timestamp safely with UTC fallback."""
    try:
        clean_str = iso_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return datetime.now(timezone.utc)

def calculate_time_age_seconds(recorded_iso: str, current_time: Optional[datetime] = None) -> float:
    """Calculate age in seconds from ISO string."""
    now = current_time or datetime.now(timezone.utc)
    rec_dt = parse_iso_time(recorded_iso)
    diff = (now - rec_dt).total_seconds()
    return max(0.0, diff)

def format_relative_time(seconds_ago: float) -> str:
    """Format seconds into human-readable relative time."""
    if seconds_ago < 30:
        return "Just now (a few seconds ago)"
    elif seconds_ago < 60:
        return f"{int(seconds_ago)} seconds ago"
    elif seconds_ago < 3600:
        mins = int(seconds_ago // 60)
        return f"{mins} minute{'s' if mins > 1 else ''} ago"
    elif seconds_ago < 86400:
        hours = int(seconds_ago // 3600)
        return f"{hours} hour{'s' if hours > 1 else ''} ago"
    else:
        days = int(seconds_ago // 86400)
        return f"{days} day{'s' if days > 1 else ''} ago"

def classify_connection_status(
    last_heartbeat_iso: Optional[str],
    last_battery_pct: int,
    motion_activity: str = "STATIONARY",
    simulated_network: str = "4G",
    current_time: Optional[datetime] = None
) -> Tuple[ConnectionStatus, str, str]:
    """
    Classify connection state according to the 4 levels defined by SafeGrid architecture.
    Returns (ConnectionStatus, ShortLabel, DetailedExplanation)
    """
    now = current_time or datetime.now(timezone.utc)
    age_seconds = calculate_time_age_seconds(last_heartbeat_iso, now) if last_heartbeat_iso else 999999.0

    # Level 4 Priority: Abnormal impact signal or sudden severe disruption
    if motion_activity == "ABNORMAL_IMPACT":
        return (
            ConnectionStatus.POSSIBLE_DEVICE_INTERRUPTION,
            "Possible device interruption",
            f"Abnormal impact telemetry observed {format_relative_time(age_seconds)}. Physical disruption possible."
        )

    # Simulated/Actual Offline State
    if simulated_network == "OFFLINE" or not last_heartbeat_iso:
        if last_battery_pct <= 5:
            return (
                ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN,
                "Possible battery shutdown",
                f"The phone's last reported battery was {last_battery_pct}%. It likely powered down due to depleted battery."
            )
        return (
            ConnectionStatus.PHONE_UNREACHABLE,
            "Phone unreachable",
            "Phone is currently disconnected from cellular and WiFi data networks."
        )

    # Level 3: Battery death takes precedence if battery was critically low and heartbeat is delayed
    if last_battery_pct <= 5 and age_seconds > 180:
        return (
            ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN,
            "Possible battery shutdown",
            f"Last heartbeat {format_relative_time(age_seconds)} reported {last_battery_pct}% battery. Device likely powered down."
        )

    # Level 4: Sudden interruption following high motion and sudden silence
    if age_seconds > 600 and motion_activity in ["RUNNING", "VEHICLE"] and last_battery_pct > 25:
        return (
            ConnectionStatus.POSSIBLE_DEVICE_INTERRUPTION,
            "Possible device interruption",
            f"Abrupt signal loss detected {format_relative_time(age_seconds)} following rapid movement. Physical disruption possible."
        )

    # Level 2: Unreachable (> 900 seconds / 15 mins)
    if age_seconds >= 900:
        return (
            ConnectionStatus.PHONE_UNREACHABLE,
            "Phone unreachable",
            f"No heartbeat received for {format_relative_time(age_seconds)}. Phone is unreachable."
        )

    # Level 1: Temporary Connection Loss (300 to 900 seconds)
    if age_seconds >= 300:
        return (
            ConnectionStatus.CONNECTION_UNSTABLE,
            "Connection unstable",
            f"Last heartbeat was {format_relative_time(age_seconds)}. Heartbeat is slightly delayed."
        )

    # Level 0: Active / Online (< 300 seconds / 5 mins)
    return (
        ConnectionStatus.ONLINE,
        "Online & Syncing",
        f"Heartbeat received {format_relative_time(age_seconds)}."
    )

def calculate_location_confidence(
    source: str,
    accuracy_m: float,
    recorded_iso: str,
    current_time: Optional[datetime] = None
) -> ConfidenceLevel:
    """
    Compute honest uncertainty rating for location reading.
    """
    age_seconds = calculate_time_age_seconds(recorded_iso, current_time)

    if age_seconds > 43200: # > 12 hours
        return ConfidenceLevel.UNKNOWN

    if source == "GPS":
        if age_seconds <= 180 and accuracy_m <= 20.0:
            return ConfidenceLevel.HIGH
        elif age_seconds <= 1800 and accuracy_m <= 100.0:
            return ConfidenceLevel.MEDIUM
        else:
            return ConfidenceLevel.LOW
    elif source in ["NETWORK", "WIFI", "USER_CONFIRMED"]:
        if age_seconds <= 600 and accuracy_m <= 150.0:
            return ConfidenceLevel.MEDIUM
        else:
            return ConfidenceLevel.LOW
    elif source == "CROWD_CONFIRMED":
        return ConfidenceLevel.MEDIUM
    elif source == "ESTIMATED":
        return ConfidenceLevel.LOW
    else:
        return ConfidenceLevel.UNKNOWN

def compute_safety_score(
    connection_status: ConnectionStatus,
    battery_pct: int,
    confidence: ConfidenceLevel,
    zone_status: str,
    panic_active: bool,
    last_checkin_age_sec: Optional[float] = None
) -> Tuple[int, Dict[str, Any]]:
    """
    Transparent safety score algorithm (0-100).
    Returns (Score, Breakdown dict)
    """
    if panic_active:
        return 10, {
            "total": 10,
            "status": "CRITICAL",
            "reason": "Panic Mode is manually active"
        }

    # Factor 1: Connection & Heartbeat (max 25 pts)
    conn_points = 25
    if connection_status == ConnectionStatus.ONLINE:
        conn_points = 25
    elif connection_status == ConnectionStatus.CONNECTION_UNSTABLE:
        conn_points = 18
    elif connection_status == ConnectionStatus.PHONE_UNREACHABLE:
        conn_points = 8
    elif connection_status in [ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN, ConnectionStatus.POSSIBLE_DEVICE_INTERRUPTION]:
        conn_points = 5

    # Factor 2: Battery Health (max 25 pts)
    bat_points = 25
    if battery_pct > 50:
        bat_points = 25
    elif battery_pct > 20:
        bat_points = 20
    elif battery_pct > 10:
        bat_points = 12
    elif battery_pct > 5:
        bat_points = 5
    else:
        bat_points = 2

    # Factor 3: Location Confidence (max 25 pts)
    loc_points = 25
    if confidence == ConfidenceLevel.HIGH:
        loc_points = 25
    elif confidence == ConfidenceLevel.MEDIUM:
        loc_points = 18
    elif confidence == ConfidenceLevel.LOW:
        loc_points = 10
    else:
        loc_points = 2

    # Factor 4: Safe vs Danger Zone (max 15 pts)
    zone_points = 15
    if zone_status == "SAFE_ZONE":
        zone_points = 15
    elif zone_status == "NORMAL_AREA":
        zone_points = 12
    elif zone_status == "CAUTION":
        zone_points = 6
    elif zone_status == "DANGER_ZONE":
        zone_points = 0

    # Factor 5: Check-in Activity (max 10 pts)
    checkin_points = 10
    if last_checkin_age_sec is not None and last_checkin_age_sec < 7200: # within 2 hrs
        checkin_points = 10
    else:
        checkin_points = 7

    total = conn_points + bat_points + loc_points + zone_points + checkin_points
    total = max(0, min(100, total))

    return total, {
        "total": total,
        "connection_points": conn_points,
        "battery_points": bat_points,
        "location_points": loc_points,
        "zone_points": zone_points,
        "checkin_points": checkin_points
    }

def synthesize_emergency_summary(
    user_name: str,
    user_id: str,
    location_name: str,
    latitude: float,
    longitude: float,
    accuracy_m: float,
    recorded_iso: str,
    battery_pct: int,
    network_type: str,
    bluetooth_state: str,
    zone_name: str,
    zone_category: str,
    panic_active: bool,
    connection_status: ConnectionStatus,
    confidence: ConfidenceLevel,
    crowd_signals_count: int = 0
) -> Dict[str, Any]:
    """
    Synthesize the 4 Golden Questions:
    1. What do we actually know?
    2. When did we know it?
    3. How reliable is that information?
    4. What should the parent do next?
    """
    rec_dt = parse_iso_time(recorded_iso)
    age_sec = calculate_time_age_seconds(recorded_iso)
    rel_time = format_relative_time(age_sec)
    time_str = rec_dt.strftime("%I:%M %p UTC")

    # Question 1: What do we actually know?
    if panic_active:
        what_know = f"CRITICAL: {user_name} deliberately activated PANIC MODE near {location_name}. Battery was at {battery_pct}%."
    elif connection_status == ConnectionStatus.ONLINE:
        what_know = f"{user_name}'s phone is actively communicating. Located near {location_name} in {zone_name}. Battery is at {battery_pct}%."
    elif connection_status == ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN:
        what_know = f"Phone connection lost. The device reported critical battery ({battery_pct}%) before transmission ceased near {location_name}."
    elif connection_status == ConnectionStatus.POSSIBLE_DEVICE_INTERRUPTION:
        what_know = f"Phone connection abruptly severed near {location_name}. Last battery was {battery_pct}%. Sudden halt detected."
    else:
        what_know = f"Phone connection is currently unreachable. Last known position was near {location_name} in {zone_name}."

    if crowd_signals_count > 0:
        what_know += f" Additionally, {crowd_signals_count} nearby anonymized safety network signal(s) were observed in the vicinity."

    # Question 2: When did we know it?
    when_know = f"Last verified signal received at {time_str} ({rel_time})."

    # Question 3: How reliable is that information?
    if confidence == ConfidenceLevel.HIGH:
        reliability = f"HIGH CONFIDENCE: Recent high-precision GPS lock (±{int(accuracy_m)}m accuracy)."
    elif confidence == ConfidenceLevel.MEDIUM:
        reliability = f"MEDIUM CONFIDENCE: Last GPS/cellular fix received {rel_time} with ±{int(accuracy_m)}m precision. Current exact position is unconfirmed."
    elif confidence == ConfidenceLevel.LOW:
        reliability = f"LOW CONFIDENCE: Signal is aged ({rel_time}). Do not treat as current real-time location."
    else:
        reliability = "UNKNOWN: Insufficient recent telemetry to verify current whereabouts."

    # Question 4: What should the parent do next?
    if panic_active:
        action = f"1. Attempt direct voice call to {user_name}. 2. Alert designated emergency contacts. 3. If unreachable in an elevated risk area, prepare to contact local authorities with last known coordinates ({latitude:.5f}, {longitude:.5f})."
    elif connection_status == ConnectionStatus.POSSIBLE_BATTERY_SHUTDOWN:
        action = f"1. Try calling {user_name} or checking standard messenger apps. 2. Verify if they are with friends/colleagues at {location_name} or near a power source. 3. Check for recent 'I'm Safe' check-ins."
    elif connection_status == ConnectionStatus.ONLINE:
        action = "All parameters normal. You can send a routine check-in request if you want confirmation."
    else:
        action = f"1. Tap 'Call User' to verify if cellular network rings. 2. Tap 'Request Check-in'. 3. Monitor timeline for crowd or reconnection updates."

    return {
        "user_id": user_id,
        "user_name": user_name,
        "what_we_know": what_know,
        "when_we_knew_it": when_know,
        "how_reliable": reliability,
        "recommended_action": action,
        "last_known_coords": {"lat": latitude, "lng": longitude},
        "last_known_time_utc": recorded_iso,
        "last_known_time_relative": rel_time,
        "battery_percentage": battery_pct,
        "confidence": confidence.value,
        "connection_status": connection_status.value
    }
