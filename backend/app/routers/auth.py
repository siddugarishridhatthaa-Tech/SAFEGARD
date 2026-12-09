"""
GuardNexa-safety - Authentication, Profile, Custom Onboarding & Family Pairing Router
Full-function user setup: asks all basic, medical, emergency, and safe-zone details with OTP verification.
"""
import uuid
import json
import random
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, List, Optional
from pydantic import BaseModel

from ..models import CompleteUserRegistration, OtpVerificationRequest
from ..database import get_db_connection
from ..notifier import (
    dispatch_whatsapp_and_sms,
    normalize_e164,
    send_otp_via_twilio_verify,
    check_otp_via_twilio_verify,
)
from ..security import (
    create_access_token,
    require_authenticated_user,
    ensure_user_or_guardian_access,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

class LinkFamilyRequest(BaseModel):
    parent_id: str
    child_phone: str

class PrivacyUpdate(BaseModel):
    location_sharing_enabled: bool = True
    ble_sharing_enabled: bool = True
    crowd_participation: bool = True
    retention_days: int = 90
    allow_parent_checkin_request: bool = True

class QuickOtpRequest(BaseModel):
    phone_number: str
    full_name: Optional[str] = "GuardNexa-safety User"
    role: Optional[str] = "USER"
    email: Optional[str] = None
    linked_phone: Optional[str] = None


@router.post("/send-otp")
@router.post("/send-otp-quick")
async def send_otp_quick(payload: QuickOtpRequest):
    """
    Generate a 6-digit OTP and dispatch it to the user's registered WhatsApp & mobile number.
    Never returns the verification code in the portal HTTP response.
    """
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=10)
    otp_code = f"{random.randint(100000, 999999)}"
    reg_phone = normalize_e164(payload.phone_number) or payload.phone_number.strip()

    verify_res = await send_otp_via_twilio_verify(reg_phone)
    use_verify = verify_res.get("configured") and verify_res.get("sent")
    stored_otp = "TWILIO_VERIFY" if use_verify else otp_code

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pending_registrations WHERE phone_number = ?", (reg_phone,))
        existing_pending = cursor.fetchone()

        if existing_pending:
            reg_json = existing_pending["registration_json"]
        else:
            linked = (payload.linked_phone or "").strip()
            reg_json = json.dumps({
                "role": payload.role or "USER",
                "full_name": payload.full_name or "GuardNexa-safety User",
                "phone_number": reg_phone,
                "email": payload.email,
                "primary_contact_name": "Parent / Guardian" if (payload.role or "USER") == "USER" else "Monitored Ward",
                "primary_contact_phone": linked or "+91 7010569306",
                "parent_whatsapp": linked or (reg_phone if (payload.role or "USER") == "PARENT" else "+91 7010569306"),
                "home_name": "Home Safe Zone",
                "home_address": "Registered Address",
                "home_latitude": 13.0850,
                "home_longitude": 80.2100,
                "home_radius_meters": 200.0,
                "wifi_enabled": True
            })

        cursor.execute("""
            INSERT INTO pending_registrations (phone_number, otp_code, registration_json, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(phone_number) DO UPDATE SET
                otp_code = excluded.otp_code,
                registration_json = excluded.registration_json,
                expires_at = excluded.expires_at,
                created_at = excluded.created_at
        """, (reg_phone, stored_otp, reg_json, expires_at.isoformat(), now.isoformat()))
        conn.commit()
    finally:
        conn.close()

    if use_verify:
        return {
            "status": "success",
            "phone_number": reg_phone,
            "role_label": "Parent / Guardian" if (payload.role or "USER") == "PARENT" else "Child / Ward",
            "whatsapp_sent": False,
            "sms_sent": True,
            "gateway_configured": True,
            "expires_in_seconds": 600,
            "message": f"6-Digit verification OTP sent via SMS to {reg_phone}.",
        }

    otp_text = (
        f"GuardNexa-safety Verification Code: {otp_code}. "
        f"Valid for 10 minutes. Do not share this OTP with anyone."
    )
    delivery = await dispatch_whatsapp_and_sms(
        to_phone=reg_phone,
        message=otp_text,
        whatsapp_phone=reg_phone,
        include_client_links=False,
    )

    return {
        "status": "success",
        "phone_number": reg_phone,
        "role_label": "Parent / Guardian" if (payload.role or "USER") == "PARENT" else "Child / Ward",
        "whatsapp_sent": delivery["whatsapp_sent"],
        "sms_sent": delivery["sms_sent"],
        "gateway_configured": delivery["whatsapp_gateway_configured"] or delivery["sms_gateway_configured"],
        "expires_in_seconds": 600,
        "message": (
            f"Verification OTP sent to your registered WhatsApp & mobile number ({reg_phone})."
            if (delivery["whatsapp_sent"] or delivery["sms_sent"])
            else (
                f"Twilio Verify failed: {verify_res.get('error')}"
                if verify_res.get("configured")
                else f"OTP generated for {reg_phone}. Configure WhatsApp/SMS gateway keys in .env to deliver live messages to mobile."
            )
        ),
    }


@router.post("/register-and-send-otp")
async def register_and_send_otp(payload: CompleteUserRegistration):
    """
    Step 1: Validate user registration details, store pending profile, and send 6-digit OTP
    to the registered WhatsApp & mobile number (never returned in the API response).
    """
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=10)
    otp_code = f"{random.randint(100000, 999999)}"
    reg_phone = normalize_e164(payload.phone_number) or payload.phone_number.strip()

    reg_data = payload.model_dump()
    reg_data["phone_number"] = reg_phone
    reg_json = json.dumps(reg_data)

    verify_res = await send_otp_via_twilio_verify(reg_phone)
    use_verify = verify_res.get("configured") and verify_res.get("sent")
    stored_otp = "TWILIO_VERIFY" if use_verify else otp_code

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO pending_registrations (phone_number, otp_code, registration_json, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(phone_number) DO UPDATE SET
                otp_code = excluded.otp_code,
                registration_json = excluded.registration_json,
                expires_at = excluded.expires_at,
                created_at = excluded.created_at
        """, (reg_phone, stored_otp, reg_json, expires_at.isoformat(), now.isoformat()))
        conn.commit()
    finally:
        conn.close()

    role_label = "Parent / Guardian" if payload.role.value == "PARENT" else "Child / Ward"
    if use_verify:
        return {
            "status": "success",
            "phone_number": reg_phone,
            "full_name": payload.full_name,
            "role": payload.role.value,
            "role_label": role_label,
            "whatsapp_sent": False,
            "sms_sent": True,
            "gateway_configured": True,
            "expires_in_seconds": 600,
            "message": f"6-Digit verification OTP sent via SMS to {reg_phone}.",
        }

    otp_text = (
        f"GuardNexa-safety ({role_label}) Verification Code: {otp_code}. "
        f"Valid for 10 minutes. Enter this code to activate your account."
    )
    delivery = await dispatch_whatsapp_and_sms(
        to_phone=reg_phone,
        message=otp_text,
        whatsapp_phone=reg_phone,
        include_client_links=False,
    )

    return {
        "status": "success",
        "phone_number": reg_phone,
        "full_name": payload.full_name,
        "role": payload.role.value,
        "role_label": role_label,
        "whatsapp_sent": delivery["whatsapp_sent"],
        "sms_sent": delivery["sms_sent"],
        "gateway_configured": delivery["whatsapp_gateway_configured"] or delivery["sms_gateway_configured"],
        "expires_in_seconds": 600,
        "message": (
            f"6-Digit verification OTP sent to your registered WhatsApp & mobile number ({reg_phone})."
            if (delivery["whatsapp_sent"] or delivery["sms_sent"])
            else (
                f"Twilio Verify failed: {verify_res.get('error')}"
                if verify_res.get("configured")
                else f"OTP generated for {reg_phone}. Configure WhatsApp/SMS gateway keys in .env to deliver live messages to mobile."
            )
        ),
    }


@router.post("/verify-otp")
@router.post("/verify-and-activate")
async def verify_and_activate(payload: OtpVerificationRequest):
    """
    Step 2: Verify the 6-digit OTP sent to the user's registered WhatsApp/mobile number,
    and activate the Parent or Child account.
    """
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    reg_phone = normalize_e164(payload.phone_number) or payload.phone_number.strip()

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pending_registrations WHERE phone_number = ?", (reg_phone,))
        pending = cursor.fetchone()
        if not pending and payload.phone_number.strip() != reg_phone:
            cursor.execute("SELECT * FROM pending_registrations WHERE phone_number = ?", (payload.phone_number.strip(),))
            pending = cursor.fetchone()

        if not pending:
            raise HTTPException(
                status_code=400,
                detail="No pending OTP found for this phone number. Please request a fresh OTP."
            )

        p_dict = dict(pending)
        expires_dt = datetime.fromisoformat(p_dict["expires_at"].replace("Z", "+00:00"))
        if expires_dt.tzinfo is None:
            expires_dt = expires_dt.replace(tzinfo=timezone.utc)

        if now > expires_dt:
            raise HTTPException(status_code=400, detail="OTP expired. Please request a new code.")

        if p_dict["otp_code"] == "TWILIO_VERIFY":
            is_valid = await check_otp_via_twilio_verify(reg_phone, payload.otp_code.strip())
            if not is_valid:
                raise HTTPException(status_code=400, detail="Invalid OTP code. Please enter the 6-digit SMS code sent to your mobile.")
        elif p_dict["otp_code"] != payload.otp_code.strip():
            raise HTTPException(status_code=400, detail="Invalid OTP code. Please enter the 6-digit code sent to your mobile/WhatsApp.")

        # Parse full registration details
        data = json.loads(p_dict["registration_json"])
        email = data.get("email") or f"{data['phone_number']}@safegrid.internal"
        parent_wa = data.get("parent_whatsapp") or (data["phone_number"] if data["role"] == "PARENT" else data.get("primary_contact_phone"))

        # Check if user with phone or email already exists
        cursor.execute("SELECT id FROM users WHERE phone_number = ? OR email = ?", (data["phone_number"], email))
        existing_user = cursor.fetchone()

        if existing_user:
            user_id = existing_user["id"]
            cursor.execute("""
                UPDATE users
                SET full_name = ?, phone_number = ?, role = ?, email = ?, parent_whatsapp = ?
                WHERE id = ?
            """, (data["full_name"], data["phone_number"], data["role"], email, parent_wa, user_id))
        else:
            user_id = f"user_{uuid.uuid4().hex[:8]}"
            cursor.execute("""
                INSERT INTO users (id, email, password_hash, full_name, phone_number, role, created_at, parent_whatsapp)
                VALUES (?, ?, 'otp_verified', ?, ?, ?, ?, ?)
            """, (user_id, email, data["full_name"], data["phone_number"], data["role"], now_iso, parent_wa))

        # Auto-link Parent and Child when matching registered numbers exist
        if data["role"] == "USER":
            target_parent_norm = normalize_e164(parent_wa or data.get("primary_contact_phone"))
            cursor.execute("SELECT id, phone_number, parent_whatsapp FROM users WHERE role IN ('PARENT', 'GUARDIAN')")
            for p_row in cursor.fetchall():
                if normalize_e164(p_row["phone_number"]) == target_parent_norm or normalize_e164(p_row["parent_whatsapp"]) == target_parent_norm:
                    cursor.execute("SELECT id FROM parent_child_relationships WHERE parent_id = ? AND child_id = ?", (p_row["id"], user_id))
                    if not cursor.fetchone():
                        cursor.execute("""
                            INSERT INTO parent_child_relationships (id, parent_id, child_id, status, consent_given_at, created_at)
                            VALUES (?, ?, ?, 'APPROVED', ?, ?)
                        """, (str(uuid.uuid4()), p_row["id"], user_id, now_iso, now_iso))
        elif data["role"] == "PARENT":
            target_child_norm = normalize_e164(data.get("primary_contact_phone"))
            cursor.execute("SELECT id, phone_number FROM users WHERE role = 'USER'")
            for c_row in cursor.fetchall():
                if normalize_e164(c_row["phone_number"]) == target_child_norm:
                    cursor.execute("SELECT id FROM parent_child_relationships WHERE parent_id = ? AND child_id = ?", (user_id, c_row["id"]))
                    if not cursor.fetchone():
                        cursor.execute("""
                            INSERT INTO parent_child_relationships (id, parent_id, child_id, status, consent_given_at, created_at)
                            VALUES (?, ?, ?, 'APPROVED', ?, ?)
                        """, (str(uuid.uuid4()), user_id, c_row["id"], now_iso, now_iso))

        # 2. Insert Medical & Personal Profile
        avatar = f"https://api.dicebear.com/7.x/bottts/svg?seed={user_id}" if data["role"] == "USER" else f"https://api.dicebear.com/7.x/avataaars/svg?seed={user_id}"
        cursor.execute("""
            INSERT INTO profiles (user_id, avatar_url, emergency_notes, blood_type, allergies, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                avatar_url = excluded.avatar_url,
                emergency_notes = excluded.emergency_notes,
                blood_type = excluded.blood_type,
                allergies = excluded.allergies,
                updated_at = excluded.updated_at
        """, (user_id, avatar, data.get("medical_notes", "None"), data.get("blood_group", "O+"), data.get("allergies", "None"), now_iso))

        # 3. Insert Primary Emergency Contact
        parent_wa = data.get("parent_whatsapp") or data["primary_contact_phone"]
        cursor.execute("""
            INSERT INTO emergency_contacts (id, user_id, contact_name, relationship, phone_number, parent_whatsapp, is_primary, notify_on_panic, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, 1, ?)
        """, (
            str(uuid.uuid4()), user_id, data["primary_contact_name"],
            data.get("primary_contact_relationship", "Family"), data["primary_contact_phone"], parent_wa, now_iso
        ))

        # 4. Insert Secondary Emergency Contact if provided
        if data.get("secondary_contact_name") and data.get("secondary_contact_phone"):
            cursor.execute("""
                INSERT INTO emergency_contacts (id, user_id, contact_name, relationship, phone_number, parent_whatsapp, is_primary, notify_on_panic, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?)
            """, (
                str(uuid.uuid4()), user_id, data["secondary_contact_name"],
                data.get("secondary_contact_relationship", "Secondary"), data["secondary_contact_phone"], parent_wa, now_iso
            ))

        # 5. Insert Custom Home Safe Zone
        cursor.execute("""
            INSERT INTO safe_zones (id, user_id, name, type, latitude, longitude, radius_meters, enabled, created_at)
            VALUES (?, ?, ?, 'HOME', ?, ?, ?, 1, ?)
        """, (
            str(uuid.uuid4()), user_id, data.get("home_name", "Home Safe Zone"),
            data.get("home_latitude", 13.0850), data.get("home_longitude", 80.2100),
            data.get("home_radius_meters", 200.0), now_iso
        ))

        # 6. Insert User Settings & Preferences
        pairing_code = f"SG-{random.randint(1000, 9999)}"
        cursor.execute("""
            INSERT INTO user_settings (user_id, low_battery_threshold, emergency_pin, tracking_mode, pairing_code, updated_at)
            VALUES (?, ?, ?, 'BALANCED', ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                low_battery_threshold = excluded.low_battery_threshold,
                emergency_pin = excluded.emergency_pin,
                updated_at = excluded.updated_at
        """, (user_id, data.get("low_battery_threshold", 10), data.get("emergency_pin", "1234"), pairing_code, now_iso))

        # 7. Insert Device
        dev_id = f"dev_{user_id}"
        cursor.execute("""
            INSERT INTO devices (id, user_id, device_name, platform, is_active, last_heartbeat_at, created_at)
            VALUES (?, ?, ?, 'Smartphone (Android/iOS)', 1, ?, ?)
            ON CONFLICT(id) DO UPDATE SET is_active = 1
        """, (dev_id, user_id, f"{data['full_name']}'s Primary Device", now_iso, now_iso))

        # 8. Initial Location & Heartbeat
        cursor.execute("""
            INSERT INTO locations (id, user_id, device_id, latitude, longitude, accuracy, source, confidence, is_live, location_label, recorded_at, created_at)
            VALUES (?, ?, ?, ?, ?, 10.0, 'GPS', 'HIGH', 1, ?, ?, ?)
        """, (
            str(uuid.uuid4()), user_id, dev_id, data.get("home_latitude", 13.0850), data.get("home_longitude", 80.2100),
            data.get("home_address", "Home Safe Zone"), now_iso, now_iso
        ))

        cursor.execute("""
            INSERT INTO device_heartbeats (id, device_id, user_id, battery_percentage, is_charging, network_type, gps_status, bluetooth_status, app_status, motion_activity, latitude, longitude, gps_accuracy, recorded_at)
            VALUES (?, ?, ?, 90, 0, '4G', 'ACTIVE', 'ENABLED', 'FOREGROUND', 'STATIONARY', ?, ?, 10.0, ?)
        """, (
            str(uuid.uuid4()), dev_id, user_id, data.get("home_latitude", 13.0850), data.get("home_longitude", 80.2100), now_iso
        ))

        # Clean up pending record
        cursor.execute("DELETE FROM pending_registrations WHERE phone_number = ?", (p_dict["phone_number"],))
        conn.commit()

        # Dual-write sync to Supabase PostgreSQL Cloud
        try:
            from backend.app.supabase_client import sync_user_to_supabase
            await sync_user_to_supabase({
                "id": user_id,
                "full_name": data["full_name"],
                "role": data["role"],
                "phone_number": data["phone_number"],
                "email": email,
                "primary_contact_name": data.get("primary_contact_name", "Father"),
                "primary_contact_phone": data.get("primary_contact_phone", "+91 7010569306"),
                "parent_whatsapp": parent_wa,
                "wifi_enabled": data.get("wifi_enabled", True)
            })
        except Exception as e:
            print(f"[Auth] Supabase non-fatal sync: {e}")

        access_token = create_access_token(user_id, data["role"], data["full_name"])

        return {
            "status": "success",
            "message": f"🎉 GuardNexa-safety Profile Activated! Welcome, {data['full_name']}.",
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": user_id,
                "full_name": data["full_name"],
                "phone_number": data["phone_number"],
                "email": email,
                "role": data["role"],
                "blood_group": data.get("blood_group", "O+"),
                "allergies": data.get("allergies", "None"),
                "primary_contact": data["primary_contact_name"],
                "primary_phone": data["primary_contact_phone"],
                "parent_whatsapp": parent_wa,
                "pairing_code": pairing_code,
                "home_address": data.get("home_address", "Home")
            }
        }
    finally:
        conn.close()

@router.get("/users")
async def get_all_users(current_user: Dict[str, Any] = Depends(require_authenticated_user)):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, email, full_name, phone_number, role, created_at FROM users")
        rows = cursor.fetchall()
        return {"users": [dict(r) for r in rows]}
    finally:
        conn.close()

@router.get("/profile/{user_id}")
async def get_user_profile(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, email, full_name, phone_number, role FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,))
        profile = cursor.fetchone()

        cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ?", (user_id,))
        contacts = cursor.fetchall()

        cursor.execute("SELECT * FROM privacy_settings WHERE user_id = ?", (user_id,))
        privacy = cursor.fetchone()

        cursor.execute("""
            SELECT u.id, u.full_name, u.role, r.status
            FROM parent_child_relationships r
            JOIN users u ON u.id = r.parent_id
            WHERE r.child_id = ?
        """, (user_id,))
        guardians = cursor.fetchall()

        return {
            "user": dict(user),
            "profile": dict(profile) if profile else {},
            "emergency_contacts": [dict(c) for c in contacts],
            "privacy": dict(privacy) if privacy else {
                "location_sharing_enabled": 1,
                "ble_sharing_enabled": 1,
                "crowd_participation": 1,
                "retention_days": 90
            },
            "guardians": [dict(g) for g in guardians]
        }
    finally:
        conn.close()

@router.post("/privacy/{user_id}")
async def update_privacy(
    user_id: str,
    payload: PrivacyUpdate,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO privacy_settings (user_id, location_sharing_enabled, ble_sharing_enabled, crowd_participation, retention_days, allow_parent_checkin_request, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(user_id) DO UPDATE SET
                location_sharing_enabled = excluded.location_sharing_enabled,
                ble_sharing_enabled = excluded.ble_sharing_enabled,
                crowd_participation = excluded.crowd_participation,
                retention_days = excluded.retention_days,
                allow_parent_checkin_request = excluded.allow_parent_checkin_request,
                updated_at = excluded.updated_at
        """, (
            user_id,
            1 if payload.location_sharing_enabled else 0,
            1 if payload.ble_sharing_enabled else 0,
            1 if payload.crowd_participation else 0,
            payload.retention_days,
            1 if payload.allow_parent_checkin_request else 0
        ))
        conn.commit()
        return {"status": "success", "message": "Privacy settings updated securely."}
    finally:
        conn.close()

@router.get("/session/{user_id}")
async def get_full_session(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Retrieve full custom user details, contacts, safe zones, and settings."""
    ensure_user_or_guardian_access(current_user, user_id)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, email, full_name, phone_number, role, created_at FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        cursor.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,))
        profile = cursor.fetchone()

        cursor.execute("SELECT * FROM emergency_contacts WHERE user_id = ?", (user_id,))
        contacts = cursor.fetchall()

        cursor.execute("SELECT * FROM safe_zones WHERE user_id = ?", (user_id,))
        safe_zones = cursor.fetchall()

        cursor.execute("SELECT * FROM user_settings WHERE user_id = ?", (user_id,))
        settings = cursor.fetchone()

        cursor.execute("""
            SELECT u.id, u.full_name, u.phone_number, u.role
            FROM parent_child_relationships r
            JOIN users u ON u.id = (CASE WHEN r.parent_id = ? THEN r.child_id ELSE r.parent_id END)
            WHERE (r.parent_id = ? OR r.child_id = ?) AND r.status = 'APPROVED'
        """, (user_id, user_id, user_id))
        linked_family = cursor.fetchall()

        return {
            "user": dict(user),
            "profile": dict(profile) if profile else {},
            "emergency_contacts": [dict(c) for c in contacts],
            "safe_zones": [dict(z) for z in safe_zones],
            "settings": dict(settings) if settings else {"low_battery_threshold": 10, "emergency_pin": "1234", "pairing_code": "SG-1001"},
            "linked_family": [dict(f) for f in linked_family]
        }
    finally:
        conn.close()

@router.post("/link-family")
async def link_family_member(
    payload: LinkFamilyRequest,
    current_user: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Link a parent to a child using the child's registered mobile number."""
    ensure_user_or_guardian_access(current_user, payload.parent_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    target_norm = normalize_e164(payload.child_phone)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, full_name, phone_number, role FROM users")
        child = None
        for row in cursor.fetchall():
            if row["phone_number"] == payload.child_phone.strip() or (target_norm and normalize_e164(row["phone_number"]) == target_norm):
                child = row
                break
        if not child:
            raise HTTPException(status_code=404, detail=f"No GuardNexa-safety account found with mobile number {payload.child_phone}. Please ask them to register first.")

        cursor.execute(
            "SELECT id FROM parent_child_relationships WHERE parent_id = ? AND child_id = ?",
            (payload.parent_id, child["id"]),
        )
        existing_rel = cursor.fetchone()
        if existing_rel:
            cursor.execute(
                "UPDATE parent_child_relationships SET status = 'APPROVED', consent_given_at = ? WHERE id = ?",
                (now_iso, existing_rel["id"]),
            )
        else:
            cursor.execute("""
                INSERT INTO parent_child_relationships (id, parent_id, child_id, status, consent_given_at, created_at)
                VALUES (?, ?, ?, 'APPROVED', ?, ?)
            """, (str(uuid.uuid4()), payload.parent_id, child["id"], now_iso, now_iso))

        conn.commit()

        return {
            "status": "success",
            "message": f"Successfully linked with {child['full_name']} ({child['role']})!",
            "child": dict(child)
        }
    finally:
        conn.close()
