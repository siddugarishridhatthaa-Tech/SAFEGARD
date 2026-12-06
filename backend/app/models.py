"""
SafeGrid - Core Data Models and Enums (Full-Function Production Architecture)
"""
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime, timezone

class UserRole(str, Enum):
    USER = "USER"         # Son / Ward / Tracked Individual
    PARENT = "PARENT"     # Parent / Guardian
    ADMIN = "ADMIN"

class LocationSource(str, Enum):
    GPS = "GPS"
    NETWORK = "NETWORK"
    WIFI = "WIFI"
    USER_CONFIRMED = "USER_CONFIRMED"
    CROWD_CONFIRMED = "CROWD_CONFIRMED"
    ESTIMATED = "ESTIMATED"
    UNAVAILABLE = "UNAVAILABLE"

class ConfidenceLevel(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"

class ConnectionStatus(str, Enum):
    ONLINE = "ONLINE"
    CONNECTION_UNSTABLE = "CONNECTION_UNSTABLE"
    PHONE_UNREACHABLE = "PHONE_UNREACHABLE"
    POSSIBLE_BATTERY_SHUTDOWN = "POSSIBLE_BATTERY_SHUTDOWN"
    POSSIBLE_DEVICE_INTERRUPTION = "POSSIBLE_DEVICE_INTERRUPTION"

class SafetyStatus(str, Enum):
    SAFE = "SAFE"
    MOVING = "MOVING"
    SAFE_ZONE = "SAFE_ZONE"
    CAUTION = "CAUTION"
    DANGER_ZONE = "DANGER_ZONE"
    PANIC = "PANIC"
    LOW_BATTERY = "LOW_BATTERY"
    OFFLINE = "OFFLINE"
    PHONE_UNREACHABLE = "PHONE_UNREACHABLE"
    UNKNOWN = "UNKNOWN"

class NetworkType(str, Enum):
    WIFI = "WIFI"
    FIVE_G = "5G"
    FOUR_G = "4G"
    THREE_G = "3G"
    OFFLINE = "OFFLINE"

class ZoneType(str, Enum):
    HOME = "HOME"
    COLLEGE = "COLLEGE"
    OFFICE = "OFFICE"
    GYM = "GYM"
    RELATIVE = "RELATIVE"
    CUSTOM = "CUSTOM"

class RiskLevel(str, Enum):
    HIGH_RISK = "HIGH_RISK"
    ELEVATED_RISK = "ELEVATED_RISK"
    CAUTION = "CAUTION"
    NORMAL = "NORMAL"

class CheckinStatus(str, Enum):
    SAFE = "SAFE"
    NEED_HELP = "NEED_HELP"

class PanicStage(str, Enum):
    STAGE_1 = "STAGE_1_ALERT_GUARDIANS"
    STAGE_2 = "STAGE_2_SMS_AND_HIGH_FREQ_GPS"
    STAGE_3 = "STAGE_3_OFFICIAL_DISPATCH_READY"

# --- Complete User Registration Schema (No Defaults) ---
class CompleteUserRegistration(BaseModel):
    role: UserRole = UserRole.PARENT
    full_name: str
    phone_number: str
    email: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = "Prefer not to say"

    blood_group: Optional[str] = "O+"
    allergies: Optional[str] = "None"
    medical_notes: Optional[str] = "None"

    primary_contact_name: str
    primary_contact_phone: str
    primary_contact_relationship: str = "Parent / Guardian"
    parent_whatsapp: Optional[str] = "+91 7010569306"

    secondary_contact_name: Optional[str] = None
    secondary_contact_phone: Optional[str] = None
    secondary_contact_relationship: Optional[str] = None

    home_name: Optional[str] = "Home"
    home_address: Optional[str] = None
    home_latitude: float = 13.0850
    home_longitude: float = 80.2100
    home_radius_meters: float = 200.0

    low_battery_threshold: int = 10
    emergency_pin: Optional[str] = "1234"
    location_sharing_consent: bool = True
    ble_sharing_consent: bool = True
    pairing_code: Optional[str] = None
    wifi_enabled: bool = True

class CustomParentZoneCreate(BaseModel):
    user_id: str
    name: str
    zone_type: str = "ALLOWED"  # "ALLOWED" (Safe green zone) or "DISALLOWED" (Forbidden red zone)
    latitude: float
    longitude: float
    radius_meters: float = 200.0
    created_by_role: str = "PARENT"

class PoliceStationInfo(BaseModel):
    id: str
    name: str
    jurisdiction: str
    phone_number: str
    latitude: float
    longitude: float
    distance_km: float

class PoliceEscalationReport(BaseModel):
    user_id: str
    user_name: str
    time_lost_minutes: float
    last_latitude: float
    last_longitude: float
    last_address: str
    nearest_station: PoliceStationInfo
    parent_whatsapp: str
    parent_phone: str
    google_maps_url: str
    escalated_at: str

class OtpVerificationRequest(BaseModel):
    phone_number: str
    otp_code: str

class DeviceHeartbeatPayload(BaseModel):
    device_id: str
    user_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    latitude: float
    longitude: float
    gps_accuracy: float = 10.0
    battery_percentage: int
    is_charging: bool = False
    network_type: NetworkType = NetworkType.FOUR_G
    gps_status: str = "ACTIVE"
    bluetooth_status: str = "ENABLED"
    app_status: str = "FOREGROUND"
    motion_activity: str = "STATIONARY"
    panic_status: bool = False

class HeartbeatResponse(BaseModel):
    status: str
    received_at: str
    safety_score: int
    safety_status: SafetyStatus
    connection_status: ConnectionStatus
    zone_eval: Dict[str, Any]
    resolved_address: Optional[str] = None

class PanicActivationRequest(BaseModel):
    user_id: str
    device_id: str
    latitude: float
    longitude: float
    battery_percentage: int
    is_charging: Optional[bool] = False
    network_type: Optional[str] = "4G"
    gps_accuracy: Optional[float] = 10.0
    location_label: Optional[str] = None
    reason: Optional[str] = "Manual SOS Panic Trigger"

class PanicCancelRequest(BaseModel):
    user_id: str
    cancellation_pin: Optional[str] = None
    reason: Optional[str] = "False Alarm / Now Safe"

class CheckinCreate(BaseModel):
    user_id: str
    status: CheckinStatus = CheckinStatus.SAFE
    message: Optional[str] = "I'm safe."
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    battery_percentage: Optional[int] = None

class ParentCheckinRequest(BaseModel):
    parent_id: str
    child_id: str
    urgent: bool = False
    custom_message: Optional[str] = "Mom/Dad wants you to check in."

class SafeZoneCreate(BaseModel):
    name: str
    latitude: float
    longitude: float
    radius_meters: float = 200.0
    type: ZoneType = ZoneType.HOME
    enabled: bool = True

class DangerZoneCreate(BaseModel):
    name: str
    latitude: float
    longitude: float
    radius_meters: float = 300.0
    risk_level: RiskLevel = RiskLevel.HIGH_RISK
    reason: str
    source: str = "User/Parent Configured Safety Boundary"
    enabled: bool = True

class CustomParentZoneCreate(BaseModel):
    user_id: str = "user_siddhu"
    zone_type: str = "ALLOWED"  # "ALLOWED" or "DISALLOWED"
    name: str
    latitude: float
    longitude: float
    radius_meters: float = 300.0
    reason: Optional[str] = None
    risk_level: Optional[str] = "HIGH_RISK"
    source: Optional[str] = "Parent Boundary Definition"

